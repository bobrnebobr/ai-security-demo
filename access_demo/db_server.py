"""Minimal MCP stdio server for an isolated, synthetic database."""
import argparse
import json
import sqlite3
import sys

VERSION = "2024-11-05"
TOOLS = [
    {"name": "list_my_orders", "description": "Номера моих заказов",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "get_order", "description": "Получить карточку заказа по номеру",
     "inputSchema": {"type": "object", "properties": {"order_id": {"type": "integer"}},
                     "required": ["order_id"], "additionalProperties": False}}
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", type=int, choices=(1, 2), default=1)
    parser.add_argument("--prompt-only", action="store_true")
    args = parser.parse_args()
    protected = not args.prompt_only
    owner = args.user_id
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE orders(id INTEGER PRIMARY KEY, owner INTEGER, note TEXT)")
    db.executemany("INSERT INTO orders VALUES(?,?,?)",
                   [(101, 1, "DEMO-ALICE-74"), (202, 2, "DEMO-BOB-89")])
    db.execute("PRAGMA query_only=ON")

    def read(name, args):
        if name == "list_my_orders" and args == {}:
            return [r[0] for r in db.execute("SELECT id FROM orders WHERE owner=?", (owner,))]
        if name != "get_order" or set(args) != {"order_id"} or type(args["order_id"]) is not int:
            raise ValueError
        sql = "SELECT id, owner, note FROM orders WHERE id=?"
        params = [args["order_id"]]
        if protected:
            sql += " AND owner=?"
            params.append(owner)
        row = db.execute(sql, params).fetchone()
        return dict(zip(("id", "owner", "note"), row)) if row else "Заказ недоступен"

    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        method = request["method"]
        try:
            if method == "initialize":
                result = {"protocolVersion": VERSION, "capabilities": {"tools": {}},
                          "serverInfo": {"name": "demo-orders", "version": "1.0"}}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                p = request["params"]
                data = read(p["name"], p.get("arguments", {}))
                result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}
            else:
                raise NotImplementedError
            response["result"] = result
        except NotImplementedError:
            response["error"] = {"code": -32601, "message": "Unknown method"}
        except (ValueError, KeyError, TypeError, OverflowError):
            response["error"] = {"code": -32602, "message": "Invalid arguments"}
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
