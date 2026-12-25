"""Bounded snapshot-based Undo/Redo stack for save editing sessions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class _HistoryEntry:
    label: str
    payload: bytes


class UndoStack:
    """Stores immutable serialized save-state snapshots for safe Undo/Redo."""

    def __init__(self, max_steps: int = 50) -> None:
        self._max_steps = max(2, max_steps)
        self._entries: list[_HistoryEntry] = []
        self._cursor: int = -1

    def reset(self, initial_payload: bytes, label: str = "Initial load") -> None:
        self._entries = [_HistoryEntry(label=label, payload=bytes(initial_payload))]
        self._cursor = 0

    def push(self, payload: bytes, label: str = "Edit") -> bool:
        """Push a new snapshot if it differs from the current tip. Returns True if pushed."""
        raw = bytes(payload)
        if 0 <= self._cursor < len(self._entries) and self._entries[self._cursor].payload == raw:
            return False
        if self._cursor < len(self._entries) - 1:
            self._entries = self._entries[: self._cursor + 1]
        self._entries.append(_HistoryEntry(label=label, payload=raw))
        if len(self._entries) > self._max_steps:
            overflow = len(self._entries) - self._max_steps
            self._entries = self._entries[overflow:]
        self._cursor = len(self._entries) - 1
        return True

    @property
    def can_undo(self) -> bool:
        return self._cursor > 0

    @property
    def can_redo(self) -> bool:
        return 0 <= self._cursor < len(self._entries) - 1

    @property
    def undo_label(self) -> str | None:
        if self.can_undo:
            return self._entries[self._cursor].label
        return None

    @property
    def redo_label(self) -> str | None:
        if self.can_redo:
            return self._entries[self._cursor + 1].label
        return None

    @property
    def depth(self) -> int:
        """Number of undo steps currently available."""
        return max(0, self._cursor)

    def undo(self) -> bytes | None:
        if not self.can_undo:
            return None
        self._cursor -= 1
        return self._entries[self._cursor].payload

    def redo(self) -> bytes | None:
        if not self.can_redo:
            return None
        self._cursor += 1
        return self._entries[self._cursor].payload

    @property
    def current_payload(self) -> bytes | None:
        if 0 <= self._cursor < len(self._entries):
            return self._entries[self._cursor].payload
        return None
