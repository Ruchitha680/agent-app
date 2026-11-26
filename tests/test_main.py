import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import main
import models


class MainTests(unittest.TestCase):
    def test_show_help_lists_commands(self):
        output = StringIO()
        with redirect_stdout(output):
            main.show_help()
        self.assertIn("model <name>", output.getvalue())
        self.assertIn("clear / new", output.getvalue())

    def test_show_models_marks_current_model(self):
        output = StringIO()
        with patch.object(models, "names", return_value=["ollama", "chatgpt"]), \
             patch.object(models, "get", return_value="ollama"), \
             patch.object(models, "about", return_value="test model"), \
             patch.object(models, "describe", return_value="ollama (local)"):
            with redirect_stdout(output):
                main.show_models()
        self.assertIn("* ollama", output.getvalue())
        self.assertIn("Current: ollama (local)", output.getvalue())

    def test_main_handles_commands_and_chat(self):
        inputs = iter(["help", "models", "clear", "hello", "bye"])
        output = StringIO()

        def fake_ask(question, history):
            return "fake answer", [*history, {"role": "assistant", "content": "fake answer"}]

        with patch("builtins.input", lambda prompt="": next(inputs)), \
             patch.object(main, "ask", fake_ask), \
             patch.object(main, "show_help"), \
             patch.object(main, "show_models"), \
             patch.object(models, "describe", return_value="fake (fake)"), \
             redirect_stdout(output):
            main.main()

        self.assertIn("Agent: fake answer", output.getvalue())
        self.assertIn("Goodbye!", output.getvalue())


if __name__ == "__main__":
    unittest.main()
