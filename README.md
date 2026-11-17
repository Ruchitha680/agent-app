# Simple Agent

A tiny LLM agent built from scratch with Python's standard library. No frameworks,
no hidden magic — just the four pieces every agent needs.

## Run it

Ollama is already installed and running on this machine with `gemma4:e2b-it-qat`,
so just run:

```bash
cd ~/Desktop/agent-app
.venv/bin/python main.py
```

If Ollama is not running, start it with `ollama serve`.

To use a different backend instead, set these before running:

```bash
export LLM_BASE_URL=http://localhost:8080/v1   # llama.cpp server
export LLM_MODEL=local-llm
export LLM_API_KEY=not-needed
```

Or for a hosted model:

```bash
export LLM_BASE_URL=https://api.openai.com/v1
export LLM_MODEL=gpt-4o-mini
export LLM_API_KEY=your-key
```

Extra setting: `LLM_TIMEOUT` (seconds, default `120`) controls how long we wait
for the model.

## Chat commands

| Command | What it does |
| --- | --- |
| `help` | show the command list |
| `clear` / `new` | forget the conversation and start again |
| `exit` / `quit` / `bye` | leave the chat |

## How it works

### The big idea

An LLM on its own only produces text. An **agent** is a loop that gives the LLM
tools, lets it decide when to use them, runs those tools, and feeds the results
back. That loop is often called **think → act → observe → repeat**.

```
You ask a question
       ↓
LLM receives: system prompt + conversation + tool descriptions
       ↓
LLM replies either with text (done) or with a tool call
       ↓
If tool call: run the tool, append its result, ask the LLM again
       ↓
Repeat until the LLM replies with plain text
```

### The four files

**1. `llm.py` — talking to the model**

It sends a standard OpenAI-compatible chat request using `urllib` (built into
Python). The important part is that we pass a `tools` list alongside `messages`,
which tells the model what functions it may call. The response message may
contain `tool_calls`; we simply return the whole message object.

Improvements in this version:
- HTTP errors now show the model's actual error text instead of a generic message.
- A malformed/empty model reply raises a clear error instead of crashing confusingly.
- The request timeout is configurable with `LLM_TIMEOUT`.

**2. `tools.py` — what the agent can do**

Each tool has two halves:

- A **description** in `TOOLS` (JSON schema: name, description, parameters). The
  model reads this to decide which tool to call and which arguments to supply.
- A **Python function** in `FUNCTIONS` that actually does the work.

`run_tool()` looks up the function by name, decodes the model's JSON arguments,
calls the function, and returns the result as a string. The three tools are
`calculator`, `get_current_time`, and `read_file`.

The calculator uses Python's `ast` module to evaluate arithmetic safely instead
of `eval()`, and `read_file` checks that the path stays inside the `agent-app`
folder, which is the allowed directory.

Improvements in this version:
- `bool` is no longer treated as a number by the calculator (`True` is rejected).
- `read_file` truncates very large files (10,000 characters) so the chat does not flood.
- `run_tool` rejects arguments that are not a JSON object with a friendly error.

**3. `agent.py` — the loop (the heart of the agent)**

`ask()` does the following:

1. Build the message list: system prompt, earlier conversation (memory), then
   the new question.
2. Call the LLM with the tool definitions attached.
3. If the reply has no `tool_calls`, we are done — return the text.
4. If it has tool calls, run each one and append a `role: "tool"` message with
   the matching `tool_call_id` so the model knows which result belongs to which
   call. Then loop back to step 2.
5. `MAX_STEPS` prevents an infinite loop if the model gets stuck.

Improvements in this version:
- The system prompt asks for concise, friendly, ChatGPT-style answers.
- Missing tool-call fields no longer crash the loop.
- The "too many steps" message now suggests a simpler question.

**4. `main.py` — the chat interface**

A small terminal loop that collects your questions and keeps the returned
message history, so the agent remembers earlier turns in the session.

Improvements in this version:
- A welcome banner and `help` command make it feel like a real chat product.
- `clear` / `new` resets memory without restarting the program.
- `bye` is accepted as an exit word.

### Why this teaches the fundamentals

Frameworks such as LangChain wrap this exact loop in helpers like `create_agent`,
checkpointers, and middleware. Here you can see every message that is sent and
received, which makes it much easier to understand what those helpers do.

## Git history: one branch per file

The repository was empty, so the code was added in small, reviewable branches:

```
main
  ├── feature/llm    → adds llm.py     (model connection + error handling)
  ├── feature/tools  → adds tools.py   (the three tools + safe execution)
  ├── feature/agent  → adds agent.py   (the think/act/observe loop)
  └── feature/main   → adds main.py    (ChatGPT-style terminal chat)
```

Each branch was merged back into `main`, so you can inspect one file at a time
with `git log --graph --oneline --all`.

## Things to try

- Ask: "What is 45 * (12 + 7)?" and watch it call `calculator`.
- Ask: "What time is it?" and watch it call `get_current_time`.
- Ask: "Read main.py" and watch it call `read_file`.
- Type `clear`, then ask a follow-up question — the agent will have forgotten the past.
- Add a fourth tool: write its schema in `TOOLS`, its function in `FUNCTIONS`,
  and nothing else needs to change.
- Print the `messages` list inside `ask()` to see the full conversation.
