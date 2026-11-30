"""Pluggable AI providers and safe provider routing for JARVIS V3.

Cloud credentials are read only from environment variables and are never returned
by this module. In auto mode, cloud is attempted first when configured, with
local Ollama as a fallback.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class ProviderError(RuntimeError):
    """Raised when no configured AI provider can answer."""


def _cloud_endpoint() -> str:
    """Return a validated OpenAI-compatible chat-completions endpoint."""
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ProviderError("OPENAI_BASE_URL must use HTTPS (HTTP is allowed only for loopback).")
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ProviderError("OPENAI_BASE_URL is not a valid provider base URL.")
    path = parsed.path.rstrip("/")
    if path.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _cloud_chat(messages: list[dict[str, Any]]) -> str:
    """Call an OpenAI-compatible endpoint using the standard library."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ProviderError("Cloud provider is not configured: OPENAI_API_KEY is missing.")

    payload = {
        "model": os.getenv("JARVIS_CLOUD_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o-mini")),
        "messages": messages,
    }
    request = urllib.request.Request(
        _cloud_endpoint(),
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        # Do not include request headers or credentials in surfaced errors.
        raise ProviderError(f"Cloud provider returned HTTP {error.code}.") from error
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise ProviderError("Cloud provider is unavailable or returned invalid JSON.") from error

    try:
        content = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise ProviderError("Cloud provider returned an unexpected response.") from error
    if isinstance(content, list):
        content = "".join(
            item.get("text", "") for item in content if isinstance(item, dict)
        )
    if not isinstance(content, str) or not content.strip():
        raise ProviderError("Cloud provider returned an empty response.")
    return content.strip()


def _ollama_chat(messages: list[dict[str, Any]]) -> str:
    """Call the configured local Ollama model."""
    try:
        from ollama import chat
        result = chat(model=os.getenv("JARVIS_MODEL", "llama3"), messages=messages)
        content = result["message"]["content"]
    except Exception as error:
        raise ProviderError("Local Ollama is unavailable or failed to respond.") from error
    if not isinstance(content, str) or not content.strip():
        raise ProviderError("Local Ollama returned an empty response.")
    return content.strip()


class AIProviderRouter:
    """Route requests to local, cloud, or cloud-with-local-fallback providers."""

    def __init__(self, mode: str | None = None):
        self.mode = (mode or os.getenv("JARVIS_PROVIDER", "auto")).strip().lower()

    def chat(self, messages: list[dict[str, Any]]) -> str:
        if self.mode not in {"auto", "local", "cloud"}:
            raise ProviderError("JARVIS_PROVIDER must be auto, local, or cloud.")

        if self.mode == "local":
            return _ollama_chat(messages)
        if self.mode == "cloud":
            return _cloud_chat(messages)

        errors: list[str] = []
        if os.getenv("OPENAI_API_KEY", "").strip():
            try:
                return _cloud_chat(messages)
            except ProviderError as error:
                errors.append(str(error))
        try:
            return _ollama_chat(messages)
        except ProviderError as error:
            errors.append(str(error))

        raise ProviderError("No AI provider could answer. " + " ".join(errors))
