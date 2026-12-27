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

    def test_import_is_atomic_when_any_record_is_invalid(self):
        memory.remember("keep", "original")
        backup = self.root / "invalid-record.json"
        backup.write_text(json.dumps({
            "schema_version": memory.SCHEMA_VERSION,
            "memories": [
                {"key": "new", "value": "valid", "category": "fact", "source": "backup"},
                {"key": "", "value": "invalid", "category": "fact", "source": "backup"}
            ]
        }), encoding="utf-8")
        with self.assertRaises(ValueError):
            memory.import_memory(backup)
        self.assertEqual(memory.recall("keep"), "original")
        self.assertIsNone(memory.recall("new"))

    def test_import_rejects_future_schema_versions(self):
        backup = self.root / "future.json"
        backup.write_text(json.dumps({"schema_version": memory.SCHEMA_VERSION + 1, "memories": []}), encoding="utf-8")
        with self.assertRaises(ValueError):
            memory.import_memory(backup)

    def test_import_rejects_duplicate_keys(self):
        backup = self.root / "duplicates.json"
        backup.write_text(json.dumps({"schema_version": memory.SCHEMA_VERSION, "memories": [
            {"key": "same", "value": 1}, {"key": "same", "value": 2}
        ]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            memory.import_memory(backup)
        self.assertIsNone(memory.recall("same"))

    def test_import_preserves_existing_keys_unless_overwrite_requested(self):
        memory.remember("name", "Original", category="fact")
        backup = self.root / "overwrite.json"
        backup.write_text(json.dumps({"schema_version": memory.SCHEMA_VERSION, "memories": [
            {"key": "name", "value": "Backup", "category": "preference", "source": "backup"}
        ]}), encoding="utf-8")
        self.assertEqual(memory.import_memory(backup), 0)
        self.assertEqual(memory.recall("name"), "Original")
        self.assertEqual(memory.import_memory(backup, overwrite=True), 1)
        record = memory.get_memory_records()[0]
        self.assertEqual((record["value"], record["category"]), ("Backup", "preference"))

    def test_invalid_json_does_not_modify_store(self):
        memory.remember("keep", "value")
        backup = self.root / "broken.json"
        backup.write_text("{broken", encoding="utf-8")
        with self.assertRaises(ValueError):
            memory.import_memory(backup)
        self.assertEqual(memory.recall("keep"), "value")

    def test_export_writes_complete_versioned_backup(self):
        memory.remember("key", "value")
        backup = memory.export_memory(self.root / "nested" / "backup.json")
        payload = json.loads(backup.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema_version"], memory.SCHEMA_VERSION)
        self.assertEqual(payload["memories"][0]["key"], "key")
        self.assertEqual(list(backup.parent.glob("*.tmp")), [])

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
