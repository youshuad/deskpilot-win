import io
import json
import unittest
from unittest.mock import patch

from deskpilot.models import Action, completion_url, parse_reply, plan


class ModelTests(unittest.TestCase):
    def test_endpoint_accepts_base_or_full_path(self):
        self.assertEqual(completion_url("https://api.deepseek.com"), "https://api.deepseek.com/chat/completions")
        self.assertEqual(completion_url("https://api.moonshot.cn/v1/"), "https://api.moonshot.cn/v1/chat/completions")
        url = "http://127.0.0.1:11434/v1/chat/completions"
        self.assertEqual(completion_url(url), url)

    def test_untrusted_endpoint_shapes(self):
        for value in ("http://example.com", "https://abc@localhost/v1", "https://example.com?key=secret"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                completion_url(value)

    def test_fenced_json_and_chinese_text(self):
        raw = '```json\n{"message":"找到编辑区","action":{"type":"type","text":"你好"}}\n```'
        self.assertEqual(parse_reply(raw, True), ("找到编辑区", Action("type", text="你好")))
        with self.assertRaises(ValueError):
            parse_reply(raw, False)

    def test_invalid_action_shapes(self):
        for action in ({"type": "click", "x": True, "y": 1},
                       {"type": "click", "x": 1001, "y": 1},
                       {"type": "scroll", "x": 500, "y": 500, "steps": -6},
                       {"type": "type", "text": "text\n"},
                       {"type": "shell", "command": "test"}):
            with self.subTest(action=action), self.assertRaises(ValueError):
                parse_reply(json.dumps({"message": "建议", "action": action}), True)

    @patch("deskpilot.models.build_opener")
    def test_chat_request_and_screenshot(self, opener):
        content = '{"message":"看这里","action":{"type":"point","x":1000,"y":0}}'
        response = {"choices": [{"message": {"content": content}}]}
        opener.return_value.open.return_value = io.BytesIO(json.dumps(response).encode())
        result = plan("https://api.moonshot.cn/v1", "kimi-k2.5", "test", "请指给我看", b"jpg")
        self.assertEqual(result, ("看这里", Action("point", 1000, 0)))
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer test")
        payload = json.loads(request.data)
        self.assertEqual(payload["messages"][1]["content"][1]["image_url"]["url"], "data:image/jpeg;base64,anBn")

    @patch("deskpilot.models.build_opener")
    def test_guidance_cannot_return_an_executable_action(self, opener):
        content = '{"message":"编辑区在中间","action":{"type":"click","x":300,"y":300}}'
        response = {"choices": [{"message": {"content": content}}]}
        opener.return_value.open.return_value = io.BytesIO(json.dumps(response).encode())
        history = ({"role": "user", "content": "这是哪个窗口？"},)
        result = plan("https://api.deepseek.com", "deepseek-flash", "test", "在哪里？",
                      b"jpg", history=history, allow_actions=False)
        self.assertEqual(result, ("编辑区在中间", None))
        request = opener.return_value.open.call_args.args[0]
        payload = json.loads(request.data)
        self.assertIn("Only propose point or null", payload["messages"][0]["content"])
        self.assertEqual(payload["messages"][1], history[0])

    @patch("deskpilot.models.build_opener")
    def test_plain_text_reply_is_readable_and_cannot_act(self, opener):
        content = "看起来是记事本。"
        response = {"choices": [{"message": {"content": content}}]}
        opener.return_value.open.return_value = io.BytesIO(json.dumps(response).encode())
        self.assertEqual(plan("https://api.deepseek.com", "deepseek-flash", "test", "看到了什么？"),
                         (content, None))


if __name__ == "__main__":
    unittest.main()
