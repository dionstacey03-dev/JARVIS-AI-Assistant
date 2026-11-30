"""Bounded, in-memory command history with draft restoration."""
from __future__ import annotations


class CommandHistory:
    """Session-only command recall."""
    def __init__(self, limit: int = 50) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self.limit = limit
        self.entries: list[str] = []
        self._cursor = 0
        self._draft = ""

    def record(self, command: str) -> None:
        value = command.strip()
        if not value:
            return
        if not self.entries or self.entries[-1] != value:
            self.entries.append(value)
            self.entries = self.entries[-self.limit:]
        self.reset_navigation()

    def previous(self, current_text: str = "") -> str | None:
        if not self.entries:
            return None
        if self._cursor >= len(self.entries):
            self._draft = current_text
            self._cursor = len(self.entries)
        self._cursor = max(0, self._cursor - 1)
        return self.entries[self._cursor]

    def next(self) -> str | None:
        if self._cursor >= len(self.entries):
            return None
        self._cursor += 1
        if self._cursor == len(self.entries):
            return self._draft
        return self.entries[self._cursor]

    def reset_navigation(self) -> None:
        self._cursor = len(self.entries)
        self._draft = ""
