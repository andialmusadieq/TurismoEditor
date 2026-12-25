"""Verified retail product serial codes for Gran Turismo 1 (PS1)."""

from __future__ import annotations

from turismo_editor.containers.ps1_card import MC_BLOCK_SIZE

GT1_BLOCK_COUNT = 5
GT1_EXPECTED_SLOT_SIZE = GT1_BLOCK_COUNT * MC_BLOCK_SIZE  # 40,960 bytes (0xA000)

# Verified via SerialStation
GT1_SERIAL_TO_REGION: dict[str, str] = {
    # North America (NTSC-U) — Original & Greatest Hits
    "SCUS-94194": "US",
    # Europe / Australia (PAL) — Original & Platinum
    "SCES-00984": "EU",
    # Japan & Asia (NTSC-J)
    "SCPS-10045": "JP",  # Original
    "SCPS-45149": "JP",  # Asia release
    "SCPS-91128": "JP",  # PlayStation the Best
    "SCPS-91301": "JP",  # PSone Books
}


def detect_gt1_region(serial: str) -> str:
    return GT1_SERIAL_TO_REGION.get(serial.strip().upper(), "Unknown")


def is_gt1_serial(serial: str) -> bool:
    return serial.strip().upper() in GT1_SERIAL_TO_REGION
