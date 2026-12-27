import unittest
from unittest.mock import patch
import jarvis

class ScreenCommandTests(unittest.TestCase):
    def setUp(self): jarvis._pending_google_action = None
    def tearDown(self): jarvis._pending_google_action = None

    def test_screen_analysis_requires_second_turn_confirmation(self):
        preview = jarvis.handle_google_command("analyze my screen")
        self.assertIn("Nothing has been captured", preview)
        with patch("vision.capture_and_analyze_screen", return_value="A browser window.") as analyze:
            result = jarvis.handle_google_command("confirm screen analysis")
        analyze.assert_called_once_with(
            "Describe the visible application, main content, and relevant on-screen text.",
            user_approved=True
        )
        self.assertEqual(result, "A browser window.")

    def test_screen_ocr_requires_second_turn_confirmation(self):
        preview = jarvis.handle_google_command("read my screen")
        self.assertIn("Nothing has been captured", preview)
        with patch("ocr.capture_and_ocr_screen", return_value="Detected words") as extract:
            result = jarvis.handle_google_command("confirm screen OCR")
        extract.assert_called_once_with(user_approved=True)
        self.assertEqual(result, "Detected words")

    def test_screen_approval_expires_on_unrelated_command(self):
        jarvis.handle_google_command("analyze my screen")
        self.assertIsNone(jarvis.handle_google_command("what time is it"))
        with patch("vision.capture_and_analyze_screen") as analyze:
            response = jarvis.handle_google_command("confirm screen analysis")
        analyze.assert_not_called()
        self.assertIn("no matching", response.casefold())

if __name__ == "__main__":
    unittest.main()
