"""Tests for voice reliability helpers; no real microphone or speakers required."""

import threading
import unittest
from unittest.mock import MagicMock, patch

import listen
from voice import SpeechQueue


class ListenConfigurationTests(unittest.TestCase):
    def test_device_index_is_optional(self):
        with patch.dict("os.environ", {"JARVIS_MIC_DEVICE_INDEX": ""}, clear=False):
            self.assertIsNone(listen.configured_device_index())

    def test_device_index_parses_integer(self):
        with patch.dict("os.environ", {"JARVIS_MIC_DEVICE_INDEX": "2"}, clear=False):
            self.assertEqual(listen.configured_device_index(), 2)

    def test_invalid_device_index_is_explained(self):
        with patch.dict("os.environ", {"JARVIS_MIC_DEVICE_INDEX": "default"}, clear=False):
            with self.assertRaisesRegex(ValueError, "whole number"):
                listen.configured_device_index()

    def test_negative_device_index_is_rejected(self):
        with patch.dict("os.environ", {"JARVIS_MIC_DEVICE_INDEX": "-1"}, clear=False):
            with self.assertRaisesRegex(ValueError, "zero or greater"):
                listen.configured_device_index()

    def test_diagnostics_report_devices_and_selected_microphone(self):
        with patch.object(listen, "list_microphones", return_value=["Built-in mic", "USB mic"]), \
             patch.object(listen, "configured_device_index", return_value=1):
            report = listen.audio_diagnostics()
        self.assertEqual(report["microphones"], ["Built-in mic", "USB mic"])
        self.assertEqual(report["selected_index"], 1)
        self.assertEqual(report["selected_name"], "USB mic")

    def test_cancelled_listen_does_not_open_microphone(self):
        cancel = threading.Event()
        cancel.set()
        with patch.object(listen.sr, "Microphone") as microphone:
            with self.assertRaises(listen.AudioCancelledError):
                listen.listen(cancel_event=cancel)
        microphone.assert_not_called()

    def test_listen_uses_selected_device_and_time_bounds(self):
        audio = object()
        source = MagicMock()
        microphone = MagicMock()
        microphone.return_value.__enter__.return_value = source
        with patch.object(listen.sr, "Microphone", microphone), \
             patch.object(listen, "configured_device_index", return_value=3), \
             patch.object(listen.recognizer, "listen", return_value=audio) as capture, \
             patch.object(listen.recognizer, "recognize_google", return_value="Hello JARVIS"):
            result = listen.listen(timeout=4, phrase_time_limit=6)
        microphone.assert_called_once_with(device_index=3)
        capture.assert_called_once_with(source, timeout=4, phrase_time_limit=6)
        self.assertEqual(result, "hello jarvis")


class SpeechQueueTests(unittest.TestCase):
    def test_queue_serializes_phrases_in_order(self):
        spoken = []
        completed = threading.Event()

        def fake_speak(text):
            spoken.append(text)
            if len(spoken) == 2:
                completed.set()

        speech = SpeechQueue(fake_speak)
        self.assertTrue(speech.enqueue("First"))
        self.assertTrue(speech.enqueue("Second"))
        self.assertTrue(completed.wait(2))
        speech.shutdown(wait=True)
        self.assertEqual(spoken, ["First", "Second"])

    def test_queue_survives_synthesis_error(self):
        spoken = []

        def fake_speak(text):
            if text == "bad":
                raise RuntimeError("simulated TTS error")
            spoken.append(text)

        speech = SpeechQueue(fake_speak)
        speech.enqueue("bad")
        speech.enqueue("good")
        speech._items.join()
        speech.shutdown(wait=True)
        self.assertEqual(spoken, ["good"])

    def test_queue_rejects_text_after_shutdown(self):
        speech = SpeechQueue(lambda text: None)
        speech.shutdown(wait=True)
        self.assertFalse(speech.enqueue("too late"))


if __name__ == "__main__":
    unittest.main()
