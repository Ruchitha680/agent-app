# Simple Agent

A tiny LLM agent built from scratch with Python's standard library. No frameworks,
no hidden magic — just the pieces every agent needs. It now runs as a full-stack
web app with a frontend, a backend API and a PostgreSQL database (with a SQLite
fallback for quick local development).

## Full-stack web app

Run the backend and open the browser UI:

```bash
cd ~/Desktop/agent-app
pip3 install -r requirements.txt
export DATABASE_URL="postgresql://user:password@localhost:5432/agent_app"
.venv/bin/python server.py
```

Then visit http://127.0.0.1:8000. The only third-party package is `psycopg`
(PostgreSQL driver); the rest is Python standard library, HTML, CSS and plain
JavaScript. If `DATABASE_URL` is not set, the app falls back to a local SQLite
file so you can try the UI without running a database server.

| Layer | Files | Responsibility |
| --- | --- | --- |
| Frontend | `static/index.html`, `static/style.css`, `static/app.js` | Chat bubbles, conversation list, model dropdown and model manager dialog |
| Backend | `server.py` | JSON API, static file serving, request validation, one chat lock per conversation |
| Database | `db.py` → PostgreSQL (`DATABASE_URL`) or SQLite (`AGENT_DB`) | Conversations, full message history (including tool calls) and model presets |
| Agent core | `models.py`, `llm.py`, `agent.py`, `tools.py` | Model config, HTTP calls to the model, think/act/observe loop, four tools |

Settings: `DATABASE_URL` (PostgreSQL connection string), `AGENT_DB` (SQLite
fallback, default `agent.db`), `HOST` (default `0.0.0.0`), `PORT` (default
`8000`) and `LLM_TIMEOUT` (default `120` seconds). `GET /api/health` reports
which database backend is active.

### Deploy to Render

`render.yaml` is a Render Blueprint that creates a free PostgreSQL instance and
a free Python web service:

1. Push this repository to GitHub/GitLab.
2. In Render, choose **New → Blueprint** and point it at the repository.
3. Set `OPENAI_API_KEY` when prompted (or set `MODEL_PRESET=gemini` and provide
   `OPENROUTER_API_KEY`). The blueprint already sets `MODEL_PRESET=chatgpt`,
   `HOST=0.0.0.0`, and injects `DATABASE_URL` from the managed database.
4. Render runs `pip install -r requirements.txt` and `python server.py`. Open
   the service URL; `/api/health` should show `"database": "postgresql"`.

Model presets are seeded into PostgreSQL on first start, so the dropdown is
ready immediately. Free web services sleep when idle, so the first request
after inactivity may take a few seconds. Never commit API keys: Render keeps
them as environment variables only.

### How the model is implemented here

Model presets are **database rows**, seeded from `models.PRESETS` on first start.
The frontend reads them with `GET /api/models`, shows a dropdown, and lets you
add, edit, enable or disable presets in the *Manage models* dialog. The selected
model is saved on each conversation, so switching models in the UI does not mix
histories. Every chat request passes that model name explicitly through
`server.py → agent.ask(model=...) → llm.chat(model=...) → models.config(name)`,
so one conversation can use Ollama and another can use ChatGPT.

API keys are still read only from environment variables. The database stores the
*name* of the key variable (for example `OPENAI_API_KEY`) and a non-secret default,
never the secret itself. The model list shows `key ready` or `needs <VAR>` so a
missing key is obvious instead of silently failing.

### API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | backend check |
| `GET` / `POST` | `/api/models` | list presets / add a preset |
| `PUT` / `DELETE` | `/api/models/<name>` | edit or toggle / delete a custom preset |
| `GET` / `POST` | `/api/conversations` | list / create conversations |
| `GET` / `PUT` / `DELETE` | `/api/conversations/<id>` | read, rename/reswitch model, delete |
| `POST` | `/api/chat` | send a message and run the agent loop |

Database tables: `models` (preset config), `conversations` (title, chosen model,
timestamps) and `messages` (role, content, `tool_calls` JSON, `tool_call_id`).
Message rows are what let the agent remember earlier turns and match each tool
result to the call that produced it.

### Run the terminal agent instead

Ollama is already installed and running on this machine with `gemma4:e2b-it-qat`,
so just run:

```bash
cd ~/Desktop/agent-app
.venv/bin/python main.py
```

If Ollama is not running, start it with `ollama serve`.

Extra setting: `LLM_TIMEOUT` (seconds, default `120`) controls how long we wait
for the model.

## Choosing a model

Six ready-made presets are included. All of them speak the same
OpenAI-compatible `/chat/completions` API, so the rest of the app never changes.

| Name | Model | Key needed |
| --- | --- | --- |
| `ollama` | gemma4:e2b-it-qat (local) | none |
| `chatgpt` | gpt-4o-mini | `OPENAI_API_KEY` |
| `claude` | anthropic/claude-3.5-sonnet | `OPENROUTER_API_KEY` |
| `gemini` | google/gemini-2.0-flash-001 | `OPENROUTER_API_KEY` |
| `llama` | meta-llama/llama-3.3-70b-instruct | `OPENROUTER_API_KEY` |
| `custom` | your own server | `LLM_API_KEY` |

