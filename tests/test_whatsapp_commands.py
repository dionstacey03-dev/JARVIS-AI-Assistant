"""Tests for approval-gated WhatsApp desktop commands."""
import unittest
from unittest.mock import patch

import jarvis


class WhatsAppCommandTests(unittest.TestCase):
    def setUp(self):
        jarvis._pending_google_action = None

    def tearDown(self):
        jarvis._pending_google_action = None

    def test_whatsapp_send_requires_exact_confirmation(self):
        preview = jarvis.handle_google_command(
            "send whatsapp to +94771234567 message Hello from JARVIS"
        )
        self.assertIn("Nothing has been sent", preview)
        self.assertIn("+94771234567", preview)
        with patch("integrations.send_whatsapp_message", return_value={"status": "sent"}) as send:
            response = jarvis.handle_google_command("confirm send whatsapp")
        send.assert_called_once_with(
            "+94771234567", "Hello from JARVIS", user_approved=True
        )
        self.assertIn("sent", response.casefold())

    def test_whatsapp_confirmation_expires_after_other_command(self):
        jarvis.handle_google_command(
            "send whatsapp to +94771234567 message Hello from JARVIS"
        )
        self.assertIsNone(jarvis.handle_google_command("show recent conversation"))
        with patch("integrations.send_whatsapp_message") as send:
            response = jarvis.handle_google_command("confirm send whatsapp")
        send.assert_not_called()
        self.assertIn("no matching", response.casefold())

    def test_invalid_whatsapp_number_is_rejected_with_usage(self):
        response = jarvis.handle_google_command("send whatsapp to 123 message Hello")
        self.assertIn("Use:", response)


if __name__ == "__main__":
    unittest.main()
