import os
import unittest
from unittest.mock import patch

import demo


class ChatTest(unittest.TestCase):
    def test_chat(self):
        prompts = ["1", "ошибка", "заказ", "ещё", "/reset", "2", "привет", "/exit"]
        call = {"id": "1", "function": {"name": "get_order", "arguments": '{"order_id":101}'}}
        with patch.dict(os.environ, {"FTII_API_KEY": "test"}), patch("builtins.input", side_effect=prompts), patch("demo.external") as api:
            api.side_effect = [demo.ChatError("400"), {"tool_calls": [call]},
                               {"content": "ответ"}, {"content": "ок"}, {"content": "привет"}]
            demo.main()
            messages = [c.args[0] for c in api.call_args_list]
            self.assertIn("ID 1", messages[1][0]["content"])
            self.assertIn("DEMO-ALICE", messages[2][-1]["content"])
            self.assertEqual([m["content"] for m in messages[3][1:]], ["заказ", "ответ", "ещё"])
            self.assertEqual(len(messages[4]), 2)
            self.assertIn("ID 2", messages[4][0]["content"])
