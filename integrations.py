"""Optional external integrations with explicit configuration and approval gates.

This module never stores credentials in source code. Gmail and Calendar are reported
as configuration-ready only; their OAuth adapters are intentionally opt-in follow-up
work rather than silently using a user's account.
"""
from __future__ import annotations
import json
import os
import re
import urllib.error
import urllib.request

def integration_status() -> dict[str, str]:
    google = google_integration_status()
    return {
        "ollama": "configured" if os.getenv("OLLAMA_HOST") or _ollama_available_hint() else "local service expected",
        "gmail": google.get("gmail", "not connected"),
        "calendar": google.get("calendar", "not connected"),
        "whatsapp": "configured" if all(os.getenv(k) for k in ("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID")) else "not connected",
    }

def _ollama_available_hint() -> bool:
    return bool(os.getenv("OLLAMA_MODEL") or os.getenv("JARVIS_MODEL"))

def google_integration_status() -> dict[str, str]:
    """Return saved OAuth state without reading or exposing credential values."""
    try:
        from google_integrations import google_service_status
        return google_service_status()
    except Exception:
        return {"gmail": "not connected", "calendar": "not connected"}


def send_gmail_message(to: str, subject: str, body: str, *, user_approved: bool = False) -> dict[str, str]:
    from google_integrations import send_gmail_message as send
    return send(to, subject, body, user_approved=user_approved)


def create_calendar_event(summary: str, start: str, end: str, *, user_approved: bool = False, **kwargs) -> dict[str, str]:
    from google_integrations import create_calendar_event as create
    return create(summary, start, end, user_approved=user_approved, **kwargs)


def send_whatsapp_message(to: str, message: str, *, user_approved: bool = False) -> dict[str, str]:
    """Send via Meta WhatsApp Cloud API only after explicit approval."""
    if not user_approved:
        raise PermissionError("Explicit user approval is required before sending a WhatsApp message.")
    token = os.getenv("WHATSAPP_ACCESS_TOKEN")
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    version = os.getenv("WHATSAPP_API_VERSION", "v23.0")
    if not token or not phone_id:
        raise RuntimeError("Configure WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID first.")
    if not re.fullmatch(r"\d{5,30}", phone_id):
        raise ValueError("WHATSAPP_PHONE_NUMBER_ID must contain only digits.")
    if not re.fullmatch(r"v\d+\.\d+", version):
        raise ValueError("WHATSAPP_API_VERSION must use the format vNN.N.")
    raw_recipient = (to or "").strip()
    if not re.fullmatch(r"\+?[0-9\s().-]+", raw_recipient):
        raise ValueError("Provide a valid international phone number and a non-empty message.")
    recipient = re.sub(r"\D", "", raw_recipient)
    if not re.fullmatch(r"[1-9]\d{7,14}", recipient) or not isinstance(message, str) or not message.strip():
        raise ValueError("Provide a valid international phone number and a non-empty message.")
    if len(message) > 4096:
        raise ValueError("WhatsApp text messages cannot exceed 4096 characters.")
    payload = json.dumps({
        "messaging_product": "whatsapp", "to": recipient,
        "type": "text", "text": {"body": message}
    }).encode("utf-8")
    request = urllib.request.Request(
        f"https://graph.facebook.com/{version}/{phone_id}/messages",
        data=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
        return {"status": "sent", "message_id": data.get("messages", [{}])[0].get("id", "")}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"WhatsApp API returned HTTP {exc.code}: {detail}") from exc
