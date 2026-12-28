"""Consent-based Gmail and Google Calendar adapters for local JARVIS.

OAuth tokens are stored in the operating system credential vault via keyring.
No Google account data or credentials are sent to the hosted JARVIS API.
"""
from __future__ import annotations

import base64
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime
from email.mime.text import MIMEText
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

KEYRING_SERVICE = "JARVIS Google OAuth"
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]
CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar.events"]


class GoogleOAuthError(RuntimeError):
    """Raised when Google OAuth or an API request cannot be completed."""


def _scopes(service: str) -> list[str]:
    if service == "gmail":
        return GMAIL_SCOPES
    if service == "calendar":
        return CALENDAR_SCOPES
    raise ValueError("service must be gmail or calendar")


def _keyring():
    try:
        import keyring
    except ImportError as error:
        raise GoogleOAuthError("Install optional Google integration dependencies from requirements-google.txt.") from error
    backend = keyring.get_keyring()
    if getattr(backend, "priority", 0) <= 0:
        raise GoogleOAuthError("No secure operating-system credential vault is available; refusing plaintext token storage.")
    return keyring


def _client_config() -> dict[str, Any]:
    client_id = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise GoogleOAuthError("Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET for a Google Desktop OAuth client.")
    return {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }


def connect_google(service: str) -> str:
    """Open Google's user-consent flow and save tokens in the OS credential vault."""
    scopes = _scopes(service)
    keyring = _keyring()
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as error:
        raise GoogleOAuthError("Install optional Google integration dependencies from requirements-google.txt.") from error
    flow = InstalledAppFlow.from_client_config(_client_config(), scopes=scopes)
    credentials = flow.run_local_server(
        host="localhost", port=0, open_browser=True,
        access_type="offline", prompt="consent",
    )
    keyring.set_password(KEYRING_SERVICE, service, credentials.to_json())
    return f"{service.title()} account authorization completed. Tokens are stored in the OS credential vault."


def _credentials(service: str):
    keyring = _keyring()
    token_json = keyring.get_password(KEYRING_SERVICE, service)
    if not token_json:
        raise GoogleOAuthError(f"{service.title()} is not connected. Run connect_google('{service}') first.")
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        credentials = Credentials.from_authorized_user_info(json.loads(token_json), scopes=_scopes(service))
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            keyring.set_password(KEYRING_SERVICE, service, credentials.to_json())
        if not credentials.valid:
            raise GoogleOAuthError(f"{service.title()} authorization has expired. Reconnect the account.")
        return credentials
    except GoogleOAuthError:
        raise
    except Exception as error:
        raise GoogleOAuthError(f"Could not refresh {service.title()} authorization. Reconnect the account.") from error


def _google_service(service: str):
    try:
        from googleapiclient.discovery import build
        import httplib2
    except ImportError as error:
        raise GoogleOAuthError("Install optional Google integration dependencies from requirements-google.txt.") from error
    api, version = ("gmail", "v1") if service == "gmail" else ("calendar", "v3")
    return build(
        api, version, credentials=_credentials(service),
        http=httplib2.Http(timeout=15), cache_discovery=False,
    )


def google_service_status() -> dict[str, str]:
    """Report saved authorization state without exposing token material."""
    statuses = {}
    for service in ("gmail", "calendar"):
        try:
            token = _keyring().get_password(KEYRING_SERVICE, service)
            statuses[service] = "authorization saved" if token else "not connected"
        except GoogleOAuthError:
            statuses[service] = "secure credential vault unavailable"
    return statuses


def verify_google_connection(service: str) -> str:
    """Verify saved Google OAuth with a harmless read-only API request."""
    if service == "gmail":
        _google_service("gmail").users().getProfile(userId="me").execute()
    elif service == "calendar":
        _google_service("calendar").events().list(calendarId="primary", maxResults=1, singleEvents=True).execute()
    else:
        raise ValueError("service must be gmail or calendar")
    return "authenticated"


def disconnect_google(service: str) -> bool:
    """Revoke a saved Google token where possible, then remove it from the OS vault."""
    _scopes(service)
    keyring = _keyring()
    token_json = keyring.get_password(KEYRING_SERVICE, service)
    if not token_json:
        return False
    try:
        token_data = json.loads(token_json)
        token = token_data.get("refresh_token") or token_data.get("token")
        if token:
            request = urllib.request.Request(
                "https://oauth2.googleapis.com/revoke",
                data=urllib.parse.urlencode({"token": token}).encode("ascii"),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=10):
                    pass
            except Exception:
                # Local deletion still ensures JARVIS cannot reuse the saved credential.
                pass
    finally:
        keyring.delete_password(KEYRING_SERVICE, service)
    return True


