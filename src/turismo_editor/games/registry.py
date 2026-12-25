"""Registry matching PS1 save entries against registered Turismo Editor game handlers."""

from __future__ import annotations

from turismo_editor.containers.ps1_card import PS1Container, PS1SaveEntry
from turismo_editor.games.base import DetectedSave, GameHandler, GameId
from turismo_editor.games.gt1.handler import GT1GameHandler
from turismo_editor.games.gt2.handler import GT2GameHandler


class GameRegistry:
    """Dispatches PS1 container entries to the matching GT1/GT2 handler."""

    def __init__(self, handlers: list[GameHandler] | None = None) -> None:
        self.handlers: list[GameHandler] = (
            handlers if handlers is not None else [GT2GameHandler(), GT1GameHandler()]
        )
        self._by_id: dict[GameId, GameHandler] = {h.game_id: h for h in self.handlers}

    def get_handler(self, game_id: GameId) -> GameHandler | None:
        return self._by_id.get(game_id)

    def detect_entry(self, entry: PS1SaveEntry, payload: bytes) -> DetectedSave | None:
        for handler in self.handlers:
            matched = handler.detect(entry, payload)
            if matched is not None:
                return matched
        return None

    def scan_container(self, container: PS1Container) -> list[DetectedSave]:
        """Return every Gran Turismo save discovered inside `container`."""
        found: list[DetectedSave] = []
        for entry in container.entries:
            if entry.payload_size <= 0:
                continue
            payload = container.read_entry_payload(entry.entry_index)
            detected = self.detect_entry(entry, payload)
            if detected is not None:
                found.append(detected)
        return found
