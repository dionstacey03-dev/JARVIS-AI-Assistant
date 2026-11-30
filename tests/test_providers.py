"""Unit tests for JARVIS AI provider routing."""
from __future__ import annotations

import json
import os
import unittest
from unittest.mock import MagicMock, patch

from providers import AIProviderRouter, ProviderError, _cloud_endpoint, _cloud_chat


class ProviderTests(unittest.TestCase):
    def test_cloud_endpoint_defaults_to_openai_v1(self):
        with patch.dict(os.environ, {"OPENAI_BASE_URL": "https://api.openai.com/v1"}):
            self.assertEqual(
                _cloud_endpoint(),
                "https://api.openai.com/v1/chat/completions",
            )

    def test_rejects_non_loopback_http_endpoint(self):
        with patch.dict(os.environ, {"OPENAI_BASE_URL": "http://example.com/v1"}):
            with self.assertRaises(ProviderError):
                _cloud_endpoint()

    def test_local_mode_uses_ollama(self):
        with patch("providers._ollama_chat", return_value="local answer") as local:
            self.assertEqual(AIProviderRouter("local").chat([]), "local answer")
            local.assert_called_once_with([])

    def test_auto_mode_falls_back_to_local_after_cloud_failure(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
            with patch("providers._cloud_chat", side_effect=ProviderError("cloud down")):
                with patch("providers._ollama_chat", return_value="fallback answer") as local:
                    self.assertEqual(AIProviderRouter("auto").chat([]), "fallback answer")
                    local.assert_called_once_with([])

    def test_cloud_mode_requires_api_key(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            with self.assertRaises(ProviderError):
                AIProviderRouter("cloud").chat([])

    def test_cloud_response_is_parsed(self):
        body = json.dumps({"choices": [{"message": {"content": "  hello  "}}]}).encode()
        response = MagicMock()
        response.read.return_value = body
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}):
            with patch("urllib.request.urlopen", return_value=response):
                self.assertEqual(_cloud_chat([{"role": "user", "content": "hi"}]), "hello")


if __name__ == "__main__":
    unittest.main()
