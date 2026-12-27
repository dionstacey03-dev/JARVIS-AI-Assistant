import unittest
from unittest.mock import patch
import jarvis

class ScreenCommandTests(unittest.TestCase):
    def setUp(self): jarvis._pending_google_action = None
    def tearDown(self): jarvis._pending_google_action = None

    def test_screen_analysis_requires_second_turn_confirmation(self):
        preview = jarvis.handle_google_command("analyze my screen")
        self.assertIn("Nothing has been captured", preview)
        with patch("jarvis._execute_approved_action", return_value="A browser window.") as execute:
            result = jarvis.handle_google_command("confirm screen analysis")
        execute.assert_called_once_with("analyze_screen", {
            "question": "Describe the visible application, main content, and relevant on-screen text."
        })
        self.assertEqual(result, "A browser window.")

    def test_screen_ocr_requires_second_turn_confirmation(self):
        preview = jarvis.handle_google_command("read my screen")
        self.assertIn("Nothing has been captured", preview)
        with patch("jarvis._execute_approved_action", return_value="Detected words") as execute:
            result = jarvis.handle_google_command("confirm screen OCR")
        execute.assert_called_once_with("extract_screen_text", {})
        self.assertEqual(result, "Detected words")

    def test_screen_approval_expires_on_unrelated_command(self):
        jarvis.handle_google_command("analyze my screen")
        self.assertIsNone(jarvis.handle_google_command("what time is it"))
        with patch("jarvis._execute_approved_action") as execute:
            response = jarvis.handle_google_command("confirm screen analysis")
        execute.assert_not_called()
        self.assertIn("no matching", response.casefold())

if __name__ == "__main__":
    unittest.main()
