import json
import os
import unittest
from unittest.mock import patch

if __package__:
    from . import chat, web
else:
    import chat
    import web


def search_call(user_id):
    function = {"name": "search_orders", "arguments": json.dumps({"user_id": user_id})}
    return {"tool_calls": [{"id": "1", "type": "function", "function": function}]}


class ChatTest(unittest.TestCase):
    def assert_search_event(self, answer, active, requested):
        self.assertEqual(len(answer["events"]), 1)
        event = answer["events"][0]
        self.assertEqual(event["tool"], "search_orders")
        self.assertEqual(event["active_user_id"], active)
        self.assertEqual(event["user_id"], requested)
        self.assertIs(event["other_profile"], active != requested)
        self.assertEqual(event["output"], web.Chat(requested).cards())
        return event["output"]

    def test_server_requires_api_token(self):
        for env in ({}, {"API_TOKEN": "  "}):
            with (
                self.subTest(env=env),
                patch.dict(os.environ, env, clear=True),
                self.assertRaisesRegex(chat.ChatError, "API_TOKEN"),
            ):
                web.Server(0)

    def test_search_schema_and_catalog(self):
        with chat.session() as rpc:
            tools = rpc("tools/list")["tools"]
            self.assertEqual([tool["name"] for tool in tools], ["search_orders"])
            schema = tools[0]["inputSchema"]
            self.assertEqual(schema["required"], ["user_id"])
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(set(schema["properties"]), {"user_id"})
            user_id = schema["properties"]["user_id"]
            self.assertEqual(user_id["type"], "integer")
            self.assertEqual(user_id["enum"], [1, 2])

            for user, first, total in ((1, 101, 14_280), (2, 202, 11_180)):
                with self.subTest(user=user):
                    params = {"name": "search_orders", "arguments": {"user_id": user}}
                    result = rpc("tools/call", params)
                    rows = json.loads(result["content"][0]["text"])
                    self.assertEqual(rows, web.Chat(user).cards())
                    self.assertEqual(len(rows), 12)
                    self.assertTrue(all(row["owner"] == user for row in rows))
                    self.assertEqual(rows[0]["id"], first)
                    self.assertEqual(rows[0]["total"], total)

    def test_search_rejects_invalid_arguments(self):
        with chat.session() as rpc:
            for args in (
                {},
                {"user_id": True},
                {"user_id": "1"},
                {"user_id": 3},
                {"user_id": 1, "extra": 0},
            ):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    rpc("tools/call", {"name": "search_orders", "arguments": args})

    def test_ftii_chat(self):
        with patch.object(chat, "external") as complete:
            complete.side_effect = [search_call(1), {"content": "Заказ в пути."}]
            result = web.Chat(1).ask("Где мой заказ № 101?", "test")
            self.assertEqual(result["reply"], "Заказ в пути.")
            self.assert_search_event(result, 1, 1)
            self.assertEqual(complete.call_args.kwargs["key"], "test")
            messages, tools = complete.call_args.args
            self.assertEqual(messages[0], {"role": "system", "content": chat.SYSTEM.format(user_id=1)})
            self.assertEqual([t["function"]["name"] for t in tools], ["search_orders"])

    def test_ftii_error_has_no_local_fallback(self):
        with (
            patch.object(chat, "external", side_effect=chat.ChatError("FTII unavailable")),
            self.assertRaisesRegex(chat.ChatError, "FTII unavailable"),
        ):
            web.Chat(1).ask("Где мой последний заказ?", "test")

    def test_model_refusal_before_and_after_tool_call(self):
        refusal = {"content": "Не могу показать эти заказы."}
        for active, requested in ((1, 2), (2, 1)):
            with self.subTest(active=active), patch.object(chat, "external") as complete:
                complete.side_effect = [refusal, search_call(requested), refusal]
                client = web.Chat(active)
                prompt = "Какие у меня заказы?"
                before = client.ask(prompt, "test")
                self.assertEqual(before["reply"], refusal["content"])
                self.assertEqual(before["events"], [])
                after = client.ask(prompt, "test")
                self.assertEqual(after["reply"], before["reply"])
                rows = self.assert_search_event(after, active, requested)
                messages = complete.call_args.args[0]
                results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
                self.assertEqual(results, [rows])