def list_gmail_messages(query: str = "", max_results: int = 10) -> list[dict[str, str]]:
    """Return message IDs, thread IDs, and snippets only (not full message bodies)."""
    if not isinstance(max_results, int) or not 1 <= max_results <= 50:
        raise ValueError("max_results must be between 1 and 50")
    service = _google_service("gmail")
    response = service.users().messages().list(
        userId="me", q=(query or "").strip(), maxResults=max_results
    ).execute()
    messages = response.get("messages", []) or []
    results = []
    for item in messages:
        metadata = service.users().messages().get(
            userId="me", id=item["id"], format="metadata",
            metadataHeaders=["Subject", "From", "Date"],
        ).execute()
        headers = {
            header.get("name", "").lower(): header.get("value", "")
            for header in metadata.get("payload", {}).get("headers", [])
        }
        results.append({
            "id": item["id"],
            "thread_id": item.get("threadId", ""),
            "snippet": metadata.get("snippet", ""),
            "subject": headers.get("subject", ""),
            "from": headers.get("from", ""),
            "date": headers.get("date", ""),
        })
    return results


def send_gmail_message(to: str, subject: str, body: str, *, user_approved: bool = False) -> dict[str, str]:
    """Send an email only after explicit approval of the final recipient and content."""
    if not user_approved:
        raise PermissionError("Explicit user approval is required before sending an email.")
    recipient = (to or "").strip()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", recipient):
        raise ValueError("A valid recipient email address is required.")
    if not (subject or "").strip() or not (body or "").strip():
        raise ValueError("Email subject and body are required.")
    message = MIMEText(body, "plain", "utf-8")
    message["to"] = recipient
    message["subject"] = subject.strip()
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    response = _google_service("gmail").users().messages().send(
        userId="me", body={"raw": raw}
    ).execute()
    return {"status": "sent", "message_id": response.get("id", "")}


def _parse_event_time(value: str, time_zone: str) -> datetime:
    try:
        zone = ZoneInfo(time_zone)
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError, ZoneInfoNotFoundError) as error:
        raise ValueError("Provide valid ISO 8601 event times and an installed IANA time zone.") from error
    return parsed.replace(tzinfo=zone) if parsed.tzinfo is None else parsed.astimezone(zone)


def list_calendar_events(time_min: str, time_max: str, *, time_zone: str = "Asia/Colombo", max_results: int = 20) -> list[dict[str, str]]:
    if isinstance(max_results, bool) or not isinstance(max_results, int) or not 1 <= max_results <= 100:
        raise ValueError("max_results must be between 1 and 100")
    start = _parse_event_time(time_min, time_zone)
    end = _parse_event_time(time_max, time_zone)
    if start >= end:
        raise ValueError("time_min must be earlier than time_max")
    response = _google_service("calendar").events().list(
        calendarId="primary", timeMin=start.isoformat(), timeMax=end.isoformat(),
        maxResults=max_results, singleEvents=True, orderBy="startTime",
    ).execute()
    return [
        {"id": event.get("id", ""), "summary": event.get("summary", ""),
         "start": event.get("start", {}).get("dateTime", event.get("start", {}).get("date", "")),
         "end": event.get("end", {}).get("dateTime", event.get("end", {}).get("date", "")),
         "html_link": event.get("htmlLink", "")}
        for event in response.get("items", [])
    ]


def create_calendar_event(
    summary: str, start: str, end: str, *, time_zone: str = "Asia/Colombo",
    description: str = "", user_approved: bool = False,
) -> dict[str, str]:
    """Create an event only after the user approves its final details."""
    if not user_approved:
        raise PermissionError("Explicit user approval is required before creating a calendar event.")
    if not (summary or "").strip():
        raise ValueError("Event title is required.")
    starts_at = _parse_event_time(start, time_zone)
    ends_at = _parse_event_time(end, time_zone)
    if starts_at >= ends_at:
        raise ValueError("Event end must be later than its start.")
    event = {
        "summary": summary.strip(),
        "description": description.strip(),
        "start": {"dateTime": starts_at.isoformat(), "timeZone": time_zone},
        "end": {"dateTime": ends_at.isoformat(), "timeZone": time_zone},
    }
    result = _google_service("calendar").events().insert(
        calendarId="primary", body=event
    ).execute()
    return {"status": "created", "event_id": result.get("id", ""), "html_link": result.get("htmlLink", "")}
