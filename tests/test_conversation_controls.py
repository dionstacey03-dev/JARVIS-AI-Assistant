"""Tests for local conversation history controls."""

import unittest
from unittest.mock import patch

import jarvis


class ConversationControlTests(unittest.TestCase):
    def setUp(self):
        jarvis._pending_clear_history = False

    def tearDown(self):
        jarvis._pending_clear_history = False

    def test_show_recent_conversation_limits_to_last_ten_turns(self):
        history = [{"role": "user", "content": f"turn {i}"} for i in range(12)]
        with patch.object(jarvis, "load_history", return_value=history):
            response = jarvis.handle_conversation_command("show recent conversation")
        self.assertIn("turn 2", response)
        self.assertIn("turn 11", response)
        self.assertIn("Recent local conversation history:\n", response)\n        self.assertIn("User: turn 2\nUser: turn 3", response)\n        self.assertNotIn("turn 1\n", response)

    def test_clear_history_requires_confirmation(self):
        with patch.object(jarvis, "clear_history") as clear:
            response = jarvis.handle_conversation_command("clear conversation history")
            clear.assert_not_called()
            self.assertIn("nothing has been deleted", response.casefold())
            self.assertIn("saved memories will remain", response.casefold())

            response = jarvis.handle_conversation_command(jarvis.CLEAR_HISTORY_CONFIRMATION)
            clear.assert_called_once_with()
            self.assertIn("cleared", response.casefold())

    def test_clear_history_can_be_cancelled(self):
        with patch.object(jarvis, "clear_history") as clear:
            jarvis.handle_conversation_command("clear conversation history")
            response = jarvis.handle_conversation_command("cancel")
        clear.assert_not_called()
        self.assertIn("cancelled", response.casefold())

    def test_confirmation_expires_after_another_request(self):
        with patch.object(jarvis, "clear_history") as clear:
            jarvis.handle_conversation_command("clear conversation history")
            self.assertIsNone(jarvis.handle_conversation_command("open calculator"))
            self.assertIsNone(
                jarvis.handle_conversation_command(jarvis.CLEAR_HISTORY_CONFIRMATION)
            )
        clear.assert_not_called()


if __name__ == "__main__":
    unittest.main()