Claude, Gemini and Llama go through OpenRouter with one key, so you only need
one account to try them. `chatgpt` uses your OpenAI key directly.

Pick one before starting:

```bash
export MODEL_PRESET=chatgpt
export OPENAI_API_KEY=your-key
.venv/bin/python main.py
```

Or switch while chatting, without restarting:

```
You: models
You: model claude
```

You can override any preset with `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`.
For example, point `custom` at a llama.cpp server:

```bash
export MODEL_PRESET=custom
export LLM_BASE_URL=http://localhost:8080/v1
export LLM_MODEL=local-llm
export LLM_API_KEY=not-needed
```

Keys are read from environment variables only. They are never printed or saved.

## Chat commands

| Command | What it does |
| --- | --- |
| `help` | show the command list |
| `models` | list all presets and show the current one |
| `model <name>` | switch to another model, e.g. `model chatgpt` |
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

### The five agent-core files

The web app reuses these unchanged in purpose; `models.py`, `llm.py` and
`agent.py` simply accept an optional model name so the backend can choose a
model per request.

**1. `models.py` — choosing the model**

A small dictionary of presets. Each preset stores a base URL, a model name, the
environment variable that holds its API key, and a short description.
`config()` returns the settings for the current preset, and `set_current()`
switches presets from the chat. No new packages are needed.

**2. `llm.py` — talking to the model**

It sends a standard OpenAI-compatible chat request using `urllib` (built into
Python). The important part is that we pass a `tools` list alongside `messages`,
which tells the model what functions it may call. The response message may
contain `tool_calls`; we simply return the whole message object.

Improvements in this version:
- The URL, model and key now come from the selected preset in `models.py`.
- HTTP errors now show the model's actual error text instead of a generic message.
- A malformed/empty model reply raises a clear error instead of crashing confusingly.
- The request timeout is configurable with `LLM_TIMEOUT`.

**3. `tools.py` — what the agent can do**

Each tool has two halves:

- A **description** in `TOOLS` (JSON schema: name, description, parameters). The
  model reads this to decide which tool to call and which arguments to supply.
- A **Python function** in `FUNCTIONS` that actually does the work.

`run_tool()` looks up the function by name, decodes the model's JSON arguments,
calls the function, and returns the result as a string. The four tools are
`calculator`, `get_current_time`, `read_file`, and `list_files`.

The calculator uses Python's `ast` module to evaluate arithmetic safely instead
of `eval()`, and `read_file` checks that the path stays inside the `agent-app`
folder, which is the allowed directory.

Improvements in this version:
- `bool` is no longer treated as a number by the calculator (`True` is rejected).
- `read_file` truncates very large files (10,000 characters) so the chat does not flood.
- `list_files` shows project files without hidden folders like `.git` or `__pycache__`.
- `run_tool` rejects arguments that are not a JSON object with a friendly error.

**4. `agent.py` — the loop (the heart of the agent)**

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

**5. `main.py` — the chat interface**

A small terminal loop that collects your questions and keeps the returned
message history, so the agent remembers earlier turns in the session.

Improvements in this version:
- A welcome banner and `help` command make it feel like a real chat product.
- `models` and `model <name>` switch providers live, keeping the same memory.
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

Later the `feature/models` branch added `models.py` and wired model switching
into `llm.py`, `main.py` and this README.

Every branch was merged back into `main`, so you can inspect the history with
`git log --graph --oneline --all`. The full-stack layer (`db.py`, `server.py` and
`static/`) was added afterwards on `main`.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Each source file has a matching test file: `test_models.py`, `test_llm.py`,
`test_tools.py`, `test_agent.py`, `test_db.py`, `test_server.py` and
`test_main.py` inside `tests/`. `tests/base.py` gives database tests a temporary
SQLite file, `tests/test_stack.py` checks the whole app and
`tests/test_edge_cases.py` checks bad input. They use a fake model client, so no
API key or network access is needed. To also run the PostgreSQL integration test
against a real server:

```bash
TEST_DATABASE_URL="postgresql://user:password@localhost:5432/agent_app_test" \
  .venv/bin/python -m unittest discover -s tests -v
```

That test drops and recreates its three tables in the target database, so use a
dedicated test database.

## Things to try

- Ask: "What is 45 * (12 + 7)?" and watch it call `calculator`.
- Ask: "What time is it?" and watch it call `get_current_time`.
- Ask: "Read main.py" and watch it call `read_file`.
- Ask: "What files are in this project?" and watch it call `list_files`.
- Type `clear`, then ask a follow-up question — the agent will have forgotten the past.
- Type `models`, then `model gemini` — the next answer comes from a different model.
- In the web app, open *Manage models* and add a preset pointing at any
  OpenAI-compatible server; it appears in the dropdown immediately.
- Start a second chat, pick another model, then switch back — each conversation
  keeps its own model and history in SQLite.
- Add a fifth tool: write its schema in `TOOLS`, its function in `FUNCTIONS`,
  and nothing else needs to change.
- Print the `messages` list inside `ask()` to see the full conversation.
