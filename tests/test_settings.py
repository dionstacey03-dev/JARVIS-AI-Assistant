"""Tests for persistent local JARVIS preferences."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.settings_file = Path(self.temp_dir.name) / "settings.json"
        self.patch = patch.object(settings, "SETTINGS_FILE", self.settings_file)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp_dir.cleanup()

    def test_default_is_returned_for_missing_setting(self):
        self.assertTrue(settings.get_setting("voice_responses", True))

    def test_setting_persists_and_preserves_other_values(self):
        settings.set_setting("voice_responses", False)
        settings.set_setting("theme", "dark")
        self.assertFalse(settings.get_setting("voice_responses", True))
        self.assertEqual(settings.get_setting("theme"), "dark")

    def test_invalid_json_recovers_with_default(self):
        self.settings_file.parent.mkdir(parents=True, exist_ok=True)
        self.settings_file.write_text("{broken", encoding="utf-8")
        self.assertTrue(settings.get_setting("voice_responses", True))

    def test_empty_key_is_rejected(self):
        with self.assertRaises(ValueError):
            settings.set_setting(" ", True)


if __name__ == "__main__":
    unittest.main()
