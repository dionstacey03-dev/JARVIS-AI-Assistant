"""Tests for approval-gated Google account adapters."""
import base64
import unittest
from unittest.mock import MagicMock, patch

import google_integrations as google


class GoogleIntegrationTests(unittest.TestCase):
    def test_service_scope_selection_rejects_unknown_service(self):
        self.assertIn("https://www.googleapis.com/auth/gmail.readonly", google._scopes("gmail"))
        self.assertIn("https://www.googleapis.com/auth/calendar.events", google._scopes("calendar"))
        with self.assertRaises(ValueError):
            google._scopes("drive")

    def test_oauth_requires_desktop_client_credentials(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(google.GoogleOAuthError):
                google._client_config()

    def test_email_send_requires_approval_before_api_access(self):
        with patch.object(google, "_google_service") as service:
            with self.assertRaises(PermissionError):
                google.send_gmail_message("person@example.com", "Hello", "Body")
        service.assert_not_called()

    def test_email_send_validates_recipient_and_content(self):
        with patch.object(google, "_google_service") as service:
            with self.assertRaises(ValueError):
                google.send_gmail_message("not-an-email", "Hello", "Body", user_approved=True)
            with self.assertRaises(ValueError):
                google.send_gmail_message("person@example.com", "", "Body", user_approved=True)
        service.assert_not_called()

    def test_email_send_encodes_message_and_returns_id(self):
        execute = MagicMock(return_value={"id": "message-123"})
        send = MagicMock()
        send.execute = execute
        messages = MagicMock()
        messages.send.return_value = send
        users = MagicMock()
        users.messages.return_value = messages
        service = MagicMock()
        service.users.return_value = users
        with patch.object(google, "_google_service", return_value=service):
            result = google.send_gmail_message(
                "person@example.com", "Hello", "Body", user_approved=True
            )
        self.assertEqual(result, {"status": "sent", "message_id": "message-123"})
        raw = messages.send.call_args.kwargs["body"]["raw"]
        self.assertIn(b"subject: Hello", base64.urlsafe_b64decode(raw))

    def test_aware_calendar_times_are_normalized_to_requested_zone(self):
        parsed = google._parse_event_time("2026-12-28T04:30:00+00:00", "Asia/Colombo")
        self.assertEqual(parsed.strftime("%z"), "+0530")
        self.assertEqual(parsed.hour, 10)

    def test_disconnect_rejects_unknown_service(self):
        with self.assertRaises(ValueError):
            google.disconnect_google("drive")

    def test_calendar_creation_requires_approval_before_api_access(self):
        with patch.object(google, "_google_service") as service:
            with self.assertRaises(PermissionError):
                google.create_calendar_event("Meeting", "2026-12-28T10:00", "2026-12-28T11:00")
        service.assert_not_called()

    def test_calendar_creation_validates_time_range(self):
        with patch.object(google, "_google_service") as service:
            with self.assertRaises(ValueError):
                google.create_calendar_event(
                    "Meeting", "2026-12-28T11:00", "2026-12-28T10:00",
                    user_approved=True,
                )
        service.assert_not_called()

    def test_calendar_creation_sends_explicit_timezone(self):
        execute = MagicMock(return_value={"id": "event-1", "htmlLink": "https://calendar.google.com/event"})
        insert = MagicMock()
        insert.execute = execute
        events = MagicMock()
        events.insert.return_value = insert
        service = MagicMock()
        service.events.return_value = events
        with patch.object(google, "_google_service", return_value=service):
            result = google.create_calendar_event(
                "Meeting", "2026-12-28T10:00", "2026-12-28T11:00",
                user_approved=True,
            )
        self.assertEqual(result["event_id"], "event-1")
        body = events.insert.call_args.kwargs["body"]
        self.assertEqual(body["start"]["timeZone"], "Asia/Colombo")

    def test_gmail_list_caps_result_count(self):
        with patch.object(google, "_google_service") as service:
            with self.assertRaises(ValueError):
                google.list_gmail_messages(max_results=1000)
        service.assert_not_called()

    def test_calendar_list_rejects_reversed_window(self):
        with patch.object(google, "_google_service") as service:
            with self.assertRaises(ValueError):
                google.list_calendar_events(
                    "2026-12-29T10:00", "2026-12-28T10:00"
                )
        service.assert_not_called()


if __name__ == "__main__":
    unittest.main()
