from llm import chat
from tools import TOOLS, run_tool

SYSTEM_PROMPT = (
    "You are a helpful, friendly assistant. Answer clearly and concisely. "
    "Use the available tools whenever they help answer accurately. "
    "If a tool returns an error, explain it briefly instead of hiding it."
)

MAX_STEPS = 8


def ask(question, history=None, model=None):
    history = history or []
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
    messages.append({"role": "user", "content": question})

    for _ in range(MAX_STEPS):
        reply = chat(messages, tools=TOOLS, model=model)
        messages.append(reply)

        tool_calls = reply.get("tool_calls") or []
        if not tool_calls:
            return reply.get("content") or "", messages

        for call in tool_calls:
            function = call.get("function", {})
            result = run_tool(
                function.get("name", ""),
                function.get("arguments", "{}"),
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": result,
                }
            )

    return "I stopped because I used too many steps. Try a simpler question.", messages
