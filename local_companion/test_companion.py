import unittest
import asyncio
import json
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

import app as companion
from fastapi import HTTPException

class CompanionSecurityTests(unittest.TestCase):
    def test_ollama_url_requires_loopback(self):
        for url in ("http://192.168.1.20:11434", "https://localhost:11434", "http://user:pass@localhost:11434"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                companion.validate_ollama_base_url(url)

    def test_ollama_url_accepts_loopback(self):
        self.assertEqual(companion.validate_ollama_base_url("http://localhost:11434"), "http://localhost:11434")

    def test_missing_token_fails_closed(self):
        with patch.object(companion, "TOKEN", ""):
            with self.assertRaises(HTTPException) as raised:
                companion.require_token(None)
            self.assertEqual(raised.exception.status_code, 503)

    def test_short_token_fails_closed(self):
        with patch.object(companion, "TOKEN", "short"):
            with self.assertRaises(HTTPException) as raised:
                companion.require_token("Bearer short")
            self.assertEqual(raised.exception.status_code, 503)

    def test_action_history_redacts_calendar_window_and_gmail_snippets(self):
        value = {
            "time_min": "2026-12-28T10:00+05:30",
            "from": "person@example.com",
            "snippet": "Private message preview",
            "max_results": 10,
        }
        redacted = companion._redact_history_value(value)
        self.assertEqual(redacted["time_min"], "[REDACTED]")
        self.assertEqual(redacted["from"], "[REDACTED]")
        self.assertEqual(redacted["snippet"], "[REDACTED]")
        self.assertEqual(redacted["max_results"], 10)

    def test_valid_token_is_accepted(self):
        secret = "x" * 48
        with patch.object(companion, "TOKEN", secret):
            companion.require_token("Bearer " + secret)

    def test_production_dashboard_origin_is_allowlisted_by_default(self):
        self.assertIn("https://jarvis-dashboard-three-xi.vercel.app", companion.DEFAULT_DASHBOARD_ORIGINS)

    def test_action_history_requires_companion_token(self):
        with patch.object(companion, "TOKEN", ""):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(companion.action_history())
        self.assertEqual(raised.exception.status_code, 503)

    def test_action_history_returns_empty_when_journal_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(companion, "ACTION_LOG_PATH", Path(folder) / "missing.sqlite3"):
                self.assertEqual(companion.read_action_history(), [])

    def test_action_history_reads_redacted_rows_from_read_only_database(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "actions.sqlite3"
            with sqlite3.connect(path) as db:
                db.execute("""CREATE TABLE action_runs (
                    action_id TEXT, attempt INTEGER, name TEXT, status TEXT,
                    arguments_json TEXT, result_json TEXT, error TEXT,
                    started_at TEXT, finished_at TEXT, PRIMARY KEY(action_id, attempt)
                )""")
                db.execute("INSERT INTO action_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                    "a1", 1, "send_email", "succeeded",
                    json.dumps({"to": "person@example.com", "body": "private message body"}),
                    json.dumps({"message_id": "secret-id"}), None,
                    "2026-12-27T10:00:00+00:00", "2026-12-27T10:00:01+00:00"
                ))
            token = "x" * 48
            with patch.object(companion, "TOKEN", token), patch.object(companion, "ACTION_LOG_PATH", path):
                response = asyncio.run(companion.action_history(limit=10, authorization="Bearer " + token))
            self.assertEqual(response["actions"][0]["name"], "send_email")
            self.assertEqual(response["actions"][0]["arguments"]["to"], "[REDACTED]")

    def test_action_history_limit_is_bounded(self):
        with self.assertRaises(HTTPException) as raised:
            companion.read_action_history(101)
        self.assertEqual(raised.exception.status_code, 422)

    def test_invalid_token_is_rejected(self):
        with patch.object(companion, "TOKEN", "x" * 48):
            with self.assertRaises(HTTPException) as raised:
                companion.require_token("Bearer " + "y" * 48)
            self.assertEqual(raised.exception.status_code, 401)

if __name__ == "__main__":
    unittest.main()
