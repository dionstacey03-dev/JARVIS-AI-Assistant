"""Tests for JARVIS V2 local history, approval gates and integration safety."""
import os
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import conversation
import integrations
import orchestrator
import system_monitor

class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original = conversation.HISTORY_FILE
        conversation.HISTORY_FILE = Path(self.temp.name) / "history.json"

    def tearDown(self):
        conversation.HISTORY_FILE = self.original
        self.temp.cleanup()

    def test_history_round_trip(self):
        conversation.add_turn("user", "hello")
        conversation.add_turn("assistant", "hi")
        self.assertEqual([x["role"] for x in conversation.load_history()], ["user", "assistant"])

    def test_invalid_role_rejected(self):
        with self.assertRaises(ValueError):
            conversation.add_turn("system", "unsafe")

    def test_export_history_writes_json_snapshot_without_clearing(self):
        conversation.add_turn("user", "private question")
        conversation.add_turn("assistant", "private answer")
        export_dir = Path(self.temp.name) / "exports"
        with patch.object(conversation, "EXPORT_DIR", export_dir):
            exported = conversation.export_history()
        self.assertTrue(exported.exists())
        self.assertEqual(json.loads(exported.read_text(encoding="utf-8")), conversation.load_history())
        self.assertEqual(len(conversation.load_history()), 2)

    def test_clear_history(self):
        conversation.add_turn("user", "hello")
        conversation.clear_history()
        self.assertEqual(conversation.load_history(), [])

class ApprovalTests(unittest.TestCase):
    def test_sensitive_action_requires_approval(self):
        self.assertFalse(orchestrator.authorize("send_email"))
        self.assertTrue(orchestrator.authorize("send_email", user_approved=True))

    def test_unknown_action_rejected(self):
        with self.assertRaises(ValueError):
            orchestrator.plan_action("run_arbitrary_shell")

    def test_whatsapp_requires_approval_before_credentials(self):
        with self.assertRaises(PermissionError):
            integrations.send_whatsapp_message("+10000000000", "hello")

    def test_whatsapp_requires_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                integrations.send_whatsapp_message("+10000000000", "hello", user_approved=True)

class WhatsAppPayloadTests(unittest.TestCase):
    def test_whatsapp_number_is_normalized_before_send(self):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.read.return_value = b'{"messages":[{"id":"wamid.1"}]}'
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        with patch.dict(os.environ, {
            "WHATSAPP_ACCESS_TOKEN": "test-token",
            "WHATSAPP_PHONE_NUMBER_ID": "123456789",
        }, clear=True):
            with patch("urllib.request.urlopen", return_value=response) as urlopen:
                result = integrations.send_whatsapp_message(
                    "+94 77 123 4567", "Hello", user_approved=True
                )
        self.assertEqual(result["status"], "sent")
        payload = json.loads(urlopen.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(payload["to"], "94771234567")

    def test_whatsapp_rejects_non_numeric_phone_input(self):
        with patch.dict(os.environ, {
            "WHATSAPP_ACCESS_TOKEN": "test-token",
            "WHATSAPP_PHONE_NUMBER_ID": "123456789",
        }, clear=True):
            with self.assertRaises(ValueError):
                integrations.send_whatsapp_message("abc94771234567", "Hello", user_approved=True)

    def test_whatsapp_rejects_invalid_phone_number(self):
        with patch.dict(os.environ, {
            "WHATSAPP_ACCESS_TOKEN": "test-token",
            "WHATSAPP_PHONE_NUMBER_ID": "123456789",
        }, clear=True):
            with self.assertRaises(ValueError):
                integrations.send_whatsapp_message("123", "Hello", user_approved=True)


class GoogleIntegrationStatusTests(unittest.TestCase):
    def test_google_status_uses_saved_authorization_state(self):
        with patch.object(integrations, "google_integration_status", return_value={
            "gmail": "authorization saved", "calendar": "not connected"
        }):
            status = integrations.integration_status()
        self.assertEqual(status["gmail"], "authorization saved")
        self.assertEqual(status["calendar"], "not connected")


class MonitoringTests(unittest.TestCase):
    def test_snapshot_has_core_metrics(self):
        snapshot = system_monitor.get_system_snapshot()
        self.assertIn("cpu_percent", snapshot)
        self.assertIn("memory_percent", snapshot)

if __name__ == "__main__":
    unittest.main()
