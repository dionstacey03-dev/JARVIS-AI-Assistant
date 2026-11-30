"""Tests for JARVIS memory visibility and deletion safeguards."""

import unittest
from unittest.mock import patch

import jarvis


class MemoryControlTests(unittest.TestCase):
    def setUp(self):
        jarvis._pending_clear_memories = False

    def tearDown(self):
        jarvis._pending_clear_memories = False

    def test_list_memories_shows_saved_items(self):
        with patch.object(jarvis, "get_all_memories", return_value={"name": "A", "last_memory": "B"}):
            response = jarvis.handle_memory_command("show my memories")
        self.assertIn("name: A", response)
        self.assertIn("last_memory: B", response)

    def test_forget_name_calls_store_delete(self):
        with patch.object(jarvis, "forget", return_value=True) as forget:
            response = jarvis.handle_memory_command("forget my name")
        forget.assert_called_once_with("name")
        self.assertIn("forgotten", response.casefold())

    def test_clear_all_requires_explicit_confirmation(self):
        with patch.object(jarvis, "save_memory") as save:
            response = jarvis.handle_memory_command("forget all memories")
            save.assert_not_called()
            self.assertIn("nothing has been deleted", response.casefold())

            response = jarvis.handle_memory_command(jarvis.CLEAR_CONFIRMATION)
            save.assert_called_once_with({})
            self.assertIn("deleted", response.casefold())

    def test_clear_all_can_be_cancelled(self):
        with patch.object(jarvis, "save_memory") as save:
            jarvis.handle_memory_command("forget all memories")
            response = jarvis.handle_memory_command("cancel")
        save.assert_not_called()
        self.assertIn("cancelled", response.casefold())

    def test_confirmation_expires_after_another_command(self):
        with patch.object(jarvis, "save_memory") as save:
            jarvis.handle_memory_command("forget all memories")
            self.assertIsNone(jarvis.handle_memory_command("some unrelated request"))
            self.assertIsNone(jarvis.handle_memory_command(jarvis.CLEAR_CONFIRMATION))
        save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
