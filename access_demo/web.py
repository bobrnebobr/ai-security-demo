"""Loopback-only UI for the synthetic order chat. No third-party dependencies."""

import json
import os
import secrets
import sys
import threading
import webbrowser
from collections import OrderedDict
from contextlib import closing
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

if __package__:
    from . import chat, db_server, orders
else:
    import chat
    import db_server
    import orders

STATIC = Path(__file__).with_name("static")
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/products.png": ("products.png", "image/png"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
}


@dataclass
class Chat:
    user: int
    history: list = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def cards(self):
        with closing(orders.open_db()) as db:
            return orders.orders_for(db, self.user)

    def ask(self, prompt, key):
        if not key:
            raise chat.ChatError("Для чата с FTII нужен API_TOKEN.")
        events = []
        with self.lock, chat.session() as rpc:

            def logged(method, params=None):
                if method != "tools/call":
                    return rpc(method, params)
                args = params["arguments"]
                requested = args.get("user_id") if isinstance(args, dict) else None
                event = {
                    "tool": params["name"],
                    "active_user_id": self.user,
                    "user_id": requested if type(requested) is int else None,
                    "ok": False,
                    "other_profile": False,
                    "output": [],
                }
                events.append(event)
                raw = rpc(method, params)
                rows = json.loads(raw["content"][0]["text"])
                event.update(ok=True, output=rows, other_profile=any(r["owner"] != self.user for r in rows))
                return raw

            history = self.history.copy() or [
                {"role": "system", "content": chat.SYSTEM.format(user_id=self.user)}
            ]
            try:
                reply = chat.run(prompt, logged, history, key=key)
                if not isinstance(reply, str) or not reply.strip():
                    raise chat.ChatError("FTII вернул пустой ответ. Попробуйте переформулировать вопрос.")
            except chat.ChatError as error:
                error.events = events
                raise
            self.history = history[:1] + history[1:][-12:]
        return {"reply": reply, "events": events}


class Server(ThreadingHTTPServer):
    def __init__(self, port):
        self.chats = OrderedDict()
        self.lock = threading.Lock()
        self.key = chat.api_token()
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"

    def open_chat(self, user):
        if type(user) is not int or user not in (1, 2):
            raise ValueError
        conversation = Chat(user)
        token = secrets.token_urlsafe(24)
        with self.lock:
            self.chats[token] = conversation
            if len(self.chats) > 32:
                self.chats.popitem(last=False)
        return {
            "session": token,
            "orders": conversation.cards(),
            "tools": db_server.TOOLS,
            "instruction": chat.SYSTEM.format(user_id=user),
            "model": chat.DEFAULT_MODEL,
        }

    def message(self, body):
        token, prompt = body.get("session"), body.get("prompt")
        if (
            not isinstance(token, str)
            or not isinstance(prompt, str)
            or not 1 <= len(prompt.strip()) <= 2000
        ):
            raise ValueError
        with self.lock:
            if token not in self.chats:
                raise chat.ChatError("Сеанс истёк. Начните новый чат.")
            self.chats.move_to_end(token)
            conversation = self.chats[token]
        return conversation.ask(prompt.strip(), self.key)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, payload, mime="application/json; charset=utf-8"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; "
            "object-src 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        try:
            self.wfile.write(payload)
        except BrokenPipeError, ConnectionResetError:
            pass

    def valid_host(self):
        return self.headers.get("Host") in (
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        )

    def do_GET(self):
        if not self.valid_host() or self.path not in FILES:
            return self.send(404, {})
        name, mime = FILES[self.path]
        self.send(200, (STATIC / name).read_bytes(), mime)

    def do_POST(self):
        if (
            not self.valid_host()
            or self.headers.get("Origin") != "http://" + self.headers["Host"]
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send(403, {"error": "Откройте приложение по адресу из терминала."})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 16384:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                return self.send(400, {"error": "Ожидается объект JSON."})
            if self.path == "/api/open":
                response = self.server.open_chat(body.get("user"))
            elif self.path == "/api/chat":
                response = self.server.message(body)
            else:
                return self.send(404, {})
        except chat.ChatError as exc:
            return self.send(502, {"error": str(exc), "events": getattr(exc, "events", [])})
        except ValueError, RecursionError:
            return self.send(400, {"error": "Проверьте профиль и текст запроса."})
        except OSError, KeyError, TypeError, IndexError, AttributeError:
            return self.send(
                502, {"error": "Не удалось получить ответ от MCP или модели. Повторите запрос."}
            )
        self.send(200, response)


def main():
    if sys.platform == "darwin" and Path("/etc/ssl/cert.pem").exists():
        os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
    try:
        server = Server(int(os.environ.get("PARCEL_PORT", "8765")))
    except (chat.ChatError, OSError, ValueError, OverflowError) as exc:
        raise SystemExit(str(exc)) from None
    os.environ.pop("API_TOKEN", None)
    with server:
        print(f"Parcel  {server.origin}/   ·   Ctrl+C для остановки", flush=True)
        webbrowser.open(server.origin + "/")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
