import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import db
import server
from base import IsolatedTests


class ServerTests(IsolatedTests):
    def setUp(self):
        super().setUp()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        super().tearDown()

    def request(self, path):
        url = f"http://127.0.0.1:{self.httpd.server_port}{path}"
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def test_validate_model_normalizes_fields(self):
        result = server.validate_model(
            {
                "name": " MyLocal ",
                "base_url": "http://example.com/v1/",
                "model": " local ",
                "enabled": True,
            }
        )
        self.assertEqual(result["name"], "mylocal")
        self.assertEqual(result["base_url"], "http://example.com/v1")
        self.assertEqual(result["model"], "local")
        self.assertEqual(result["key_env"], "LLM_API_KEY")

    def test_validate_model_rejects_bad_fields(self):
        valid = {
            "name": "validname",
            "base_url": "http://example.com/v1",
            "model": "local",
        }
        for field, value in (("name", "Bad Name!"), ("base_url", "ftp://x")):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    server.validate_model({**valid, field: value})

    def test_resolve_model_checks_existence_and_enabled(self):
        self.assertEqual(server.resolve_model(" OLLAMA "), "ollama")
        with self.assertRaises(ValueError):
            server.resolve_model("does-not-exist")
        db.set_model_enabled("ollama", False)
        with self.assertRaises(ValueError):
            server.resolve_model("ollama")

    def test_public_model_reports_key_without_leaking_it(self):
        own = server.public_model(db.get_model("ollama"))
        self.assertTrue(own["key_ready"])
        os.environ["OPENAI_API_KEY"] = "secret"
        remote = server.public_model(db.get_model("chatgpt"))
        self.assertTrue(remote["key_ready"])
        self.assertNotIn("secret", remote.values())

    def test_conversation_lock_is_shared_per_conversation(self):
        first = server.conversation_lock("abc")
        self.assertIs(first, server.conversation_lock("abc"))
        self.assertIsNot(first, server.conversation_lock("other"))

    def test_health_endpoint(self):
        status, payload = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True, "database": "sqlite"})


if __name__ == "__main__":
    unittest.main()
