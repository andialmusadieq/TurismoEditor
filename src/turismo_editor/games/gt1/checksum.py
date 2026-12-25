"""Integrity checksum (32-bit EDC) helpers for Gran Turismo 1 (PS1) save files."""

from __future__ import annotations

from turismo_editor.containers.ps1_card import SC_HEADER_SIZE

GT1_SAVE_DATA_SIZE = 0x6BA8  # 27,560 bytes (includes trailing 4-byte EDC)
GT1_EDC_RELATIVE_TO_DATA = 0x6BA4  # 27,556 bytes
GT1_EDC_RELATIVE_TO_SC = SC_HEADER_SIZE + GT1_EDC_RELATIVE_TO_DATA  # 0x6DA4

_EDC_INIT_SUM = 0xAAAA
_EDC_INIT_CRC = 0x3770
_EDC_POLY = 0x11021


def compute_gt1_edc(data: bytes | bytearray | memoryview) -> int:
    """Compute Gran Turismo 1's exact 32-bit EDC checksum over `data`.

    Note: Because incoming data bits are OR'd (not XOR'd) into bit 0 *after* XORing
    `0x11021` (whose bit 0 is 1), the recurrence is non-linear over GF(2) and must
    follow the exact 8-step bit loop below (~3 ms per 27 KB in pure Python).
    """
    sum_val = _EDC_INIT_SUM
    crc_val = _EDC_INIT_CRC
    poly = _EDC_POLY
    for byte in data:
        sum_val = ((sum_val + byte) ^ (byte << 8)) & 0xFFFF
        cur = byte
        # Unrolled 8-bit step matching GT1's exact shift -> carry XOR -> bit-0 OR order
        crc_val <<= 1
        if crc_val & 0x10000:
            crc_val ^= poly
        crc_val |= (cur >> 7) & 1
        crc_val <<= 1
        if crc_val & 0x10000:
            crc_val ^= poly
        crc_val |= (cur >> 6) & 1
        crc_val <<= 1
        if crc_val & 0x10000:
            crc_val ^= poly
        crc_val |= (cur >> 5) & 1
        crc_val <<= 1
        if crc_val & 0x10000:
            crc_val ^= poly
        crc_val |= (cur >> 4) & 1
        crc_val <<= 1
        if crc_val & 0x10000:
            crc_val ^= poly
        crc_val |= (cur >> 3) & 1
        crc_val <<= 1
        if crc_val & 0x10000:
            crc_val ^= poly
        crc_val |= (cur >> 2) & 1
        crc_val <<= 1
        if crc_val & 0x10000:
            crc_val ^= poly
        crc_val |= (cur >> 1) & 1
        crc_val <<= 1
        if crc_val & 0x10000:
            crc_val ^= poly
        crc_val |= cur & 1
    return (crc_val & 0xFFFF) | ((sum_val & 0xFFFF) << 16)
