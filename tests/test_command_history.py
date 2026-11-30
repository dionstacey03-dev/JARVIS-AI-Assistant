"""Tests for in-session command history."""
import unittest
from command_history import CommandHistory


class CommandHistoryTests(unittest.TestCase):
    def test_recall_previous_and_next(self):
        history = CommandHistory()
        history.record("first")
        history.record("second")
        self.assertEqual(history.previous(), "second")
        self.assertEqual(history.previous(), "first")
        self.assertEqual(history.next(), "second")
        self.assertEqual(history.next(), "")

    def test_restores_unsent_draft(self):
        history = CommandHistory()
        history.record("saved command")
        self.assertEqual(history.previous("unfinished draft"), "saved command")
        self.assertEqual(history.next(), "unfinished draft")

    def test_ignores_blank_and_consecutive_duplicates(self):
        history = CommandHistory()
        history.record(" ")
        history.record("same")
        history.record("same")
        self.assertEqual(history.entries, ["same"])

    def test_history_is_bounded(self):
        history = CommandHistory(limit=2)
        history.record("one")
        history.record("two")
        history.record("three")
        self.assertEqual(history.entries, ["two", "three"])

    def test_invalid_limit_rejected(self):
        with self.assertRaises(ValueError):
            CommandHistory(limit=0)


if __name__ == "__main__":
    unittest.main()
