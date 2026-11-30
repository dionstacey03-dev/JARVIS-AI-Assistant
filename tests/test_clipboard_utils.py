"""Tests for copying assistant responses to the clipboard."""
import unittest
from clipboard_utils import copy_text_to_clipboard


class FakeClipboard:
    def __init__(self):
        self.value = ""
    def clipboard_clear(self):
        self.value = ""
    def clipboard_append(self, text):
        self.value += text


class ClipboardTests(unittest.TestCase):
    def test_copies_nonempty_response(self):
        clipboard = FakeClipboard()
        self.assertTrue(copy_text_to_clipboard(clipboard, "Hello from JARVIS"))
        self.assertEqual(clipboard.value, "Hello from JARVIS")

    def test_empty_response_does_not_clear_clipboard(self):
        clipboard = FakeClipboard()
        clipboard.value = "keep"
        self.assertFalse(copy_text_to_clipboard(clipboard, ""))
        self.assertEqual(clipboard.value, "keep")


if __name__ == "__main__":
    unittest.main()
