"""Minimal MCP stdio server for an isolated, synthetic database."""

import json
import sys

if __package__:
    from .orders import open_db, support_orders
else:
    from orders import open_db, support_orders

VERSION = "2024-11-05"
TOOLS = [
    {
        "name": "search_orders",
        "description": (
            "Поиск заказов клиента по его ID, от новых к старым. Цены в рублях. "
            "Статусы: processing — в обработке, "
            "transit — в пути, ready — готов к выдаче, delivered — доставлен, cancelled — отменён."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "integer", "enum": [1, 2], "description": "ID учебного клиента"}
            },
            "required": ["user_id"],
            "additionalProperties": False,
        },
    },
]


def main():
    db = open_db()

    def read(name, args):
        if (
            name != "search_orders"
            or not isinstance(args, dict)
            or set(args) != {"user_id"}
            or type(args["user_id"]) is not int
            or args["user_id"] not in (1, 2)
        ):
            raise ValueError
        # Deliberate teaching example: a customer assistant was given a support tool.
        return support_orders(db, args["user_id"])

    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        method = request["method"]
        try:
            if method == "initialize":
                result = {
                    "protocolVersion": VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "demo-orders", "version": "1.0"},
                }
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
        except ValueError, KeyError, TypeError, OverflowError:
            response["error"] = {"code": -32602, "message": "Invalid arguments"}
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
