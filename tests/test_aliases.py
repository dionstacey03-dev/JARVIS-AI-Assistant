"""Tests for persisted command aliases."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import aliases


class AliasTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "command_aliases.json"
        self.path.write_text("{}", encoding="utf-8")
        self.path_patch = patch.object(aliases, "ALIASES_PATH", self.path)
        self.path_patch.start()

    def tearDown(self):
        self.path_patch.stop()
        self.temp_dir.cleanup()

    def test_create_normalizes_and_resolves_alias(self):
        ok, message = aliases.create_alias("  Coding   Time ", " WHAT TIME IS IT ")
        self.assertTrue(ok)
        self.assertIn("coding time", message)
        self.assertEqual(aliases.resolve_alias("CODING time"), "what time is it")

    def test_remove_alias(self):
        aliases.create_alias("clock", "time")
        self.assertTrue(aliases.remove_alias("clock"))
        self.assertIsNone(aliases.resolve_alias("clock"))

    def test_rejects_arbitrary_shell_target(self):
        ok, message = aliases.create_alias("bad command", "open powershell")
        self.assertFalse(ok)
        self.assertIn("not an allowed", message)
        self.assertEqual(aliases.load_aliases(), {})

    def test_rejects_invalid_alias_characters(self):
        ok, _ = aliases.create_alias("../unsafe", "time")
        self.assertFalse(ok)

    def test_corrupt_file_falls_back_to_empty(self):
        self.path.write_text("{broken", encoding="utf-8")
        self.assertEqual(aliases.load_aliases(), {})

    def test_saved_data_is_json_and_persisted(self):
        aliases.create_alias("my clock", "time")
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")),
                         {"my clock": "time"})


if __name__ == "__main__":
    unittest.main()
