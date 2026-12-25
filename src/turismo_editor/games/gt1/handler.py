"""Full read/write GT1 GameHandler with EDC-32 checksum verification and recalculation."""

from __future__ import annotations

import struct
import unicodedata

from turismo_editor.containers.ps1_card import SC_HEADER_SIZE, SC_MAGIC, PS1SaveEntry
from turismo_editor.containers.ps1_icons import decode_sc_header
from turismo_editor.games.base import DetectedSave, GameId
from turismo_editor.games.gt1.checksum import (
    GT1_EDC_RELATIVE_TO_DATA,
    GT1_EDC_RELATIVE_TO_SC,
    GT1_SAVE_DATA_SIZE,
    compute_gt1_edc,
)
from turismo_editor.games.gt1.models import GT1SaveData
from turismo_editor.games.gt1.profiles import (
    GT1_EXPECTED_SLOT_SIZE,
    detect_gt1_region,
    is_gt1_serial,
)


def _is_gt1_non_career(entry: PS1SaveEntry, payload: bytes) -> bool:
    if entry.filename.upper().endswith(("CS", "RT")):
        return True
    sc_header = decode_sc_header(payload)
    if sc_header is None:
        return False
    norm_title = unicodedata.normalize("NFKC", sc_header.title).lower()
    return "replay" in norm_title or "setting" in norm_title


class GT1GameHandler:
    """Full read/write handler for Gran Turismo 1 (5-block '*GT') PS1 saves."""

    game_id = GameId.GT1
    display_name = "Gran Turismo (PS1)"

    def detect(self, entry: PS1SaveEntry, payload: bytes) -> DetectedSave | None:
        if not is_gt1_serial(entry.serial):
            return None
        if len(payload) < GT1_EXPECTED_SLOT_SIZE or not payload.startswith(SC_MAGIC):
            return None
        if entry.block_indices and len(payload) != GT1_EXPECTED_SLOT_SIZE:
            return None
        if _is_gt1_non_career(entry, payload):
            return None

        (stored_edc,) = struct.unpack_from("<I", payload, GT1_EDC_RELATIVE_TO_SC)
        computed_edc = compute_gt1_edc(payload[SC_HEADER_SIZE:GT1_EDC_RELATIVE_TO_SC])
        warnings = list(entry.warnings)
        if stored_edc != computed_edc:
            warnings.append(
                f"EDC-32 mismatch (stored 0x{stored_edc:08X}, computed 0x{computed_edc:08X}). "
                "Saving will update it."
            )

        return DetectedSave(
            game_id=self.game_id,
            game_name=self.display_name,
            entry=entry,
            region=detect_gt1_region(entry.serial),
            editable=True,
            warnings=warnings,
            stored_crc32=stored_edc,
            computed_crc32=computed_edc,
        )

    def parse(
        self, detected: DetectedSave, payload: bytes, text_encoding: str = "ascii"
    ) -> GT1SaveData:
        save_bytes = payload[SC_HEADER_SIZE : SC_HEADER_SIZE + GT1_SAVE_DATA_SIZE]
        return GT1SaveData.from_bytes(save_bytes)

    def build(
        self,
        detected: DetectedSave,
        original_payload: bytes,
        model: GT1SaveData,
        text_encoding: str = "ascii",
        recalculate_edc32: bool = True,
        clear_unused_garage: bool = False,
    ) -> bytes:
        min_needed = SC_HEADER_SIZE + GT1_SAVE_DATA_SIZE
        end_pad = min(len(original_payload), GT1_EXPECTED_SLOT_SIZE)
        header_frames = original_payload[:SC_HEADER_SIZE]
        trailing_pad = original_payload[min_needed:end_pad]

        body = bytearray(model.to_bytes(clear_unused_garage=clear_unused_garage))
        if recalculate_edc32:
            edc = compute_gt1_edc(body[:GT1_EDC_RELATIVE_TO_DATA])
            struct.pack_into("<I", body, GT1_EDC_RELATIVE_TO_DATA, edc)
            model.edc32 = edc
            detected.stored_crc32 = edc
            detected.computed_crc32 = edc
            detected.warnings = [w for w in detected.warnings if "EDC-32 mismatch" not in w]

        slot_buf = bytearray(header_frames)
        slot_buf.extend(body)
        slot_buf.extend(trailing_pad)
        return bytes(slot_buf)
