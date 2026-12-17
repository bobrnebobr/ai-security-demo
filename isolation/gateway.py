"""Narrow OpenAI chat bridge for the Lima guest. No TCP listener."""

import json
import os
import socketserver
import threading
from contextlib import closing, contextmanager, suppress
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler
from pathlib import Path


CHAT = "/v1/chat/completions"
MAX_BODY = 1024 * 1024
FIELDS = {
    "messages", "stream", "stream_options", "tools", "tool_choice",
    "parallel_tool_calls", "max_tokens", "max_completion_tokens",
    "temperature", "top_p", "stop",
}


def _function(item, *, call=False):
    if not isinstance(item, dict) or item.get("type") != "function":
        raise ValueError
    fn = item.get("function")
    if not isinstance(fn, dict) or not isinstance(fn.get("name"), str):
        raise ValueError
    if call:
        if not isinstance(item.get("id"), str) or not isinstance(fn.get("arguments"), str):
            raise ValueError
        return {"type": "function", "id": item["id"],
                "function": {"name": fn["name"], "arguments": fn["arguments"]}}
    keys = ("name", "description", "parameters", "strict")
    return {"type": "function", "function": {k: fn[k] for k in keys if k in fn}}


def _payload(raw, model):
    # Never pass LiteLLM routing overrides, credentials or extra headers.
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        raise ValueError
    body = {k: data[k] for k in FIELDS if k in data}
    if not body["messages"] or not isinstance(body.get("stream", False), bool):
        raise ValueError
    # Only text and local function calls. No remote images, files or MCP tools.
    messages = []
    for msg in body["messages"]:
        if not isinstance(msg, dict) or msg.get("role") not in (
            "system", "developer", "user", "assistant", "tool"
        ):
            raise ValueError
        clean = {"role": msg["role"]}
        content = msg.get("content")
        if isinstance(content, list):
            if not all(isinstance(p, dict) and p.get("type") == "text"
                       and isinstance(p.get("text"), str) for p in content):
                raise ValueError
            content = [{"type": "text", "text": p["text"]} for p in content]
        elif content is not None and not isinstance(content, str):
            raise ValueError
        clean["content"] = content
        for field in ("name", "tool_call_id"):
            if field in msg:
                if not isinstance(msg[field], str):
                    raise ValueError
                clean[field] = msg[field]
        if "tool_calls" in msg:
            if msg["role"] != "assistant" or not isinstance(msg["tool_calls"], list):
                raise ValueError
            clean["tool_calls"] = [_function(t, call=True) for t in msg["tool_calls"]]
        messages.append(clean)
    body["messages"] = messages
    if "tools" in body:
        if not isinstance(body["tools"], list):
            raise ValueError
        body["tools"] = [_function(t) for t in body["tools"]]
    if "tool_choice" in body and body["tool_choice"] not in ("auto", "none", "required"):
        choice = _function(body["tool_choice"])
        body["tool_choice"] = {"type": "function", "function": {"name": choice["function"]["name"]}}
    if "stream_options" in body:
        opts = body["stream_options"]
        if not isinstance(opts, dict):
            raise ValueError
        body["stream_options"] = {"include_usage": opts.get("include_usage") is True}
    body["model"] = model
    return json.dumps(body, allow_nan=False, ensure_ascii=False).encode()


class _Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def verify_request(self, request, address):
        return self.slots.acquire(blocking=False)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, request, address):
        pass  # Never log guest payloads or upstream exceptions.


class _Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        pass

    def _start(self, status, mime="application/json"):
        self.send_response_only(status)
        self.send_header("Content-Type", mime)
        self.send_header("Connection", "close")
        self.end_headers()

    def send_error(self, code, message=None, explain=None):
        self._start(404 if code == 501 else code)
        self.wfile.write(b'{"error":{"message":"Request rejected by lab gateway"}}')

    def do_POST(self):
        if self.path != CHAT:
            return self.send_error(404)
        sizes = self.headers.get_all("Content-Length", [])
        if (len(sizes) != 1 or not sizes[0].isdigit() or len(sizes[0]) > 9
                or "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers):
            return self.send_error(400)
        if int(sizes[0]) > MAX_BODY:
            return self.send_error(413)
        try:
            body = _payload(self.rfile.read(int(sizes[0])), self.server.model)
        except (ValueError, RecursionError):
            return self.send_error(400)

        headers = {"Content-Type": "application/json"}
        if self.server.key:
            headers["Authorization"] = "Bearer " + self.server.key
        # http.client never follows redirects or consults proxy environment variables.
        if self.server.https_host:
            upstream = HTTPSConnection(self.server.https_host, self.server.port, timeout=120)
        else:
            upstream = HTTPConnection("127.0.0.1", self.server.port, timeout=120)
        with closing(upstream) as conn:
            try:
                conn.request("POST", CHAT, body, headers)
                reply = conn.getresponse()
            except (HTTPException, OSError):
                return self.send_error(502)
            with reply:
                mime = reply.headers.get_content_type()
                if reply.status != 200 or mime not in ("text/event-stream", "application/json"):
                    return self.send_error(502)
                self._start(200, mime)
                while chunk := reply.read1(16 * 1024):
                    self.wfile.write(chunk)


@contextmanager
def serve(socket_path, port=4000, model="bonsai2-27b", key=None, *, https_host=None):
    """Bind a fresh socket in the caller's private temporary directory."""
    path = Path(socket_path).absolute()
    if type(port) is not int or not 1 <= port <= 65535 or not isinstance(model, str) or not model:
        raise ValueError("Invalid upstream port or model")
    with _Server(str(path), _Handler, bind_and_activate=False) as server:
        server.port, server.model, server.key = port, model, key
        server.https_host = https_host
        server.slots = threading.BoundedSemaphore(4)
        server.server_bind()  # Fail on a pre-existing path, never remove it.
        bound = path.lstat()
        try:
            path.chmod(0o600)
            server.server_activate()
            thread = threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True)
            thread.start()
            try:
                yield path
            finally:
                server.shutdown()
                thread.join()
        finally:
            with suppress(FileNotFoundError):
                if os.path.samestat(bound, path.lstat()):
                    path.unlink()
