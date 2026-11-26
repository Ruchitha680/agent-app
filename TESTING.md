# Testing guide (plain English)

This file explains what the app does and how to check it, step by step, including
edge cases. No API key or internet is needed for the automated tests.

## 1. What the app does

The app is a small AI **agent** with a website.

- You ask a question.
- The AI either answers with text, or says "run this tool".
- The app runs the tool and sends the result back to the AI.
- This repeats until the AI gives a final answer. This loop is in `agent.py:13`.

The four tools in `tools.py` are:

| Tool | What it does |
| --- | --- |
| `calculator` | Safe arithmetic using Python's `ast` (not `eval`) |
| `get_current_time` | Returns the current date and time |
| `read_file` | Reads a text file only inside this folder, max 10,000 characters |
| `list_files` | Lists top-level files and folders, skipping hidden ones |

The other pieces:

- `models.py` — 6 ready-made model presets and API-key handling. Keys are read
  from environment variables only, never stored in the database.
- `llm.py` — sends the OpenAI-compatible HTTP request with Python's built-in
  `urllib`, and turns errors into clear messages.
- `db.py` — stores models, conversations and every message (including tool
  calls). SQLite by default (`agent.db`), PostgreSQL if `DATABASE_URL` is set.
- `server.py` — the JSON API and static file server, with one lock per
  conversation so two messages in the same chat cannot mix.
- `static/` — the browser UI (chat, conversation list, model manager).
- `main.py` — the older terminal chat interface.

## 2. Check the automated tests

```bash
cd ~/Desktop/agent-app
.venv/bin/python -m unittest discover -s tests -v
```

Expected: `Ran 54 tests ... OK (skipped=1)`.

There is one test file per source file: `test_models.py`, `test_llm.py`,
`test_tools.py`, `test_agent.py`, `test_db.py`, `test_server.py` and
`test_main.py`. They check one small piece each. `tests/base.py` gives the
database tests a temporary SQLite file, so no API key is needed.
`tests/test_stack.py` checks the whole app, and the 16 tests in
`tests/test_edge_cases.py` cover bad input, missing keys, unreachable models,
blocked paths, tool failures and the "too many steps" stop. One PostgreSQL test
is skipped unless you set `TEST_DATABASE_URL`.

To run the real PostgreSQL test against a **dedicated** test database:

```bash
TEST_DATABASE_URL="postgresql://user:password@localhost:5432/agent_app_test" \
  .venv/bin/python -m unittest discover -s tests -v
```

That test drops and recreates three tables in the target database.

## 3. Run the app

```bash
cd ~/Desktop/agent-app
.venv/bin/python server.py
```

Then open http://127.0.0.1:8000 in a browser. To stop it, press `Ctrl+C`.

Settings you can change before starting: `DATABASE_URL`, `AGENT_DB`, `HOST`,
`PORT`, `LLM_TIMEOUT`, `MODEL_PRESET`, and the provider key variables.

## 4. Check the output step by step

### A. Health and models

```bash
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/models
```

- Health should say `{"ok": true, "database": "sqlite"}` (or `"postgresql"`).
- Models should list 6 presets. Each shows `key_ready: true` or `false`.
  `ollama` and `custom` are ready without a key; the others need a key.

### B. Create a conversation and chat

```bash
curl -X POST http://127.0.0.1:8000/api/conversations \
  -H 'Content-Type: application/json' -d '{"model":"ollama"}'

curl -X POST http://127.0.0.1:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"What is 45 * (12 + 7)?","model":"ollama"}'
```

Expected answer: `45 * (12 + 7) = 855`. The response also contains a
`conversation_id`. Use it to check the saved history:

```bash
curl http://127.0.0.1:8000/api/conversations/PASTE_ID_HERE
```

Expected message roles in order: `user`, `assistant` (with `tool_calls`),
`tool`, `assistant`. The title becomes the first question.

### C. Browser UI

