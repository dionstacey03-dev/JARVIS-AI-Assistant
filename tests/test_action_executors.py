import threading
import unittest
from unittest.mock import patch, MagicMock
from action_executors import build_default_executors, _send_email, _analyze_screen
from orchestrator import ActionCancelled

class ActionExecutorTests(unittest.TestCase):
    def test_registry_contains_only_supported_application_executors(self):
        registry = build_default_executors()
        self.assertTrue({"send_email","create_calendar_event","send_whatsapp","analyze_screen","extract_screen_text","get_status","list_gmail_messages","list_calendar_events"}.issubset(registry))

    def test_gmail_read_executor_uses_bounded_query(self):
        event = threading.Event()
        with patch("google_integrations.list_gmail_messages", return_value=[{"subject":"Hello"}]) as read:
            result = build_default_executors()["list_gmail_messages"]({"max_results":"10"}, event)
        read.assert_called_once_with(max_results=10)
        self.assertEqual(result, [{"subject":"Hello"}])

    def test_calendar_read_executor_uses_explicit_window_and_timezone(self):
        event = threading.Event()
        args = {"time_min":"2026-12-28T00:00:00+05:30",
                "time_max":"2027-01-04T00:00:00+05:30",
                "time_zone":"Asia/Colombo"}
        with patch("google_integrations.list_calendar_events", return_value=[]) as read:
            result = build_default_executors()["list_calendar_events"](args, event)
        read.assert_called_once_with(args["time_min"], args["time_max"],
                                     time_zone="Asia/Colombo", max_results=20)
        self.assertEqual(result, [])

    def test_read_executor_checks_cancellation_before_accessing_google(self):
        event = threading.Event(); event.set()
        with patch("google_integrations.list_gmail_messages") as read:
            with self.assertRaises(ActionCancelled):
                build_default_executors()["list_gmail_messages"]({"max_results":"10"}, event)
        read.assert_not_called()

    def test_email_executor_checks_cancellation_before_sending(self):
        event = threading.Event(); event.set()
        with patch("integrations.send_gmail_message") as send:
            with self.assertRaises(ActionCancelled):
                _send_email({"to":"a@example.com","subject":"Hi","body":"Body"}, event)
        send.assert_not_called()

    def test_email_executor_uses_approved_integration_after_gate(self):
        event = threading.Event()
        with patch("integrations.send_gmail_message", return_value={"message_id":"m1"}) as send:
            result = _send_email({"to":"a@example.com","subject":"Hi","body":"Body"}, event)
        send.assert_called_once_with("a@example.com","Hi","Body",user_approved=True)
        self.assertEqual(result["message_id"],"m1")

    def test_screen_executor_forwards_one_shot_approval(self):
        event = threading.Event()
        with patch("vision.capture_and_analyze_screen", return_value="ok") as analyze:
            result = build_default_executors()["analyze_screen"](
                {"question":"Describe"}, event
            )
        analyze.assert_called_once_with("Describe",user_approved=True)
        self.assertEqual(result,"ok")

if __name__ == "__main__":
    unittest.main()
