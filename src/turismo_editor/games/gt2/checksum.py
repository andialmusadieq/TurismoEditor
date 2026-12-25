"""Checksum helpers for GT2 save payloads and PS1 memory card frames."""

from __future__ import annotations

import zlib

from turismo_editor.containers.ps1_card import (
    MC_BLOCK_SIZE,
    MC_FRAME_SIZE,
    SC_HEADER_SIZE,
    compute_mc_frame_xor,
    update_mc_frame_xor,
    verify_mc_frame_xor,
)

SAVE_DATA_SIZE = 0x7CA0  # 31,904 bytes (includes 4-byte CRC-32 at the end)
SAVE_CRC_RELATIVE_TO_SC = 0x7E9C  # 32,412 bytes (0x200 + 0x7C9C)
SAVE_CRC_RELATIVE_TO_DATA = 0x7C9C  # 31,900 bytes
SAVE_SLOT_BLOCK_COUNT = 4
SAVE_SLOT_SIZE = SAVE_SLOT_BLOCK_COUNT * MC_BLOCK_SIZE  # 32,768 bytes (0x8000)

__all__ = [
    "MC_BLOCK_SIZE",
    "MC_FRAME_SIZE",
    "SAVE_CRC_RELATIVE_TO_DATA",
    "SAVE_CRC_RELATIVE_TO_SC",
    "SAVE_DATA_SIZE",
    "SAVE_SLOT_BLOCK_COUNT",
    "SAVE_SLOT_SIZE",
    "SC_HEADER_SIZE",
    "compute_gt2_crc32",
    "compute_mc_frame_xor",
    "update_mc_frame_xor",
    "verify_mc_frame_xor",
]


def compute_gt2_crc32(slot_bytes: bytes | bytearray | memoryview) -> int:
    """Compute the standard IEEE 802.3 CRC-32 over the first 0x7E9C bytes of a GT2 save slot."""
    if len(slot_bytes) < SAVE_CRC_RELATIVE_TO_SC:
        raise ValueError(
            f"GT2 save slot must be at least {SAVE_CRC_RELATIVE_TO_SC} bytes, got {len(slot_bytes)}"
        )
    return zlib.crc32(slot_bytes[:SAVE_CRC_RELATIVE_TO_SC]) & 0xFFFFFFFF
