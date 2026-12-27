import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
import screen
import vision
import ocr

class ScreenPermissionTests(unittest.TestCase):
    def test_capture_requires_explicit_approval(self):
        with patch.object(screen.ImageGrab, "grab") as grab:
            with self.assertRaises(PermissionError): screen.capture_screen()
        grab.assert_not_called()

    def test_capture_uses_temp_file_and_can_be_deleted(self):
        fake_image = MagicMock()
        fake_image.save.side_effect = lambda path: Path(path).write_bytes(b"png")
        with patch.object(screen.ImageGrab, "grab", return_value=fake_image):
            path = Path(screen.capture_screen(user_approved=True))
        self.assertTrue(path.exists())
        self.assertTrue(path.name.startswith("jarvis-screen-"))
        self.assertTrue(screen.delete_capture(path))
        self.assertFalse(path.exists())

    def test_delete_capture_refuses_arbitrary_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "important.txt"
            path.write_text("keep", encoding="utf-8")
            self.assertFalse(screen.delete_capture(path))
            self.assertTrue(path.exists())

    def test_image_analysis_requires_approval_before_processing(self):
        with patch.object(vision, "_ollama_chat") as chat:
            with self.assertRaises(PermissionError):
                vision.analyze_image("missing.png", "Describe")
        chat.assert_not_called()

    def test_remote_ollama_endpoint_is_rejected(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as image_file:
            image_file.write(b"png"); image_file.flush()
            with patch.dict(os.environ, {"OLLAMA_HOST":"https://remote.example.com"}):
                with patch.object(vision, "_ollama_chat") as chat:
                    with self.assertRaises(PermissionError):
                        vision.analyze_image(image_file.name, "Describe", user_approved=True)
        chat.assert_not_called()

    def test_local_ollama_analysis_uses_approved_image(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as image_file:
            image_file.write(b"png"); image_file.flush()
            with patch.dict(os.environ, {"OLLAMA_HOST":"http://127.0.0.1:11434"}):
                with patch.object(vision, "_ollama_chat", return_value={"message":{"content":"A desktop."}}) as chat:
                    result = vision.analyze_image(image_file.name, "Describe", user_approved=True)
        self.assertEqual(result, "A desktop.")
        chat.assert_called_once()

    def test_screen_analysis_always_deletes_temporary_capture(self):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as image_file:
            image_file.write(b"png"); path = image_file.name
        try:
            with patch.object(vision, "capture_screen", return_value=path):
                with patch.object(vision, "analyze_image", side_effect=RuntimeError("failed")):
                    with patch.object(vision, "delete_capture") as delete:
                        with self.assertRaises(RuntimeError):
                            vision.capture_and_analyze_screen("Describe", user_approved=True)
            delete.assert_called_once_with(path)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_ocr_requires_approval(self):
        with self.assertRaises(PermissionError): ocr.extract_text("missing.png")

    def test_capture_and_ocr_deletes_capture_after_success(self):
        with patch.object(ocr, "capture_screen", return_value="/tmp/jarvis-screen-test.png"):
            with patch.object(ocr, "extract_text", return_value="Detected text"):
                with patch.object(ocr, "delete_capture") as delete:
                    result = ocr.capture_and_ocr_screen(user_approved=True)
        self.assertEqual(result, "Detected text")
        delete.assert_called_once_with("/tmp/jarvis-screen-test.png")

if __name__ == "__main__":
    unittest.main()
