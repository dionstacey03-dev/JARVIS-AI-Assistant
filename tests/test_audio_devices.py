"""Tests for read-only audio device inventory."""
import unittest
from audio_devices import get_audio_device_status


class FakeAudio:
    def __init__(self):
        self.devices = [
            {"name": "USB Microphone", "maxInputChannels": 1, "maxOutputChannels": 0},
            {"name": "Desktop Speakers", "maxInputChannels": 0, "maxOutputChannels": 2},
        ]
        self.closed = False
    def get_device_count(self):
        return len(self.devices)
    def get_device_info_by_index(self, index):
        return self.devices[index]
    def terminate(self):
        self.closed = True


class FakePyAudio:
    def __init__(self):
        self.instance = FakeAudio()
    def PyAudio(self):
        return self.instance


class AudioDeviceTests(unittest.TestCase):
    def test_lists_devices_and_terminates(self):
        module = FakePyAudio()
        result = get_audio_device_status(module)
        self.assertIn("USB Microphone", result)
        self.assertIn("Desktop Speakers", result)
        self.assertTrue(module.instance.closed)

    def test_no_devices_message(self):
        module = FakePyAudio()
        module.instance.devices = []
        self.assertEqual(get_audio_device_status(module), "No audio input or output devices were detected.")
        self.assertTrue(module.instance.closed)


if __name__ == "__main__":
    unittest.main()
