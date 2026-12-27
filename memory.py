"""SQLite-backed, local-only structured memory store for JARVIS.

The legacy JSON object is imported once on first access. The public helpers
retain the original key/value API so existing desktop commands stay compatible.
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MEMORY_FILE = Path(__file__).parent / "data" / "memory.json"
SCHEMA_VERSION = 2
CATEGORIES = {"fact", "preference", "task", "conversation_summary", "general"}


def _database_path() -> Path:
    """Keep the database beside the legacy JSON file (also aids test isolation)."""
    return MEMORY_FILE.with_suffix(".sqlite3")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 10000")
    _ensure_schema(connection)
    return connection


@contextmanager
def _database():
    """Yield a transaction-scoped connection and always close it."""
    connection = _connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS memory_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memories (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'general',
            source TEXT NOT NULL DEFAULT 'explicit',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            expires_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_memories_category ON memories(category);
        CREATE INDEX IF NOT EXISTS idx_memories_updated ON memories(updated_at);
        """
    )
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(memories)")}
    if "expires_at" not in columns:
        connection.execute("ALTER TABLE memories ADD COLUMN expires_at TEXT")

    row = connection.execute(
        "SELECT value FROM memory_metadata WHERE key = 'schema_version'"
    ).fetchone()
    if row is None:
        connection.execute(
            "INSERT INTO memory_metadata(key, value) VALUES('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )
    elif int(row["value"]) > SCHEMA_VERSION:
        raise RuntimeError("JARVIS memory database was created by a newer version.")
    elif int(row["value"]) < SCHEMA_VERSION:
        connection.execute(
            "UPDATE memory_metadata SET value = ? WHERE key = 'schema_version'",
            (str(SCHEMA_VERSION),),
        )

    migrated = connection.execute(
        "SELECT value FROM memory_metadata WHERE key = 'legacy_json_imported'"
    ).fetchone()
    if migrated is None:
        existing = connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        if not existing:
            try:
                legacy = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                legacy = {}
            if isinstance(legacy, dict):
                timestamp = _now()
                for key, value in legacy.items():
                    if isinstance(key, str) and key.strip():
                        connection.execute(
                            """INSERT OR IGNORE INTO memories
                               (key, value_json, category, source, created_at, updated_at)
                               VALUES (?, ?, 'general', 'legacy_json', ?, ?)""",
                            (key, json.dumps(value, ensure_ascii=False), timestamp, timestamp),
                        )
        connection.execute(
            "INSERT INTO memory_metadata(key, value) VALUES('legacy_json_imported', '1')"
        )
    connection.commit()


def _purge_expired(connection: sqlite3.Connection, now: str | None = None) -> int:
    cutoff = now or _now()
    cursor = connection.execute(
        "DELETE FROM memories WHERE expires_at IS NOT NULL AND expires_at <= ?",
        (cutoff,),
    )
    return cursor.rowcount


def purge_expired_memories(now: str | None = None) -> int:
    """Remove memories whose explicitly configured expiry has passed."""
    with _database() as connection:
        return _purge_expired(connection, now)


def load_memory() -> dict[str, Any]:
    """Return the backwards-compatible key/value view of all saved memories."""
    with _database() as connection:
        _purge_expired(connection)
        rows = connection.execute("SELECT key, value_json FROM memories ORDER BY key").fetchall()
        return {row["key"]: json.loads(row["value_json"]) for row in rows}


def save_memory(memory: dict[str, Any]) -> None:
    """Replace the entire memory store (used by explicit confirmed deletion)."""
    if not isinstance(memory, dict):
        raise TypeError("memory must be a dictionary")
    timestamp = _now()
    with _database() as connection:
        connection.execute("DELETE FROM memories")
        for key, value in memory.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("Memory key cannot be empty")
            connection.execute(
                """INSERT INTO memories
                   (key, value_json, category, source, created_at, updated_at)
                   VALUES (?, ?, 'general', 'explicit', ?, ?)""",
                (key, json.dumps(value, ensure_ascii=False), timestamp, timestamp),
            )


def remember(
    key: str, value: Any, category: str = "fact", source: str = "explicit",
    *, expires_in_days: int | float | None = None, expires_at: str | None = None,
) -> None:
    """Create or update a memory with category, provenance, and optional expiry."""
    if not isinstance(key, str) or not key.strip():
        raise ValueError("Memory key cannot be empty")
    if category not in CATEGORIES:
        raise ValueError(f"category must be one of: {', '.join(sorted(CATEGORIES))}")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Memory source cannot be empty")
    if expires_in_days is not None and expires_at is not None:
        raise ValueError("Choose expires_in_days or expires_at, not both")
    if expires_in_days is not None:
        if isinstance(expires_in_days, bool) or not isinstance(expires_in_days, (int, float)) or expires_in_days <= 0 or expires_in_days > 3650:
            raise ValueError("expires_in_days must be greater than 0 and no more than 3650")
        expires_at = (datetime.now(timezone.utc) + timedelta(days=expires_in_days)).isoformat()
    if expires_at is not None:
        try:
            parsed_expiry = datetime.fromisoformat(expires_at)
        except (TypeError, ValueError) as error:
            raise ValueError("expires_at must be a valid ISO 8601 timestamp") from error
        if parsed_expiry.tzinfo is None:
            parsed_expiry = parsed_expiry.replace(tzinfo=timezone.utc)
        expires_at = parsed_expiry.astimezone(timezone.utc).isoformat()

    encoded = json.dumps(value, ensure_ascii=False)
    timestamp = _now()
    with _database() as connection:
        connection.execute(
            """INSERT INTO memories
               (key, value_json, category, source, created_at, updated_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET
                 value_json=excluded.value_json,
                 category=excluded.category,
                 source=excluded.source,
                 updated_at=excluded.updated_at,
                 expires_at=excluded.expires_at""",
            (key, encoded, category, source, timestamp, timestamp, expires_at),
        )


def recall(key: str) -> Any | None:
    """Retrieve one memory value by key."""
    with _database() as connection:
        _purge_expired(connection)
        row = connection.execute(
            "SELECT value_json FROM memories WHERE key = ?", (key,)
        ).fetchone()
        return json.loads(row["value_json"]) if row else None


def forget(key: str) -> bool:
    """Delete one memory and report whether it existed."""
    with _database() as connection:
        cursor = connection.execute("DELETE FROM memories WHERE key = ?", (key,))
        return cursor.rowcount > 0


def get_all_memories() -> dict[str, Any]:
    """Return all memory values without exposing internal metadata."""
    return load_memory()


def get_memory_records(category: str | None = None) -> list[dict[str, Any]]:
    """Return structured records, optionally filtered by category."""
    with _database() as connection:
        _purge_expired(connection)
        if category is None:
            rows = connection.execute(
                "SELECT * FROM memories ORDER BY updated_at DESC, key"
            ).fetchall()
        else:
            if category not in CATEGORIES:
                raise ValueError("Unknown memory category")
            rows = connection.execute(
                "SELECT * FROM memories WHERE category = ? ORDER BY updated_at DESC, key",
                (category,),
            ).fetchall()
        return [
            {"key": row["key"], "value": json.loads(row["value_json"]),
             "category": row["category"], "source": row["source"],
             "created_at": row["created_at"], "updated_at": row["updated_at"],
             "expires_at": row["expires_at"]}
            for row in rows
        ]


def search_memories(query: str, limit: int = 20) -> list[dict[str, Any]]:
    """Rank local memory records by matching query terms; never contacts a provider."""
    term = (query or "").strip().casefold()
    if not term:
        return []
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 100:
        raise ValueError("limit must be between 1 and 100")
    terms = set(re.findall(r"[a-z0-9]{2,}", term))
    if not terms:
        return []
    matches = []
    for record in get_memory_records():
        searchable = (
            record["key"].replace("_", " ").replace("-", " ")
            + " " + json.dumps(record["value"], ensure_ascii=False)
            + " " + record["category"] + " " + record["source"]
        ).casefold()
        score = sum(1 for token in terms if token in searchable)
        if score:
            matches.append((score, record))
    matches.sort(key=lambda item: item[1]["updated_at"], reverse=True)
    matches.sort(key=lambda item: item[0], reverse=True)
    return [record for _, record in matches[:limit]]


def export_memory(destination: str | Path) -> Path:
    """Export a versioned JSON backup including category and provenance."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": SCHEMA_VERSION, "memories": get_memory_records()}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def import_memory(source: str | Path) -> int:
    """Import a legacy key/value JSON object or a versioned JARVIS export."""
    payload = json.loads(Path(source).read_text(encoding="utf-8"))
    if isinstance(payload, dict) and isinstance(payload.get("memories"), list):
        records = payload["memories"]
    elif isinstance(payload, dict):
        records = [{"key": key, "value": value, "category": "general", "source": "legacy_import"}
                   for key, value in payload.items()]
    else:
        raise ValueError("Memory import must be a JSON object or versioned JARVIS export")
    imported = 0
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("key"), str):
            continue
        remember(record["key"], record.get("value"),
                 category=record.get("category", "general"),
                 source=record.get("source", "import"),
                 expires_at=record.get("expires_at"))
        imported += 1
    return imported
