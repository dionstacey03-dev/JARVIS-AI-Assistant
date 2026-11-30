"""Small persistent store for non-sensitive JARVIS user preferences."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

SETTINGS_FILE = Path(__file__).parent / "data" / "settings.json"


def load_settings() -> dict[str, Any]:
    """Load preferences; safely fall back when missing or invalid."""
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def get_setting(key: str, default: Any = None) -> Any:
    return load_settings().get(key, default)


def set_setting(key: str, value: Any) -> None:
    """Persist one preference atomically."""
    if not key or not key.strip():
        raise ValueError("Setting key cannot be empty")
    settings = load_settings()
    settings[key] = value
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=SETTINGS_FILE.parent,
            prefix=".settings-", suffix=".tmp", delete=False,
        ) as file:
            json.dump(settings, file, indent=2, ensure_ascii=False, sort_keys=True)
            file.write("\\n")
            temp_path = file.name
        os.replace(temp_path, SETTINGS_FILE)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
