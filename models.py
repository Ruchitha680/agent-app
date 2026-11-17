import os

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


def names():
    return list(PRESETS)


def get():
    return current


def set_current(name):
    global current
    name = name.strip().lower()
    if name not in PRESETS:
        raise ValueError(f"Unknown model '{name}'. Type models to see the list.")
    current = name


def config():
    preset = PRESETS[current]
    base_url = os.getenv("LLM_BASE_URL") or preset["base_url"]
    model = os.getenv("LLM_MODEL") or preset["model"]
    api_key = (
        os.getenv("LLM_API_KEY")
        or os.getenv(preset["key_env"])
        or preset["key_default"]
    )
    if not api_key:
        raise RuntimeError(
            f"No API key for '{current}'. Set {preset['key_env']} first."
        )
    return base_url, model, api_key


def describe():
    model = os.getenv("LLM_MODEL") or PRESETS[current]["model"]
    return f"{current} ({model})"
