import os

import db
import models
from base import IsolatedTests


class ModelsTests(IsolatedTests):
    def test_presets_are_seeded_and_listed(self):
        self.assertIn("ollama", models.names())
        self.assertIn("chatgpt", models.names())
        self.assertEqual(models.about("ollama"), "local model, no key needed")

    def test_config_reads_key_from_environment(self):
        os.environ["OPENAI_API_KEY"] = "secret"
        base_url, model_name, key = models.config("chatgpt")
        self.assertEqual(base_url, "https://api.openai.com/v1")
        self.assertEqual(model_name, "gpt-4o-mini")
        self.assertEqual(key, "secret")

    def test_config_allows_environment_overrides(self):
        os.environ["LLM_BASE_URL"] = "http://example.com/v1/"
        os.environ["LLM_MODEL"] = "my-model"
        os.environ["LLM_API_KEY"] = "local-key"
        base_url, model_name, key = models.config()
        self.assertEqual(base_url, "http://example.com/v1/")
        self.assertEqual(model_name, "my-model")
        self.assertEqual(key, "local-key")

    def test_unknown_and_disabled_models_are_rejected(self):
        with self.assertRaises(ValueError):
            models.config("does-not-exist")
        db.set_model_enabled("ollama", False)
        with self.assertRaises(ValueError):
            models.set_current("ollama")

    def test_set_current_and_describe(self):
        models.set_current("CHATGPT")
        self.assertEqual(models.get(), "chatgpt")
        self.assertIn("gpt-4o-mini", models.describe())
