import json
import os
import urllib.error
import urllib.request

import models

TIMEOUT = int(os.getenv("LLM_TIMEOUT", "120"))


def chat(messages, tools=None, model=None):
    base_url, model_name, api_key = models.config(model)
    payload = {"model": model_name, "messages": messages}
    if tools:
        payload["tools"] = tools

    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"{models.describe()} returned HTTP {exc.code}: {detail}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Could not reach {models.describe()} at {base_url}. "
            "For Ollama, start it with 'ollama serve'."
        ) from exc

    try:
        return body["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Unexpected model response: {body}") from exc
