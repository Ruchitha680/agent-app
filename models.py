import os

import db

PRESETS = {
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "gemma4:e2b-it-qat",
        "key_env": "LLM_API_KEY",
        "key_default": "ollama",
        "about": "local model, no key needed",
    },
    "chatgpt": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "key_env": "OPENAI_API_KEY",
        "key_default": "",
        "about": "OpenAI ChatGPT model",
    },
    "claude": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "anthropic/claude-3.5-sonnet",
        "key_env": "OPENROUTER_API_KEY",
        "key_default": "",
        "about": "Claude via OpenRouter",
    },
    "gemini": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "google/gemini-2.0-flash-001",
        "key_env": "OPENROUTER_API_KEY",
        "key_default": "",
        "about": "Gemini via OpenRouter",
    },
    "llama": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "meta-llama/llama-3.3-70b-instruct",
        "key_env": "OPENROUTER_API_KEY",
        "key_default": "",
        "about": "Llama via OpenRouter",
    },
    "custom": {
        "base_url": "http://localhost:8080/v1",
        "model": "local-llm",
        "key_env": "LLM_API_KEY",
        "key_default": "not-needed",
        "about": "your own OpenAI-compatible server",
    },
}

current = os.getenv("MODEL_PRESET", "ollama")


def _record(name):
    return db.get_model(name) or PRESETS.get(name)


def names():
    return sorted({*PRESETS, *(model["name"] for model in db.list_models())})


def about(name):
    record = _record(name)
    return record["about"] if record else ""


def get():
    return current


def set_current(name):
    global current
    name = name.strip().lower()
    record = _record(name)
    if not record:
        raise ValueError(f"Unknown model '{name}'. Type models to see the list.")
    if record.get("enabled") == 0:
        raise ValueError(f"Model '{name}' is disabled.")
    current = name


def config(name=None):
    use_overrides = name is None
    name = (name or current).strip().lower()
    record = _record(name)
    if not record:
        raise ValueError(f"Unknown model '{name}'. Type models to see the list.")
    if record.get("enabled") == 0:
        raise ValueError(f"Model '{name}' is disabled.")

    base_url = record["base_url"]
    model = record["model"]
    if use_overrides:
        base_url = os.getenv("LLM_BASE_URL") or base_url
        model = os.getenv("LLM_MODEL") or model

    api_key = os.getenv("LLM_API_KEY") if use_overrides else None
    api_key = api_key or os.getenv(record["key_env"]) or record["key_default"]
    if not api_key:
        raise RuntimeError(f"No API key for '{name}'. Set {record['key_env']} first.")
    return base_url, model, api_key


def describe(name=None):
    name = (name or current).strip().lower()
    record = _record(name)
    model = record["model"] if record else "unknown"
    return f"{name} ({model})"
