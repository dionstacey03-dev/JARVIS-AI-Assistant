"""Tests for SQLite memory migration, metadata, search, and backups."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import memory


class SQLiteMemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.legacy_file = self.root / "memory.json"
        self.patch_file = patch.object(memory, "MEMORY_FILE", self.legacy_file)
        self.patch_file.start()

    def tearDown(self):
        self.patch_file.stop()
        self.temp_dir.cleanup()

    def test_remember_persists_structured_category_and_provenance(self):
        memory.remember("preferred_language", "Python", category="preference", source="explicit_user")
        record = memory.get_memory_records("preference")[0]
        self.assertEqual(record["value"], "Python")
        self.assertEqual(record["source"], "explicit_user")
        self.assertTrue(record["created_at"])
        self.assertEqual(memory.recall("preferred_language"), "Python")

    def test_legacy_json_is_imported_once_without_losing_values(self):
        self.legacy_file.write_text(json.dumps({"name": "Test User", "score": 7}), encoding="utf-8")
        self.assertEqual(memory.load_memory(), {"name": "Test User", "score": 7})
        self.legacy_file.write_text(json.dumps({"name": "Changed"}), encoding="utf-8")
        self.assertEqual(memory.recall("name"), "Test User")

    def test_search_ranks_multiword_matches_across_underscored_keys(self):
        memory.remember("favorite_editor", "Visual Studio Code", category="preference")
        results = memory.search_memories("favorite editor visual studio")
        self.assertEqual(results[0]["key"], "favorite_editor")

    def test_search_finds_keys_and_values_case_insensitively(self):
        memory.remember("favorite_editor", "Visual Studio Code", category="preference")
        self.assertEqual(memory.search_memories("visual studio")[0]["key"], "favorite_editor")
        self.assertEqual(memory.search_memories("FAVORITE")[0]["value"], "Visual Studio Code")
        self.assertEqual(memory.search_memories("  "), [])

    def test_versioned_export_can_be_imported(self):
        memory.remember("project", "JARVIS", category="task", source="user_request")
        backup = memory.export_memory(self.root / "exports" / "memory.json")
        memory.save_memory({})
        self.assertEqual(memory.import_memory(backup), 1)
        record = memory.get_memory_records("task")[0]
        self.assertEqual((record["key"], record["value"], record["source"]),
                         ("project", "JARVIS", "user_request"))

    def test_legacy_json_import_remains_supported(self):
        legacy = self.root / "legacy-export.json"
        legacy.write_text(json.dumps({"name": "Ada"}), encoding="utf-8")
        self.assertEqual(memory.import_memory(legacy), 1)
        self.assertEqual(memory.recall("name"), "Ada")

    def test_invalid_category_and_empty_key_are_rejected(self):
        with self.assertRaises(ValueError):
            memory.remember("x", 1, category="unknown")
        with self.assertRaises(ValueError):
            memory.remember("  ", 1)

    def test_schema_v1_database_migrates_expiry_column(self):
        import sqlite3
        connection = sqlite3.connect(self.root / "memory.sqlite3")
        connection.executescript("""
            CREATE TABLE memory_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT INTO memory_metadata VALUES ('schema_version', '1');
            INSERT INTO memory_metadata VALUES ('legacy_json_imported', '1');
            CREATE TABLE memories (
                key TEXT PRIMARY KEY, value_json TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general', source TEXT NOT NULL DEFAULT 'explicit',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
        """)
        connection.commit()
        connection.close()
        memory.remember("after_migration", "works")
        record = memory.get_memory_records()[0]
        self.assertIn("expires_at", record)

    def test_expired_memory_is_removed_on_read(self):
        memory.remember("temporary", "short lived", expires_at="2000-01-01T00:00:00+00:00")
        self.assertIsNone(memory.recall("temporary"))

    def test_expiry_configuration_is_validated(self):
        with self.assertRaises(ValueError):
            memory.remember("bad_ttl", "value", expires_in_days=0)
        with self.assertRaises(ValueError):
            memory.remember("bad_date", "value", expires_at="not-a-date")

    def test_delete_reports_existence_and_save_memory_replaces_store(self):
        memory.remember("a", 1)
        memory.remember("b", 2)
        self.assertTrue(memory.forget("a"))
        self.assertFalse(memory.forget("a"))
        memory.save_memory({"only": "this"})
        self.assertEqual(memory.load_memory(), {"only": "this"})


if __name__ == "__main__":
    unittest.main()
