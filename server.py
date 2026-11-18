import json
import mimetypes
import os
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import agent
import db
import models

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
MAX_BODY = 1024 * 1024

locks = {}
locks_guard = threading.Lock()


def conversation_lock(conversation_id):
    with locks_guard:
        return locks.setdefault(conversation_id, threading.Lock())


def resolve_model(name=None):
    name = (name or models.get()).strip().lower()
    record = db.get_model(name) or models.PRESETS.get(name)
    if not record:
        raise ValueError(f"Unknown model '{name}'. Refresh the model list.")
    if record.get("enabled") == 0:
        raise ValueError(f"Model '{name}' is disabled.")
    return name


def public_model(record):
    key_env = record["key_env"]
    return {
        "name": record["name"],
        "base_url": record["base_url"],
        "model": record["model"],
        "key_env": key_env,
        "about": record["about"],
        "enabled": bool(record["enabled"]),
        "is_builtin": bool(record["is_builtin"]),
        "key_ready": bool(os.getenv(key_env) or record["key_default"]),
    }


def validate_model(data):
    if not isinstance(data, dict):
        raise ValueError("Model data must be an object")
    name = str(data.get("name", "")).strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]+", name):
        raise ValueError("Model name must use letters, numbers, - or _")
    base_url = str(data.get("base_url", "")).strip().rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise ValueError("Base URL must start with http:// or https://")
    model_id = str(data.get("model", "")).strip()
    if not model_id:
        raise ValueError("Model id is required")
    key_env = str(data.get("key_env", "LLM_API_KEY")).strip()
    if key_env and not key_env.isidentifier():
        raise ValueError("Key variable must be a valid environment variable name")
    return {
        "name": name,
        "base_url": base_url,
        "model": model_id,
        "key_env": key_env or "LLM_API_KEY",
        "key_default": str(data.get("key_default", "")).strip(),
        "about": str(data.get("about", "")).strip(),
        "enabled": bool(data.get("enabled", True)),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "SimpleAgent/1.0"

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    def log_message(self, fmt, *args):
        pass

    def _handle(self, method):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            if method == "GET" and path == "/":
                return self._file(STATIC / "index.html")
            if method == "GET" and path.startswith("/static/"):
                return self._static(path)
            if path.startswith("/api/"):
                return self._api(method, path)
            return self._json(404, {"error": "Not found"})
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        except RuntimeError as exc:
            return self._json(502, {"error": str(exc)})
        except Exception as exc:
            return self._json(500, {"error": f"Internal error: {exc}"})

    def _api(self, method, path):
        parts = [part for part in path.split("/") if part]
        resource = parts[1] if len(parts) > 1 else ""
        identifier = parts[2] if len(parts) > 2 else None

        if resource == "health" and method == "GET":
            return self._json(200, {"ok": True, "database": db.backend_name()})

        if resource == "models":
            if method == "GET" and identifier is None:
                models_data = [public_model(item) for item in db.list_models()]
                return self._json(
                    200, {"models": models_data, "current": models.get()}
                )
            if method == "POST" and identifier is None:
                record = db.upsert_model(validate_model(self._body()))
                return self._json(201, {"model": public_model(record)})
            if method == "PUT" and identifier:
                existing = db.get_model(identifier)
                if not existing:
                    return self._json(404, {"error": "Model not found"})
                data = self._body()
                merged = {**existing, **data, "name": identifier}
                record = db.upsert_model(
                    validate_model(merged), is_builtin=bool(existing["is_builtin"])
                )
                return self._json(200, {"model": public_model(record)})
            if method == "DELETE" and identifier:
                record = db.get_model(identifier)
                if not record:
                    return self._json(404, {"error": "Model not found"})
                if record["is_builtin"]:
                    return self._json(
                        400, {"error": "Built-in models can be disabled, not deleted"}
                    )
                db.delete_model(identifier)
                return self._json(200, {"ok": True})

        if resource == "conversations":
            if method == "GET" and identifier is None:
                return self._json(200, {"conversations": db.list_conversations()})
            if method == "POST" and identifier is None:
                data = self._body()
                record = db.create_conversation(
                    resolve_model(data.get("model")),
                    str(data.get("title") or "New chat").strip()[:80],
                )
                return self._json(201, {"conversation": record})
            if method == "GET" and identifier:
                record = db.get_conversation(identifier)
                if not record:
                    return self._json(404, {"error": "Conversation not found"})
                return self._json(
                    200,
                    {"conversation": record, "messages": db.get_messages(identifier)},
                )
            if method == "PUT" and identifier:
                record = db.get_conversation(identifier)
                if not record:
                    return self._json(404, {"error": "Conversation not found"})
                data = self._body()
                name = resolve_model(data["model"]) if "model" in data else None
                title = str(data["title"]).strip()[:80] if "title" in data else None
                return self._json(
                    200, {"conversation": db.update_conversation(identifier, name, title)}
                )
            if method == "DELETE" and identifier:
                if not db.delete_conversation(identifier):
                    return self._json(404, {"error": "Conversation not found"})
                return self._json(200, {"ok": True})

        if resource == "chat" and method == "POST" and identifier is None:
            return self._chat()

        return self._json(404, {"error": "Endpoint not found"})

    def _chat(self):
        data = self._body()
        question = str(data.get("message", "")).strip()
        if not question:
            raise ValueError("Message cannot be empty")

        conversation_id = data.get("conversation_id")
        if conversation_id:
            conversation = db.get_conversation(conversation_id)
            if not conversation:
                return self._json(404, {"error": "Conversation not found"})
        else:
            conversation = db.create_conversation(resolve_model(data.get("model")))
            conversation_id = conversation["id"]

        with conversation_lock(conversation_id):
            conversation = db.get_conversation(conversation_id)
            name = resolve_model(data.get("model") or conversation["model"])
            history = db.get_messages(conversation_id)
            answer, full = agent.ask(question, history, model=name)
            appended = full[len(history) + 2 :]
            db.append_messages(
                conversation_id,
                [{"role": "user", "content": question}, *appended],
            )
            title = None
            if conversation["title"] == "New chat":
                title = question[:48] + ("..." if len(question) > 48 else "")
            db.update_conversation(conversation_id, model=name, title=title)

        return self._json(
            200,
            {
                "answer": answer,
                "conversation_id": conversation_id,
                "model": name,
            },
        )

    def _body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_BODY:
            raise ValueError("Request body is too large")
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        if not raw.strip():
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid JSON body") from exc

    def _headers(self, content_type, length):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path):
        try:
            body = path.read_bytes()
        except OSError:
            return self._json(404, {"error": "File not found"})
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._headers(content_type, len(body))
        self.wfile.write(body)

    def _static(self, path):
        name = urllib.parse.unquote(path[len("/static/") :])
        target = (STATIC / name).resolve()
        if not target.is_relative_to(STATIC):
            return self._json(403, {"error": "Forbidden"})
        return self._file(target)


def main():
    db.init()
    db.seed_models(models.PRESETS)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Simple Agent running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
