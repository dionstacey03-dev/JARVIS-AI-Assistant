"""Persisted, conservative user-defined command aliases for JARVIS."""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

ALIASES_PATH = Path(__file__).resolve().parent / "data" / "command_aliases.json"
MAX_ALIASES = 50
MAX_ALIAS_LENGTH = 60
MAX_TARGET_LENGTH = 200

SAFE_EXACT_TARGETS = {
    "time", "what time is it", "tell me the time", "current time",
    "date", "what is the date", "what's the date", "today's date",
    "system information", "system info", "computer information",
    "computer info", "what computer am i using",
    "battery", "battery status", "battery level",
    "what is my battery level", "what's my battery level",
    "how much battery do i have", "how much battery is left",
    "what is on my screen", "what's on my screen",
    "what is on the screen", "what's on the screen",
    "look at my screen", "describe my screen", "analyze my screen",
}
SAFE_APPS = {"notepad", "calculator", "paint", "command prompt", "file explorer"}
SAFE_WEBSITES = {"youtube", "google", "github"}


def _normalize(value: str) -> str:
    return " ".join(value.casefold().strip().split())


def _safe_target(target: str) -> bool:
    normalized = _normalize(target)
    if normalized in SAFE_EXACT_TARGETS:
        return True
    for verb in ("open", "launch", "start"):
        prefix = verb + " "
        if normalized.startswith(prefix):
            name = normalized[len(prefix):]
            if name in SAFE_APPS or name in SAFE_WEBSITES:
                return True
    if normalized.startswith("go to "):
        return normalized[6:] in SAFE_WEBSITES
    for prefix in ("search google for ", "search youtube for "):
        if normalized.startswith(prefix) and normalized[len(prefix):].strip():
            return True
    return False


def _valid_name(name: str) -> bool:
    normalized = _normalize(name)
    return bool(
        normalized
        and len(normalized) <= MAX_ALIAS_LENGTH
        and re.fullmatch(r"[a-z0-9][a-z0-9 -]*", normalized)
    )


def load_aliases() -> dict[str, str]:
    """Load aliases; malformed local data safely falls back to an empty mapping."""
    try:
        raw = json.loads(ALIASES_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {}
        aliases: dict[str, str] = {}
        for name, target in raw.items():
            if (
                isinstance(name, str)
                and isinstance(target, str)
                and _valid_name(name)
                and _safe_target(target)
            ):
                aliases[_normalize(name)] = _normalize(target)
        return aliases
    except (OSError, json.JSONDecodeError, TypeError):
        return {}


def create_alias(name: str, target: str) -> tuple[bool, str]:
    normalized_name = _normalize(name)
    normalized_target = _normalize(target)
    if not _valid_name(normalized_name):
        return False, "Use a short alias with letters, numbers, and spaces."
    if len(normalized_target) > MAX_TARGET_LENGTH or not _safe_target(normalized_target):
        return False, "That target is not an allowed built-in command."
    aliases = load_aliases()
    if normalized_name in aliases:
        return False, "That alias already exists. Remove it first to change it."
    if len(aliases) >= MAX_ALIASES:
        return False, f"You can save up to {MAX_ALIASES} aliases."
    if normalized_name in {normalized_target, "list aliases", "show aliases"}:
        return False, "That alias name is reserved."
    aliases[normalized_name] = normalized_target
    _save_aliases(aliases)
    return True, f"Alias '{normalized_name}' now runs '{normalized_target}'."


def remove_alias(name: str) -> bool:
    normalized = _normalize(name)
    aliases = load_aliases()
    if normalized not in aliases:
        return False
    del aliases[normalized]
    _save_aliases(aliases)
    return True


def resolve_alias(name: str) -> str | None:
    return load_aliases().get(_normalize(name))


def _save_aliases(aliases: dict[str, str]) -> None:
    ALIASES_PATH.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=ALIASES_PATH.parent, delete=False
    ) as temporary:
        json.dump(aliases, temporary, indent=2, ensure_ascii=False)
        temporary.write("\n")
        temporary_path = Path(temporary.name)
    temporary_path.replace(ALIASES_PATH)
