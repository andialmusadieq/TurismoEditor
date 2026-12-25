"""Common contracts for game-specific save detection, parsing, and serialization."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from turismo_editor.containers.ps1_card import PS1SaveEntry


class GameId(str, Enum):
    GT1 = "GT1"
    GT2 = "GT2"
    UNKNOWN = "UNKNOWN"


@dataclass
class DetectedSave:
    """A PS1 save entry enriched with game identification and editability status."""

    game_id: GameId
    game_name: str
    entry: PS1SaveEntry
    region: str
    editable: bool
    warnings: list[str] = field(default_factory=list)
    stored_crc32: int | None = None
    computed_crc32: int | None = None

    @property
    def checksum_valid(self) -> bool | None:
        if self.stored_crc32 is None or self.computed_crc32 is None:
            return None
        return self.stored_crc32 == self.computed_crc32

    @property
    def display_label(self) -> str:
        badge = self.game_id.value if self.game_id != GameId.UNKNOWN else "PS1"
        mode = "" if self.editable else " [Read-Only]"
        if self.entry.block_indices:
            blocks = ",".join(str(b) for b in self.entry.block_indices)
            return f"[{badge}] Blocks {blocks} — {self.entry.serial} [{self.region}]{mode}"
        return f"[{badge}] {self.entry.serial} [{self.region}]{mode}"


class GameHandler(Protocol):
    """Protocol implemented by each supported Gran Turismo title."""

    game_id: GameId
    display_name: str

    def detect(self, entry: PS1SaveEntry, payload: bytes) -> DetectedSave | None:
        """Return a `DetectedSave` if this entry belongs to this game, else None."""
        ...

    def parse(self, detected: DetectedSave, payload: bytes, text_encoding: str = "ascii") -> Any:
        """Parse raw slot payload into the game's typed save model."""
        ...

    def build(
        self,
        detected: DetectedSave,
        original_payload: bytes,
        model: Any,
        text_encoding: str = "ascii",
    ) -> bytes:
        """Serialize the model back into a valid raw slot payload with updated checksum."""
        ...
