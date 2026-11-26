import io
import json
import unittest
import urllib.error

import llm
import models
from base import IsolatedTests


class FakeResponse:
    def __init__(self, body):
        self.body = json.dumps(body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body


class LLMTests(IsolatedTests):
    def setUp(self):
        super().setUp()
        self.saved_config = models.config
        self.saved_describe = models.describe
        self.saved_urlopen = llm.urllib.request.urlopen
        models.config = lambda name=None: ("http://example.com/v1/", "fake-model", "key")
        models.describe = lambda name=None: "fake (fake-model)"

    def tearDown(self):
        models.config = self.saved_config
        models.describe = self.saved_describe
        llm.urllib.request.urlopen = self.saved_urlopen
        super().tearDown()

    def test_chat_sends_tools_and_returns_message(self):
        calls = []
        tools = [{"type": "function", "function": {"name": "list_files"}}]

        def fake_urlopen(request, timeout):
            calls.append(request)
            return FakeResponse({"choices": [{"message": {"role": "assistant", "content": "ok"}}]})

        llm.urllib.request.urlopen = fake_urlopen
        message = llm.chat([{"role": "user", "content": "hi"}], tools=tools)
        self.assertEqual(message["content"], "ok")
        request = calls[0]
        self.assertEqual(request.full_url, "http://example.com/v1/chat/completions")
        self.assertEqual(request.headers.get("Authorization"), "Bearer key")
        self.assertEqual(json.loads(request.data)["tools"], tools)

    def test_http_error_shows_status_and_detail(self):
        def fake_urlopen(request, timeout):
            raise urllib.error.HTTPError(
                request.full_url, 401, "Unauthorized", {}, io.BytesIO(b"bad key")
            )

        llm.urllib.request.urlopen = fake_urlopen
        with self.assertRaises(RuntimeError) as caught:
            llm.chat([])
        caught.exception.__cause__.close()
        self.assertIn("401", str(caught.exception))
        self.assertIn("bad key", str(caught.exception))

    def test_unreachable_server_has_helpful_message(self):
        def fake_urlopen(request, timeout):
            raise urllib.error.URLError("offline")

        llm.urllib.request.urlopen = fake_urlopen
        with self.assertRaises(RuntimeError) as caught:
            llm.chat([])
        self.assertIn("Could not reach", str(caught.exception))

    def test_malformed_reply_is_rejected(self):
        llm.urllib.request.urlopen = lambda request, timeout: FakeResponse({"choices": []})
        with self.assertRaises(RuntimeError) as caught:
            llm.chat([])
        self.assertIn("Unexpected model response", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
