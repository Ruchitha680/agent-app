import db
from base import IsolatedTests


class DBTests(IsolatedTests):
    def test_sqlite_backend_and_presets(self):
        self.assertEqual(db.backend_name(), "sqlite")
        names = [record["name"] for record in db.list_models()]
        self.assertIn("ollama", names)
        self.assertIn("chatgpt", names)
        db.set_model_enabled("ollama", False)
        enabled = [record["name"] for record in db.list_models(include_disabled=False)]
        self.assertNotIn("ollama", enabled)

    def test_model_create_toggle_and_delete(self):
        saved = {
            "name": "mylocal",
            "base_url": "http://example.com/v1/",
            "model": "local",
            "key_env": "MY_KEY",
            "key_default": "not-needed",
            "about": "test",
            "enabled": True,
        }
        record = db.upsert_model(saved)
        self.assertEqual(record["base_url"], "http://example.com/v1")
        self.assertEqual(db.set_model_enabled("mylocal", False)["enabled"], 0)
        self.assertTrue(db.delete_model("mylocal"))
        self.assertIsNone(db.get_model("mylocal"))
        self.assertFalse(db.delete_model("ollama"))

    def test_conversation_and_message_round_trip(self):
        conversation = db.create_conversation("ollama", "Test chat")
        db.append_messages(
            conversation["id"],
            [
                {"role": "user", "content": "hi"},
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {"id": "call_1", "function": {"name": "calculator", "arguments": "{}"}}
                    ],
                },
                {"role": "tool", "content": "5", "tool_call_id": "call_1"},
            ],
        )
        messages = db.get_messages(conversation["id"])
        self.assertEqual([m["role"] for m in messages], ["user", "assistant", "tool"])
        self.assertEqual(messages[1]["tool_calls"][0]["id"], "call_1")
        self.assertEqual(messages[2]["tool_call_id"], "call_1")
        updated = db.update_conversation(conversation["id"], title="Renamed")
        self.assertEqual(updated["title"], "Renamed")
        self.assertTrue(db.delete_conversation(conversation["id"]))
        self.assertEqual(db.get_messages(conversation["id"]), [])
