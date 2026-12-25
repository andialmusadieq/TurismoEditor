"""Unit tests for GT2 checksum, identifiers, and encodings."""

from __future__ import annotations

import zlib

import pytest

from turismo_editor.containers.ps1_card import (
    MC_FRAME_SIZE,
    compute_mc_frame_xor,
    update_mc_frame_xor,
    verify_mc_frame_xor,
)
from turismo_editor.games.gt2.checksum import (
    SAVE_CRC_RELATIVE_TO_SC,
    compute_gt2_crc32,
)
from turismo_editor.games.gt2.encoding import (
    STOCK_WHEEL_HASH,
    compute_track_hash,
    decode_car_id,
    decode_fixed_string,
    decode_wheel_hash,
    encode_car_id,
    encode_fixed_string,
    encode_wheel_hash,
    safe_decode_car_id,
)


def test_gt2_crc32_matches_ieee_zlib() -> None:
    payload = bytes(range(256)) * 127
    assert len(payload) >= SAVE_CRC_RELATIVE_TO_SC
    expected = zlib.crc32(payload[:SAVE_CRC_RELATIVE_TO_SC]) & 0xFFFFFFFF
    assert compute_gt2_crc32(payload) == expected


def test_gt2_crc32_rejects_short_buffer() -> None:
    with pytest.raises(ValueError):
        compute_gt2_crc32(b"too short")


def test_mc_frame_xor_stock_header() -> None:
    frame = bytearray(MC_FRAME_SIZE)
    frame[0:2] = b"MC"
    update_mc_frame_xor(frame)
    assert frame[0x7F] == 0x0E
    assert compute_mc_frame_xor(frame) == 0x0E
    assert verify_mc_frame_xor(frame) is True


@pytest.mark.parametrize("code", ["tyt1r", "nsn01", "hnd-a", "00000", "zzzzz", "frd9z"])
def test_car_id_round_trip(code: str) -> None:
    encoded = encode_car_id(code)
    assert decode_car_id(encoded) == code
    assert safe_decode_car_id(encoded) == code


def test_car_id_empty_and_hex_fallback() -> None:
    assert encode_car_id("") == 0
    assert safe_decode_car_id(0) == ""
    assert safe_decode_car_id(0x3FFFFFFF) == "0x3FFFFFFF"
    assert encode_car_id("0x3FFFFFFF") == 0x3FFFFFFF


@pytest.mark.parametrize("wheel", ["", "bb001-5s", "en012-4w", "oz100-5g", "yo007--b"])
def test_wheel_hash_round_trip(wheel: str) -> None:
    encoded = encode_wheel_hash(wheel)
    if wheel == "":
        assert encoded == STOCK_WHEEL_HASH
    assert decode_wheel_hash(encoded) == wheel


def test_track_hash_deterministic() -> None:
    assert compute_track_hash("roma") == compute_track_hash("roma")
    assert compute_track_hash("roma") != compute_track_hash("seattle")


def test_fixed_string_preserves_uninitialized_tail_bytes() -> None:
    original = b"BOB\x00\xDE\xAD\xBE\xEF\x12\x34\x56\x78"
    assert decode_fixed_string(original) == "BOB"
    assert encode_fixed_string("BOB", 12, preserve_tail_from=original) == original
    updated = encode_fixed_string("AL", 12, preserve_tail_from=original)
    assert updated[:3] == b"AL\x00"
    assert updated[3:] == original[3:]
