"""Tests for offline STT configuration and local Vosk recognition."""

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import listen


class OfflineRecognitionTests(unittest.TestCase):
    def test_google_is_default_provider(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(listen.configured_stt_provider(), "google")

    def test_vosk_provider_is_selected_explicitly(self):
        with patch.dict("os.environ", {"JARVIS_STT_PROVIDER": "vosk"}, clear=True):
            self.assertEqual(listen.configured_stt_provider(), "vosk")

    def test_invalid_provider_is_rejected(self):
        with patch.dict("os.environ", {"JARVIS_STT_PROVIDER": "automatic"}, clear=True):
            with self.assertRaisesRegex(ValueError, "JARVIS_STT_PROVIDER"):
                listen.configured_stt_provider()

    def test_missing_model_path_is_clear(self):
        audio = MagicMock()
        with patch.object(listen, "configured_vosk_model_path", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "model path is not configured"):
                listen.recognize_vosk(audio)

    def test_vosk_transcription_uses_16khz_pcm_and_final_result(self):
        audio = MagicMock()
        audio.get_raw_data.return_value = b"pcm"
        decoder = MagicMock()
        decoder.FinalResult.return_value = '{"text":"hello jarvis"}'
        vosk_module = types.SimpleNamespace(KaldiRecognizer=MagicMock(return_value=decoder))
        with tempfile.TemporaryDirectory() as model_dir, \
             patch.object(listen, "_load_vosk_model", return_value="fake-model"), \
             patch.dict(sys.modules, {"vosk": vosk_module}):
            text = listen.recognize_vosk(audio, model_path=model_dir)
        audio.get_raw_data.assert_called_once_with(convert_rate=16000, convert_width=2)
        vosk_module.KaldiRecognizer.assert_called_once_with("fake-model", 16000)
        decoder.AcceptWaveform.assert_called_once_with(b"pcm")
        self.assertEqual(text, "hello jarvis")

    def test_vosk_mode_does_not_call_google_recognition(self):
        audio = object()
        source = MagicMock()
        microphone = MagicMock()
        microphone.return_value.__enter__.return_value = source
        with patch.object(listen.sr, "Microphone", microphone), \
             patch.object(listen.recognizer, "listen", return_value=audio), \
             patch.object(listen, "configured_device_index", return_value=None), \
             patch.object(listen, "configured_stt_provider", return_value="vosk"), \
             patch.object(listen, "recognize_vosk", return_value="offline result") as offline, \
             patch.object(listen.recognizer, "recognize_google") as google:
            result = listen.listen()
        self.assertEqual(result, "offline result")
        offline.assert_called_once_with(audio)
        google.assert_not_called()

    def test_diagnostics_identify_offline_provider_and_model_state(self):
        with patch.object(listen, "list_microphones", return_value=[]), \
             patch.object(listen, "configured_device_index", return_value=None), \
             patch.object(listen, "configured_stt_provider", return_value="vosk"), \
             patch.object(listen, "configured_vosk_model_path", return_value="/not/a/model"):
            report = listen.audio_diagnostics()
        self.assertEqual(report["recognition"], "Vosk (offline/local)")
        self.assertFalse(report["vosk_model_ready"])


if __name__ == "__main__":
    unittest.main()