1. Page loads with chat bubbles, conversation list, model dropdown and
   "Manage models" button.
2. Send a question. An answer appears and a new conversation is titled.
3. Refresh the page. The conversation and messages are still there.
4. Start a second chat, pick another model, switch back. Each chat keeps its
   own model and history.
5. Open "Manage models": add a preset, disable one, delete a custom one.

### D. Terminal chat (Ollama must be running)

```bash
.venv/bin/python main.py
```

Try `help`, `models`, `What time is it?`, `Read main.py`,
`What files are in this project?`, `model gemini`, `model nonexistent`, `clear`,
`bye`, and pressing Enter on an empty line.

## 5. Edge cases and what you should see

| Case | How to trigger | Expected output |
| --- | --- | --- |
| Empty chat message | `POST /api/chat` with `{"message":""}` | HTTP 400 `Message cannot be empty` |
| Unknown model | `{"model":"does-not-exist"}` | HTTP 400 `Unknown model...` |
| Disabled model | Disable a model, then use it | HTTP 400 `Model ... is disabled` |
| Missing API key | Use `chatgpt` with no `OPENAI_API_KEY` | HTTP 502 `No API key for 'chatgpt'. Set OPENAI_API_KEY first.` |
| Model server down | Stop Ollama, ask a question | HTTP 502 `Could not reach ... start it with 'ollama serve'` |
| Bad JSON body | Send `{bad` to a POST endpoint | HTTP 400 `Invalid JSON body` |
| Huge body | Send more than 1 MB | HTTP 400 `Request body is too large` |
| Unknown conversation | Use a fake `conversation_id` | HTTP 404 `Conversation not found` |
| Delete a built-in model | `DELETE /api/models/ollama` | HTTP 400 `Built-in models can be disabled, not deleted` |
| Invalid model name | `{"name":"Bad Name!"}` | HTTP 400 `Model name must use letters, numbers, - or _` |
| Bad base URL | `"base_url":"ftp://..."` | HTTP 400 `Base URL must start with http:// or https://` |
| Static path escape | `GET /static/../../etc/passwd` | HTTP 403 `Forbidden` |
| Unknown URL | `GET /totally-wrong` | HTTP 404 `Not found` |
| Unknown tool call | Fake model returns tool name `nope` | `Error: unknown tool 'nope'` |
| Tool arguments not an object | Arguments `"[]"` | `Error: tool arguments must be a JSON object` |
| `True` in calculator | `calculator("True+1")` | `Error: Only basic arithmetic is supported` |
| Division by zero | `calculator("1/0")` | `Error: division by zero` |
| Path escape in read_file | `read_file("../../etc/passwd")` | `Error: Access outside the allowed directory is blocked.` |
| Missing file | `read_file("nope.txt")` | `Error: [Errno 2] ...` |
| Very large file | Read a file over 10,000 characters | Text plus `[truncated: file is too large]` |
| Model stuck calling tools | Fake model always returns a tool call | `I stopped because I used too many steps...` |
| Two chats at once | Parallel `/api/chat` to the same conversation | Serialized by a lock, no mixed history |

## 6. Where each check lives in the code

- Tool loop and stop limit: `agent.py:13`, `agent.py:40`
- Tools and safety: `tools.py:76`, `tools.py:101`, `tools.py:114`, `tools.py:134`
- Model/key rules: `models.py:70`, `models.py:81`
- HTTP validation and errors: `server.py:53`, `server.py:97`, `server.py:230`
- Conversation lock: `server.py:24`, `server.py:206`
- Storage: `db.py:109`, `db.py:285`, `db.py:311`
- Tests: `tests/test_models.py`, `tests/test_llm.py`, `tests/test_tools.py`,
  `tests/test_agent.py`, `tests/test_db.py`, `tests/test_server.py`,
  `tests/test_main.py`, plus `tests/test_stack.py`, `tests/test_edge_cases.py`
  and the shared setup in `tests/base.py`
