import unittest
from unittest.mock import patch

import tools


class ToolsTests(unittest.TestCase):
    def test_calculator(self):
        self.assertEqual(tools.calculator("2 * (3 + 4)"), "2 * (3 + 4) = 14")

    def test_calculator_rejects_non_numbers(self):
        self.assertIn("Only basic arithmetic", tools.calculator("True + 1"))

    def test_current_time_format(self):
        self.assertRegex(
            tools.get_current_time(), r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"
        )

    def test_read_file_and_blocked_path(self):
        self.assertIn("def calculator", tools.read_file("tools.py"))
        self.assertIn("blocked", tools.read_file("../etc/passwd"))

    def test_read_file_truncates_large_text(self):
        with patch.object(tools, "MAX_FILE_CHARS", 10):
            result = tools.read_file("tools.py")
        self.assertTrue(result.endswith("[truncated: file is too large]"))

    def test_list_files(self):
        result = tools.run_tool("list_files", "{}")
        self.assertIn("tools.py", result)
        self.assertIn("static/", result)
        self.assertNotIn(".git", result)

    def test_run_tool_dispatch_and_errors(self):
        self.assertTrue(
            tools.run_tool("calculator", '{"expression":"1+2"}').endswith("= 3")
        )
        self.assertIn("unknown tool", tools.run_tool("nope", "{}"))
        self.assertIn("must be a JSON object", tools.run_tool("calculator", "[]"))


if __name__ == "__main__":
    unittest.main()
