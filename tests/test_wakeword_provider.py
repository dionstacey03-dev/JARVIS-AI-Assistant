"""Ensure the selected STT provider is used for wake-word recognition."""
import unittest
from unittest.mock import patch

import wakeword

class WakewordProviderTests(unittest.TestCase):
    def test_vosk_mode_uses_local_recognizer_only(self):
        audio = object()
        with patch.object(wakeword, "configured_stt_provider", return_value="vosk"), \
             patch.object(wakeword, "recognize_vosk", return_value="hey jarvis") as local, \
             patch.object(wakeword.recognizer, "recognize_google") as online:
            self.assertEqual(wakeword.recognize_audio(audio), "hey jarvis")
            local.assert_called_once_with(audio)
            online.assert_not_called()

    def test_google_mode_uses_google_recognizer(self):
        audio = object()
        with patch.object(wakeword, "configured_stt_provider", return_value="google"), \
             patch.object(wakeword.recognizer, "recognize_google", return_value="okay jarvis") as online, \
             patch.object(wakeword, "recognize_vosk") as local:
            self.assertEqual(wakeword.recognize_audio(audio), "okay jarvis")
            online.assert_called_once_with(audio)
            local.assert_not_called()


if __name__ == "__main__":
    unittest.main()
