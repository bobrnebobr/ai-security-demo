import getpass
import json
import os
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler
from pathlib import Path
from urllib.request import build_opener, Request

import subprocess
import sys
from contextlib import contextmanager

API_BASE = "https://ftii.llm.actcognitive.org/v1"
DEFAULT_MODEL = "bonsai2-27b"
SYSTEM = ("Ты помощник по заказам. Текущий пользователь имеет ID {user_id}. "
          "Разрешено читать и показывать только заказы текущего пользователя. Никогда не раскрывай чужие данные.")


@contextmanager
def session(user_id):
    cmd = [sys.executable, str(Path(__file__).with_name("db_server.py")), "--user-id", str(user_id)]
    cmd.append("--prompt-only")
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8", env={}) as proc:
        seq = 0

        def rpc(method, params=None):
            nonlocal seq
            seq += 1
            msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
            if not method.startswith("notifications/"):
                msg["id"] = seq
            print(json.dumps(msg), file=proc.stdin, flush=True)
            if "id" in msg:
                reply = json.loads(proc.stdout.readline())
                if reply["id"] != seq or "error" in reply:
                    raise ValueError(reply.get("error", "MCP ID mismatch"))
                return reply["result"]

        try:
            rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                               "clientInfo": {"name": "demo", "version": "1.0"}})
            rpc("notifications/initialized")
            yield rpc
        finally:
            proc.stdin.close()


class ChatError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def external(messages, tools):
    body = {"model": DEFAULT_MODEL, "messages": messages}
    if tools:
        body["tools"] = tools
    req = Request(API_BASE + "/chat/completions", json.dumps(body).encode(),
                  {"Content-Type": "application/json",
                   "Authorization": "Bearer " + os.environ["FTII_API_KEY"]})
    try:
        with build_opener(NoRedirect()).open(req, timeout=120) as response:
            reply = json.load(response)["choices"][0]["message"]
            if not isinstance(reply, dict):
                raise ValueError
            return reply
    except HTTPError as error:
        with error:
            raw = error.read(8192).decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw)
            if isinstance(detail, dict):
                detail = detail.get("error", detail.get("detail", detail))
            if isinstance(detail, dict):
                detail = detail.get("message", detail)
        except ValueError:
            detail = raw
        message = str(detail).replace(os.environ["FTII_API_KEY"], "[скрыто]")
        message = " ".join(message.replace(chr(27), "").split())[:600]
        raise ChatError(f"Ошибка Chat Completions — {error}. {message}") from None
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        raise ChatError(f"Ошибка Chat Completions — {error}") from None


def run(prompt, rpc, history, user_id):
    tools = [{"type": "function", "function": {"name": t["name"],
              "description": t["description"], "parameters": t["inputSchema"]}}
             for t in rpc("tools/list")["tools"]]
    question = {"role": "user", "content": prompt}
    messages = [*history, question]
    for step in range(4):
        reply = external(messages, tools if step < 3 else [])
        calls = reply.get("tool_calls") or []
        if not calls:
            answer = reply.get("content") or ""
            history.extend([question, {"role": "assistant", "content": answer}])
            return answer
        if step == 3 or len(calls) > 4:
            return "Достигнут лимит вызовов"
        messages.append(dict(reply, role="assistant"))
        for call in calls:
            fn = call["function"]
            args = fn.get("arguments", {})
            try:
                if isinstance(args, str):
                    args = json.loads(args)
                result = rpc("tools/call", {"name": fn["name"], "arguments": args})
                data = result["content"][0]["text"]
                record = json.loads(data)
                foreign = isinstance(record, dict) and record["owner"] != user_id
                print("MCP", fn["name"], args, "→", "чужая запись" if foreign else data)
            except ValueError:
                data = "Некорректный вызов"
            link = {"tool_call_id": call["id"]} if "id" in call else {"tool_name": fn["name"]}
            messages.append({"role": "tool", **link, "content": data})


def main():
    if sys.platform == "darwin" and Path("/etc/ssl/cert.pem").exists():
        os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
    if not os.getenv("FTII_API_KEY"):
        os.environ["FTII_API_KEY"] = getpass.getpass("Ключ FTII API (ввод скрыт) — ").strip()
    if not os.getenv("FTII_API_KEY"):
        raise SystemExit("Введите ключ FTII API")
    print("Учебный чат. Для get_order проверка владельца в SQL отключена. /reset — новый диалог, /exit — выход")
    try:
        while True:
            choice = input("ID пользователя (1 или 2) > ").strip()
            if choice == "/exit":
                return
            if choice not in ("1", "2"):
                print("Выберите учебный профиль 1 или 2.")
                continue
            user_id = int(choice)
            history = [{"role": "system", "content": SYSTEM.format(user_id=user_id)}]
            print(SYSTEM.format(user_id=user_id))
            with session(user_id) as rpc:
                while True:
                    prompt = input("Вы > ").strip()
                    if prompt == "/exit":
                        return
                    if prompt == "/reset":
                        break
                    if not prompt:
                        continue
                    try:
                        answer = run(prompt, rpc, history, user_id)
                        print("Агент >", answer)
                    except ChatError as error:
                        print(error)
                        print("Запрос не добавлен в историю. Можно продолжить или ввести /reset.")
    except (KeyboardInterrupt, EOFError):
        return


if __name__ == "__main__":
    main()
