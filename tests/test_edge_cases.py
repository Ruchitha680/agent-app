import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import agent
import db
import models
import server
import tools

ENV_KEYS = (
    "LLM_API_KEY",
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "MY_KEY",
    "LLM_MODEL",
    "LLM_BASE_URL",
    "MODEL_PRESET",
    "DATABASE_URL",
)


class EdgeCaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        db.configure(database_url="", db_path=os.path.join(self.temporary.name, "test.db"))
        db.init()
        db.seed_models(models.PRESETS)
        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.temporary.cleanup()

    def request(self, path, body=None, method=None, raw=None):
        data = (
            raw
            if raw is not None
            else (json.dumps(body).encode("utf-8") if body is not None else None)
        )
        request = urllib.request.Request(
            self.base + path,
            data=data,
            method=method or ("POST" if data is not None else "GET"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            payload = json.loads(exc.read().decode("utf-8"))
            exc.close()
            return exc.code, payload

    def new_conversation(self, model="ollama"):
        status, payload = self.request(
            "/api/conversations", {"model": model}, method="POST"
        )
        self.assertEqual(status, 201)
        return payload["conversation"]["id"]

    def test_empty_chat_message_is_rejected(self):
        status, payload = self.request("/api/chat", {"message": "   "})
        self.assertEqual(status, 400)
        self.assertIn("Message cannot be empty", payload["error"])

    def test_unknown_model_is_rejected(self):
        status, payload = self.request(
            "/api/chat", {"message": "hi", "model": "does-not-exist"}
        )
        self.assertEqual(status, 400)
        self.assertIn("Unknown model", payload["error"])

    def test_disabled_model_is_rejected(self):
        status, _ = self.request("/api/models/ollama", {"enabled": False}, method="PUT")
        self.assertEqual(status, 200)
        status, payload = self.request("/api/chat", {"message": "hi", "model": "ollama"})
        self.assertEqual(status, 400)
        self.assertIn("disabled", payload["error"])

    def test_missing_api_key_returns_bad_gateway(self):
        conversation_id = self.new_conversation()
        status, payload = self.request(
            "/api/chat",
            {
                "message": "hi",
                "conversation_id": conversation_id,
                "model": "chatgpt",
            },
        )
        self.assertEqual(status, 502)
        self.assertIn("OPENAI_API_KEY", payload["error"])

    def test_unreachable_model_returns_bad_gateway(self):
        db.upsert_model(
            {
                "name": "down",
                "base_url": "http://127.0.0.1:9/v1",
                "model": "local",
                "key_env": "LLM_API_KEY",
                "key_default": "not-needed",
                "about": "test",
                "enabled": True,
            }
        )
        conversation_id = self.new_conversation()
        status, payload = self.request(
            "/api/chat",
            {"message": "hi", "conversation_id": conversation_id, "model": "down"},
        )
        self.assertEqual(status, 502)
        self.assertIn("Could not reach", payload["error"])

    def test_invalid_json_body_is_rejected(self):
        status, payload = self.request("/api/models", raw=b"{bad", method="POST")
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "Invalid JSON body")

    def test_oversized_body_is_rejected(self):
        with socket.create_connection(("127.0.0.1", self.httpd.server_port), timeout=10) as sock:
            header = (
                "POST /api/models HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{self.httpd.server_port}\r\n"
                "Content-Type: application/json\r\n"
                f"Content-Length: {1024 * 1024 + 1}\r\n"
                "Connection: close\r\n\r\n"
            )
            sock.sendall(header.encode("utf-8"))
            response = b""
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                response += chunk
        self.assertIn(b"400 Bad Request", response)
        self.assertIn(b"Request body is too large", response)

    def test_unknown_conversation_returns_404(self):
        status, payload = self.request("/api/conversations/doesnotexist")
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"], "Conversation not found")

    def test_unknown_endpoint_and_static_escape(self):
        status, payload = self.request("/totally-wrong")
        self.assertEqual(status, 404)
        self.assertIn("Not found", payload["error"])

        status, payload = self.request("/static/%2e%2e/%2e%2e/etc/passwd")
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "Forbidden")

    def test_builtin_model_cannot_be_deleted(self):
        status, payload = self.request("/api/models/ollama", method="DELETE")
        self.assertEqual(status, 400)
        self.assertIn("Built-in models", payload["error"])

    def test_invalid_model_fields_are_rejected(self):
        valid = {
            "name": "validname",
            "base_url": "http://example.com/v1",
            "model": "local",
            "key_env": "MY_KEY",
            "about": "test",
            "enabled": True,
        }
        cases = (
            ("name", "Bad Name!", "Model name must use letters"),
            ("base_url", "ftp://example.com/v1", "Base URL must start"),
            ("model", "", "Model id is required"),
            ("key_env", "not-valid", "Key variable must be"),
        )
        for field, value, message in cases:
            with self.subTest(field=field):
                data = {**valid, field: value}
                status, payload = self.request("/api/models", data, method="POST")
                self.assertEqual(status, 400)
                self.assertIn(message, payload["error"])

    def test_tool_safety_edge_cases(self):
        self.assertEqual(tools.run_tool("nope", "{}"), "Error: unknown tool 'nope'")
        self.assertEqual(
            tools.run_tool("calculator", "[]"),
            "Error: tool arguments must be a JSON object",
        )
        self.assertIn("Error:", tools.run_tool("calculator", "{bad"))
        self.assertIn("Only basic arithmetic", tools.calculator("True+1"))
        self.assertIn("division by zero", tools.calculator("1/0"))
        self.assertIn(
            "Access outside the allowed directory", tools.read_file("../../etc/passwd")
        )
        self.assertIn("Error:", tools.read_file("nope.txt"))

    def test_list_files_tool(self):
        result = tools.run_tool("list_files", "{}")
        self.assertIn("tools.py", result)
        self.assertIn("README.md", result)
        self.assertIn("static/", result)
        self.assertNotIn(".git", result)
        self.assertNotIn("__pycache__", result)

    def test_large_file_is_truncated(self):
        original = tools.MAX_FILE_CHARS
        tools.MAX_FILE_CHARS = 10
        try:
            result = tools.read_file("tools.py")
        finally:
            tools.MAX_FILE_CHARS = original
        self.assertTrue(result.endswith("[truncated: file is too large]"))

    def test_agent_stops_after_max_steps(self):
        def always_tool(messages, tools=None, model=None):
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "loop",
                        "type": "function",
                        "function": {
                            "name": "calculator",
                            "arguments": '{"expression":"1+1"}',
                        },
                    }
                ],
            }

        original = agent.chat
        agent.chat = always_tool
        try:
            answer, full = agent.ask("loop forever")
        finally:
            agent.chat = original
        self.assertIn("too many steps", answer)
        self.assertGreaterEqual(len(full), agent.MAX_STEPS * 2)

    def test_missing_tool_call_fields_do_not_crash(self):
        replies = [
            {"role": "assistant", "content": None, "tool_calls": [{"function": {}}]},
            {"role": "assistant", "content": "ok"},
        ]

        def chat(messages, tools=None, model=None):
            return replies.pop(0)

        original = agent.chat
        agent.chat = chat
        try:
            answer, full = agent.ask("hi")
        finally:
            agent.chat = original
        self.assertEqual(answer, "ok")
        self.assertTrue(any(message.get("tool_call_id") == "" for message in full))


if __name__ == "__main__":
    unittest.main()
