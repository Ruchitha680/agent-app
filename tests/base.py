import os
import tempfile
import unittest

import db
import models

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


class IsolatedTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.saved_db = (db.DB_PATH, db.DATABASE_URL, db.USE_POSTGRES, db._schema_ready)
        self.saved_current = models.current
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
        db.DB_PATH, db.DATABASE_URL, db.USE_POSTGRES, db._schema_ready = self.saved_db
        models.current = self.saved_current
        self.temporary.cleanup()
