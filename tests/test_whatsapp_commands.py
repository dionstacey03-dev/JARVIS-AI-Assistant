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
        with patch("jarvis._execute_approved_action", return_value={"status": "sent"}) as execute:
            response = jarvis.handle_google_command("confirm send whatsapp")
        execute.assert_called_once_with("send_whatsapp", {
            "recipient": "+94771234567", "message": "Hello from JARVIS"
        })
        self.assertIn("sent", response.casefold())

    def test_whatsapp_confirmation_expires_after_other_command(self):
        jarvis.handle_google_command(
            "send whatsapp to +94771234567 message Hello from JARVIS"
        )
        self.assertIsNone(jarvis.handle_google_command("show recent conversation"))
        with patch("jarvis._execute_approved_action") as execute:
            response = jarvis.handle_google_command("confirm send whatsapp")
        execute.assert_not_called()
        self.assertIn("no matching", response.casefold())

    def test_invalid_whatsapp_number_is_rejected_with_usage(self):
        response = jarvis.handle_google_command("send whatsapp to 123 message Hello")
        self.assertIn("Use:", response)


if __name__ == "__main__":
    unittest.main()
