"""Read-only inventory of local Ollama model disk usage."""
from __future__ import annotations

import json
import math
import urllib.request


OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"


def _format_bytes(value: int) -> str:
    """Format a byte count using readable binary units."""
    amount = float(max(0, value))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if amount < 1024 or unit == "TB":
            return f"{amount:.1f} {unit}" if unit != "B" else f"{int(amount)} B"
        amount /= 1024
    return f"{amount:.1f} TB"


def get_ollama_model_storage() -> str:
    """Report installed Ollama models and their stored sizes."""
    request = urllib.request.Request(OLLAMA_TAGS_URL, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, TimeoutError):
        return "I could not read local Ollama model storage. Make sure Ollama is running and try again."
    if not isinstance(payload, dict):
        return "Ollama returned an unexpected model-storage response."
    models = payload.get("models", [])
    if not isinstance(models, list):
        return "Ollama returned an unexpected model list."
    valid = []
    for model in models:
        if not isinstance(model, dict):
            continue
        name = str(model.get("name", "")).strip()
        size = model.get("size")
        if not name or isinstance(size, bool) or not isinstance(size, (int, float)):
            continue
        if not math.isfinite(size) or size < 0:
            continue
        valid.append((name, int(size)))
    if not valid:
        return "Ollama is running, but no local model sizes were found."
    valid.sort(key=lambda item: item[1], reverse=True)
    total = sum(size for _, size in valid)
    lines = [f"Local Ollama models use approximately {_format_bytes(total)} across {len(valid)} model(s):"]
    lines.extend(f"- {name}: {_format_bytes(size)}" for name, size in valid)
    lines.append("This is a read-only report; no models were changed.")
    return "\n".join(lines)
