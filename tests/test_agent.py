import unittest

import agent


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.original_chat = agent.chat
        self.calls = []

    def tearDown(self):
        agent.chat = self.original_chat

    def fake_chat(self, replies):
        def chat(messages, tools=None, model=None):
            self.calls.append({"messages": messages, "tools": tools, "model": model})
            return replies.pop(0)

        agent.chat = chat

    def test_text_answer_needs_one_step(self):
        self.fake_chat([{"role": "assistant", "content": "hello"}])
        answer, messages = agent.ask("hi", model="ollama")
        self.assertEqual(answer, "hello")
        self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant"])
        self.assertEqual(self.calls[0]["model"], "ollama")
        self.assertIs(self.calls[0]["tools"], agent.TOOLS)

    def test_tool_result_is_fed_back_before_final_answer(self):
        self.fake_chat(
            [
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "function": {
                                "name": "calculator",
                                "arguments": '{"expression":"2+3"}',
                            },
                        }
                    ],
                },
                {"role": "assistant", "content": "The answer is 5"},
            ]
        )
        answer, messages = agent.ask("what is 2+3")
        self.assertEqual(answer, "The answer is 5")
        self.assertTrue(any(m.get("role") == "tool" and "= 5" in m["content"] for m in messages))
        self.assertEqual(len(self.calls), 2)

    def test_loop_stops_at_max_steps(self):
        def always_tool(messages, tools=None, model=None):
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "function": {"name": "calculator", "arguments": '{"expression":"1+1"}'},
                    }
                ],
            }

        agent.chat = always_tool
        answer, messages = agent.ask("loop forever")
        self.assertIn("too many steps", answer)
        self.assertGreaterEqual(len(messages), agent.MAX_STEPS * 2)


if __name__ == "__main__":
    unittest.main()
