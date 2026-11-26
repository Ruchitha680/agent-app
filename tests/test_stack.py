import json
import os
import tempfile
import threading
import unittest
import urllib.request
from contextlib import closing
from http.server import ThreadingHTTPServer

import agent
import db
import models
import server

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


class StackTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        db.configure(database_url="", db_path=os.path.join(self.temporary.name, "test.db"))
        db.init()
        db.seed_models(models.PRESETS)
        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)

    def tearDown(self):
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.temporary.cleanup()

    def request(self, base, path, body=None, method=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            base + path,
            data=data,
            method=method or ("POST" if data is not None else "GET"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def fake_chat(self, replies, seen):
        def chat(messages, tools=None, model=None):
            seen.append(model)
            return replies.pop(0)

        original = agent.chat
        agent.chat = chat
        return original

    def tool_reply(self):
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "calculator",
                        "arguments": json.dumps({"expression": "2 + 3"}),
                    },
                }
            ],
        }

    def test_database_models_are_seeded_and_editable(self):
        names = [record["name"] for record in db.list_models()]
        self.assertIn("ollama", names)
        self.assertIn("chatgpt", names)

        record = db.upsert_model(
            {
                "name": "myllm",
                "base_url": "http://example.com/v1/",
                "model": "local",
                "key_env": "MY_KEY",
                "key_default": "",
                "about": "test",
                "enabled": True,
            }
        )
        self.assertEqual(record["base_url"], "http://example.com/v1")
        self.assertFalse(db.delete_model("ollama"))
        self.assertEqual(db.set_model_enabled("myllm", False)["enabled"], 0)
        self.assertTrue(db.delete_model("myllm"))

    def test_config_uses_requested_model_and_environment_key(self):
        os.environ["OPENAI_API_KEY"] = "secret"
        base_url, model_name, key = models.config("chatgpt")
        self.assertEqual(base_url, "https://api.openai.com/v1")
        self.assertEqual(model_name, "gpt-4o-mini")
        self.assertEqual(key, "secret")

        db.upsert_model(
            {
                "name": "myllm",
                "base_url": "http://example.com/v1",
                "model": "local",
                "key_env": "MY_KEY",
                "key_default": "",
                "about": "test",
                "enabled": True,
            }
        )
        os.environ["MY_KEY"] = "custom-secret"
        self.assertEqual(models.config("myllm")[2], "custom-secret")
        db.set_model_enabled("myllm", False)
        with self.assertRaises(ValueError):
            models.config("myllm")

    def test_messages_round_trip_including_tool_calls(self):
        conversation = db.create_conversation("ollama")
        tool_call = {
            "id": "call_1",
            "type": "function",
            "function": {"name": "calculator", "arguments": "{}"},
        }
        db.append_messages(
            conversation["id"],
            [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": None, "tool_calls": [tool_call]},
                {"role": "tool", "content": "5", "tool_call_id": "call_1"},
            ],
        )
        history = db.get_messages(conversation["id"])
        self.assertEqual(history[0]["content"], "hi")
        self.assertEqual(history[1]["tool_calls"][0]["id"], "call_1")
        self.assertEqual(history[2]["tool_call_id"], "call_1")

        db.delete_conversation(conversation["id"])
        self.assertEqual(db.get_messages(conversation["id"]), [])

    def test_agent_executes_tools_and_uses_selected_model(self):
        replies = [self.tool_reply(), {"role": "assistant", "content": "The answer is 5"}]
        seen = []
        original = self.fake_chat(replies, seen)
        try:
            answer, full = agent.ask("what is 2 + 3", model="ollama")
        finally:
            agent.chat = original
        self.assertEqual(answer, "The answer is 5")
        self.assertEqual(seen, ["ollama", "ollama"])
        self.assertTrue(
            any(message.get("role") == "tool" and "= 5" in message["content"] for message in full)
        )

    def test_http_api_manages_models_and_conversations(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{httpd.server_port}"
        try:
            self.assertTrue(self.request(base, "/api/health")["ok"])
            listing = self.request(base, "/api/models")
            self.assertTrue(any(model["name"] == "ollama" for model in listing["models"]))

            conversation = self.request(
                base, "/api/conversations", {"model": "ollama"}, method="POST"
            )["conversation"]
            conversation_id = conversation["id"]
            self.assertEqual(
                self.request(base, f"/api/conversations/{conversation_id}")["messages"], []
            )

            updated = self.request(
                base,
                f"/api/conversations/{conversation_id}",
                {"model": "custom", "title": "Renamed"},
                method="PUT",
            )["conversation"]
            self.assertEqual(updated["title"], "Renamed")
            self.assertEqual(updated["model"], "custom")

            created = self.request(
                base,
                "/api/models",
                {
                    "name": "testmodel",
                    "base_url": "http://example.com/v1",
                    "model": "local",
                    "key_env": "MY_KEY",
                    "key_default": "not-needed",
                    "about": "test",
                    "enabled": True,
                },
                method="POST",
            )["model"]
            self.assertEqual(created["name"], "testmodel")
            self.request(
                base, f"/api/models/{created['name']}", {"enabled": False}, method="PUT"
            )
            disabled = [
                model
                for model in self.request(base, "/api/models")["models"]
                if model["name"] == "testmodel"
            ][0]
            self.assertFalse(disabled["enabled"])
            self.request(base, f"/api/models/{created['name']}", method="DELETE")

            self.request(base, f"/api/conversations/{conversation_id}", method="DELETE")
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join()

    def test_chat_endpoint_persists_full_tool_history(self):
        replies = [self.tool_reply(), {"role": "assistant", "content": "The answer is 5"}]
        seen = []
        original = self.fake_chat(replies, seen)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{httpd.server_port}"
        try:
            conversation = self.request(
                base, "/api/conversations", {"model": "ollama"}, method="POST"
            )["conversation"]
            result = self.request(
                base,
                "/api/chat",
                {
                    "message": "what is 2 + 3",
                    "conversation_id": conversation["id"],
                    "model": "ollama",
                },
                method="POST",
            )
            self.assertEqual(result["answer"], "The answer is 5")
            self.assertEqual(seen, ["ollama", "ollama"])
            detail = self.request(base, f"/api/conversations/{conversation['id']}")
            roles = [message["role"] for message in detail["messages"]]
            self.assertEqual(roles, ["user", "assistant", "tool", "assistant"])
            self.assertEqual(detail["conversation"]["title"], "what is 2 + 3")
        finally:
            agent.chat = original
            httpd.shutdown()
            httpd.server_close()
            thread.join()


@unittest.skipUnless(
    os.getenv("TEST_DATABASE_URL"), "set TEST_DATABASE_URL to run PostgreSQL tests"
)
class PostgresTests(unittest.TestCase):
    def clear_tables(self):
        with closing(db.connect()) as conn:
            for table in ("messages", "conversations", "models"):
                conn.execute(f"DROP TABLE IF EXISTS {table}")
            conn.commit()

    def setUp(self):
        self.saved_path = db.DB_PATH
        db.configure(database_url=os.environ["TEST_DATABASE_URL"])
        self.clear_tables()
        db.init()

    def tearDown(self):
        self.clear_tables()
        db.configure(database_url="", db_path=self.saved_path)

    def test_postgres_presets_conversations_and_tool_messages(self):
        db.seed_models(models.PRESETS)
        names = [item["name"] for item in db.list_models()]
        self.assertIn("ollama", names)
        self.assertIn("chatgpt", names)

        conversation = db.create_conversation("ollama", "PG chat")
        tool_call = {
            "id": "call_1",
            "type": "function",
            "function": {"name": "calculator", "arguments": "{}"},
        }
        db.append_messages(
            conversation["id"],
            [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": None, "tool_calls": [tool_call]},
                {"role": "tool", "content": "5", "tool_call_id": "call_1"},
            ],
        )
        history = db.get_messages(conversation["id"])
        self.assertEqual(history[1]["tool_calls"][0]["id"], "call_1")
        self.assertEqual(history[2]["tool_call_id"], "call_1")

        renamed = db.update_conversation(conversation["id"], title="Renamed")
        self.assertEqual(renamed["title"], "Renamed")
        self.assertTrue(db.delete_conversation(conversation["id"]))

        with closing(db.connect()) as conn:
            row = conn.execute("SELECT current_database() AS name").fetchone()
        self.assertTrue(row["name"])


if __name__ == "__main__":
    unittest.main()
