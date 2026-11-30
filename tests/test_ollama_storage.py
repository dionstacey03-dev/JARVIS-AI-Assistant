"""Tests for local Ollama model storage report."""
import json
import unittest
from io import BytesIO
from unittest.mock import patch
from ollama_storage import get_ollama_model_storage, _format_bytes


class OllamaStorageTests(unittest.TestCase):
    def test_formats_size_units(self):
        self.assertEqual(_format_bytes(0), "0 B")
        self.assertEqual(_format_bytes(1024), "1.0 KB")
        self.assertEqual(_format_bytes(1024 ** 3), "1.0 GB")

    def test_reports_sorted_models_and_total(self):
        payload = {"models": [{"name": "tiny", "size": 1024}, {"name": "large", "size": 1024 ** 3}]}
        response = BytesIO(json.dumps(payload).encode())
        with patch("ollama_storage.urllib.request.urlopen", return_value=response):
            result = get_ollama_model_storage()
        self.assertIn("approximately 1.0 GB", result)
        self.assertLess(result.index("large"), result.index("tiny"))
        self.assertIn("read-only report", result)

    def test_handles_service_unavailable(self):
        with patch("ollama_storage.urllib.request.urlopen", side_effect=OSError("offline")):
            self.assertIn("could not read local Ollama", get_ollama_model_storage())


if __name__ == "__main__":
    unittest.main()
