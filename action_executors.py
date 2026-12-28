"""Application-owned executors for approved JARVIS actions."""
from __future__ import annotations
from threading import Event
from typing import Any
from orchestrator import ActionCancelled

def _check_cancelled(cancel_event: Event) -> None:
    if cancel_event.is_set():
        raise ActionCancelled("Action cancelled before its side effect began")

def _send_email(args: dict[str, str], cancel_event: Event) -> Any:
    _check_cancelled(cancel_event)
    from integrations import send_gmail_message
    return send_gmail_message(args["to"], args["subject"], args["body"], user_approved=True)

def _create_calendar_event(args: dict[str, str], cancel_event: Event) -> Any:
    _check_cancelled(cancel_event)
    from integrations import create_calendar_event
    return create_calendar_event(args["summary"], args["start"], args["end"],
                                 time_zone="Asia/Colombo", user_approved=True)

def _send_whatsapp(args: dict[str, str], cancel_event: Event) -> Any:
    _check_cancelled(cancel_event)
    from integrations import send_whatsapp_message
    return send_whatsapp_message(args["recipient"], args["message"], user_approved=True)

def _analyze_screen(args: dict[str, str], cancel_event: Event) -> str:
    _check_cancelled(cancel_event)
    from vision import capture_and_analyze_screen
    return capture_and_analyze_screen(args["question"], user_approved=True)

def _extract_screen_text(args: dict[str, str], cancel_event: Event) -> str:
    _check_cancelled(cancel_event)
    from ocr import capture_and_ocr_screen
    return capture_and_ocr_screen(user_approved=True)

def _get_status(args: dict[str, str], cancel_event: Event) -> Any:
    _check_cancelled(cancel_event)
    from integrations import integration_status
    return integration_status()


def _list_gmail_messages(args: dict[str, str], cancel_event: Event) -> Any:
    _check_cancelled(cancel_event)
    from google_integrations import list_gmail_messages
    return list_gmail_messages(max_results=int(args["max_results"]))

def _list_calendar_events(args: dict[str, str], cancel_event: Event) -> Any:
    _check_cancelled(cancel_event)
    from google_integrations import list_calendar_events
    return list_calendar_events(
        args["time_min"], args["time_max"],
        time_zone=args["time_zone"], max_results=20,
    )

def build_default_executors() -> dict[str, Any]:
    """Return only explicitly implemented, application-owned action executors."""
    return {
        "send_email": _send_email,
        "create_calendar_event": _create_calendar_event,
        "send_whatsapp": _send_whatsapp,
        "analyze_screen": _analyze_screen,
        "extract_screen_text": _extract_screen_text,
        "get_status": _get_status,
        "list_gmail_messages": _list_gmail_messages,
        "list_calendar_events": _list_calendar_events,
    }
