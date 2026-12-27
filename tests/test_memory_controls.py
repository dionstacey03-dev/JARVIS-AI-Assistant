"""Tests for JARVIS memory visibility and deletion safeguards."""

import unittest
from unittest.mock import patch

import jarvis


class MemoryControlTests(unittest.TestCase):
    def setUp(self):
        jarvis._pending_clear_memories = False

    def tearDown(self):
        jarvis._pending_clear_memories = False

    def test_category_memory_command_records_explicit_preference(self):
        with patch.object(jarvis, "remember") as remember:
            response = jarvis.handle_memory_command("remember preference: favorite_editor = VS Code")
        remember.assert_called_once_with(
            "favorite_editor", "VS Code", category="preference", source="explicit_user"
        )
        self.assertIn("preference", response)

    def test_search_memory_command_formats_local_results(self):
        with patch.object(jarvis, "search_memories", return_value=[
            {"key": "favorite_editor", "category": "preference", "value": "VS Code"}
        ]):
            response = jarvis.handle_memory_command("search memories for editor")
        self.assertIn("favorite_editor (preference): VS Code", response)

    def test_forget_memory_command_deletes_by_key(self):
        with patch.object(jarvis, "forget", return_value=True) as forget:
            response = jarvis.handle_memory_command("forget memory favorite_editor")
        forget.assert_called_once_with("favorite_editor")
        self.assertIn("Deleted memory", response)

    def test_edit_memory_preserves_category_and_expiry(self):
        record = {
            "key": "favorite_editor", "category": "preference",
            "expires_at": "2030-01-01T00:00:00+00:00"
        }
        with patch.object(jarvis, "get_memory_records", return_value=[record]):
            with patch.object(jarvis, "remember") as remember:
                response = jarvis.handle_memory_command("edit memory favorite_editor = VS Code")
        remember.assert_called_once_with(
            "favorite_editor", "VS Code", category="preference",
            source="explicit_user", expires_at=record["expires_at"]
        )
        self.assertIn("Updated memory", response)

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
