"""Tests for desktop/voice Google command routing and one-turn approvals."""
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import jarvis


class GoogleCommandTests(unittest.TestCase):
    def setUp(self):
        jarvis._pending_google_action = None

    def tearDown(self):
        jarvis._pending_google_action = None

    def test_send_email_requires_exact_second_turn_confirmation(self):
        preview = jarvis.handle_google_command(
            "send email to person@example.com subject Hello body Test message"
        )
        self.assertIn("Nothing has been sent", preview)
        self.assertIn("person@example.com", preview)
        with patch("jarvis._execute_approved_action", return_value={"message_id": "m-1"}) as execute:
            result = jarvis.handle_google_command("confirm send email")
        execute.assert_called_once_with("send_email", {
            "to": "person@example.com", "subject": "Hello", "body": "Test message"
        })
        self.assertIn("Email sent", result)
        self.assertIsNone(jarvis._pending_google_action)

    def test_pending_email_approval_expires_after_an_unrelated_command(self):
        jarvis.handle_google_command(
            "send email to person@example.com subject Hello body Test message"
        )
        self.assertIsNone(jarvis.handle_google_command("what time is it"))
        with patch("jarvis._execute_approved_action") as execute:
            result = jarvis.handle_google_command("confirm send email")
        execute.assert_not_called()
        self.assertIn("no matching", result.casefold())

    def test_cancel_discards_pending_email(self):
        jarvis.handle_google_command(
            "send email to person@example.com subject Hello body Test message"
        )
        self.assertIn("cancelled", jarvis.handle_google_command("cancel").casefold())
        self.assertIsNone(jarvis._pending_google_action)

    def test_calendar_event_requires_exact_second_turn_confirmation(self):
        preview = jarvis.handle_google_command(
            "create calendar event Project review start 2026-12-28T10:00 end 2026-12-28T11:00"
        )
        self.assertIn("Nothing has been created", preview)
        with patch("jarvis._execute_approved_action", return_value={"event_id": "e-1"}) as execute:
            result = jarvis.handle_google_command("confirm create calendar event")
        execute.assert_called_once_with("create_calendar_event", {
            "summary": "Project review", "start": "2026-12-28T10:00", "end": "2026-12-28T11:00"
        })
        self.assertIn("Calendar event created", result)

    def test_check_email_routes_through_read_only_action_journal(self):
        with patch("jarvis._execute_approved_action", return_value=[
            {"subject":"Project update","from":"a@example.com","snippet":"Ready"}
        ]) as execute:
            response = jarvis.handle_google_command("check email")
        execute.assert_called_once_with("list_gmail_messages", {"max_results":"10"})
        self.assertIn("Project update", response)

    def test_calendar_read_routes_through_action_journal_with_colombo_window(self):
        with patch("jarvis._execute_approved_action", return_value=[]) as execute:
            response = jarvis.handle_google_command("upcoming calendar events")
        args = execute.call_args.args[1]
        self.assertEqual(execute.call_args.args[0], "list_calendar_events")
        self.assertEqual(args["time_zone"], "Asia/Colombo")
        start = datetime.fromisoformat(args["time_min"])
        end = datetime.fromisoformat(args["time_max"])
        self.assertEqual(end - start, timedelta(days=7))
        self.assertIsNotNone(start.tzinfo)
        self.assertIn("No upcoming calendar events", response)

    def test_verify_integrations_runs_read_only_live_checks(self):
        with patch("integrations.verify_external_integrations", return_value={
            "gmail":"authenticated", "calendar":"authenticated",
            "whatsapp":"authenticated"
        }) as verify:
            response = jarvis.handle_google_command("verify integrations")
        verify.assert_called_once_with()
        self.assertIn("Gmail: authenticated", response)
        self.assertIn("WhatsApp: authenticated", response)

    def test_connect_gmail_starts_local_consent_flow(self):
        with patch("google_integrations.connect_google", return_value="Gmail connected") as connect:
            self.assertEqual(jarvis.handle_google_command("connect gmail"), "Gmail connected")
        connect.assert_called_once_with("gmail")

    def test_email_command_with_missing_fields_shows_usage(self):
        self.assertIn("Use:", jarvis.handle_google_command("send email to someone"))


if __name__ == "__main__":
    unittest.main()
