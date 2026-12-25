"""GT2 GameHandler implementing detection, parsing, and CRC-32-safe serialization."""

from __future__ import annotations

import struct
import unicodedata

from turismo_editor.containers.ps1_card import SC_MAGIC, PS1SaveEntry
from turismo_editor.containers.ps1_icons import decode_sc_header
from turismo_editor.games.base import DetectedSave, GameId
from turismo_editor.games.gt2.checksum import (
    SAVE_CRC_RELATIVE_TO_SC,
    SAVE_DATA_SIZE,
    SAVE_SLOT_SIZE,
    SC_HEADER_SIZE,
    compute_gt2_crc32,
)
from turismo_editor.games.gt2.models import SaveData
from turismo_editor.games.gt2.profiles import detect_region, is_gt2_serial


def _is_gt2_replay(entry: PS1SaveEntry, payload: bytes) -> bool:
    if "REPLAY" in entry.filename.upper():
        return True
    sc_header = decode_sc_header(payload)
    if sc_header is None:
        return False
    return "replay" in unicodedata.normalize("NFKC", sc_header.title).lower()


def _matches_gt2_slot(entry: PS1SaveEntry, payload_len: int, min_needed: int) -> bool:
    if is_gt2_serial(entry.serial):
        return (not entry.block_indices) or payload_len == SAVE_SLOT_SIZE
    return (
        entry.serial == "Unknown"
        and not entry.block_indices
        and min_needed <= payload_len <= SAVE_SLOT_SIZE
    )


class GT2GameHandler:
    """Full read/write handler for Gran Turismo 2 (4-block) PS1 saves."""

    game_id = GameId.GT2
    display_name = "Gran Turismo 2 (PS1)"

    def detect(self, entry: PS1SaveEntry, payload: bytes) -> DetectedSave | None:
        min_needed = SC_HEADER_SIZE + SAVE_DATA_SIZE
        if len(payload) < min_needed or not payload.startswith(SC_MAGIC):
            return None
        if _is_gt2_replay(entry, payload) or not _matches_gt2_slot(entry, len(payload), min_needed):
            return None

        (stored_crc,) = struct.unpack_from("<I", payload, SAVE_CRC_RELATIVE_TO_SC)
        computed_crc = compute_gt2_crc32(payload)
        warnings = list(entry.warnings)
        if stored_crc != computed_crc:
            warnings.append(
                f"CRC-32 mismatch (stored 0x{stored_crc:08X}, computed 0x{computed_crc:08X}). "
                "Saving will update it."
            )

        return DetectedSave(
            game_id=self.game_id,
            game_name=self.display_name,
            entry=entry,
            region=detect_region(entry.serial),
            editable=True,
            warnings=warnings,
            stored_crc32=stored_crc,
            computed_crc32=computed_crc,
        )

    def parse(self, detected: DetectedSave, payload: bytes, text_encoding: str = "ascii") -> SaveData:
        save_bytes = payload[SC_HEADER_SIZE : SC_HEADER_SIZE + SAVE_DATA_SIZE]
        return SaveData.from_bytes(save_bytes, text_encoding=text_encoding)

    def build(
        self,
        detected: DetectedSave,
        original_payload: bytes,
        model: SaveData,
        text_encoding: str = "ascii",
        recalculate_crc32: bool = True,
        clear_unused_garage: bool = False,
    ) -> bytes:
        min_needed = SC_HEADER_SIZE + SAVE_DATA_SIZE
        end_pad = min(len(original_payload), SAVE_SLOT_SIZE)
        header_frames = original_payload[:SC_HEADER_SIZE]
        trailing_pad = original_payload[min_needed:end_pad]

        slot_buf = bytearray(header_frames)
        slot_buf.extend(
            model.to_bytes(text_encoding=text_encoding, clear_unused_garage=clear_unused_garage)
        )
        if recalculate_crc32:
            crc = compute_gt2_crc32(slot_buf)
            struct.pack_into("<I", slot_buf, SAVE_CRC_RELATIVE_TO_SC, crc)
            model.crc32 = crc
            detected.stored_crc32 = crc
            detected.computed_crc32 = crc
            detected.warnings = [w for w in detected.warnings if "CRC-32 mismatch" not in w]

        slot_buf.extend(trailing_pad)
        return bytes(slot_buf)
