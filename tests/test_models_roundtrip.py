"""Round-trip tests for GT2 SaveData, GarageCar, PurchasedParts, and EventResults."""

from __future__ import annotations

import random
import struct

from turismo_editor.games.gt2.checksum import SAVE_CRC_RELATIVE_TO_DATA, SAVE_DATA_SIZE
from turismo_editor.games.gt2.encoding import encode_car_id, encode_wheel_hash
from turismo_editor.games.gt2.models import (
    EVENT_COUNT,
    GARAGE_CAR_SIZE,
    EventResult,
    GarageCar,
    Language,
    LicenseTestResult,
    PurchasedParts,
    SaveData,
)


def _make_synthetic_save_data(seed: int = 42) -> bytes:
    rng = random.Random(seed)
    raw = bytearray(rng.getrandbits(8) for _ in range(SAVE_DATA_SIZE))
    raw[0x0000] = Language.EN_US
    struct.pack_into("<I", raw, 0x3C74, 3)
    for idx, code in enumerate(("tyt1r", "nsn01", "hnd2s")):
        car_off = 0x3C78 + idx * GARAGE_CAR_SIZE
        struct.pack_into("<IB", raw, car_off, encode_car_id(code), idx + 1)
        struct.pack_into("<I", raw, car_off + 0x08, encode_wheel_hash("bb001-5s"))
        struct.pack_into("<I", raw, car_off + 0x8C, encode_car_id(code))
    raw[0x7C8F : 0x7C8F + 13] = b"GT2HERO\x00\xAA\xBB\xCC\xDD\xEE"
    for idx in range(3):
        mt_base = 0x3A88 + idx * 164
        for rec in range(8):
            rec_off = mt_base + 4 + rec * 20
            struct.pack_into("<I", raw, rec_off, encode_car_id("tyt1r"))
            raw[rec_off + 8 : rec_off + 20] = b"ACE\x00\xCA\xFE\xBA\xBE\x11\x22\x33\x44"
    for idx in range(126):
        arc_off = 0x0218 + idx * 36
        struct.pack_into("<I", raw, arc_off + 20, encode_car_id("nsn01"))
        raw[arc_off + 24 : arc_off + 36] = b"P1\x00\x99\x88\x77\x66\x55\x44\x33\x22\x11"
    for lic in range(6):
        for tst in range(10):
            base = 0x1418 + (lic * 10 + tst) * 164
            for rec in range(5):
                raw[base + 104 + rec * 12 : base + 104 + (rec + 1) * 12] = (
                    b"DRV\x00\xDE\xAD\x00\x01\x02\x03\x04\x05"
                )
    return bytes(raw)


def test_purchased_parts_round_trip_preserves_extra_bits_and_padding() -> None:
    raw = bytes([0b1010_0101, 0b0101_1010, 0xFF, 0x00, 0xC3, 0x81, 0b1101_0011, 0x7E])
    parts = PurchasedParts.from_bytes(raw)
    assert parts.flags["asc"] is True
    assert parts.flags["brakes"] is False
    assert parts.flags["turbine_kit_stage_3"] is True
    assert parts.flags["turbine_kit_stage_4"] is True
    assert parts.to_bytes() == raw


def test_garage_car_round_trip_byte_identical() -> None:
    rng = random.Random(7)
    raw = bytearray(rng.getrandbits(8) for _ in range(GARAGE_CAR_SIZE))
    struct.pack_into("<I", raw, 0x00, encode_car_id("tyt1r"))
    struct.pack_into("<I", raw, 0x08, encode_wheel_hash("oz012-5w"))
    struct.pack_into("<I", raw, 0x8C, encode_car_id("nsn02"))
    car = GarageCar.from_bytes(bytes(raw))
    assert car.car_id == "tyt1r"
    assert car.body_id == "nsn02"
    assert car.wheel_code == "oz012-5w"
    assert car.to_bytes() == bytes(raw)


def test_save_data_exact_byte_for_byte_round_trip() -> None:
    raw = _make_synthetic_save_data()
    save = SaveData.from_bytes(raw)
    assert len(save.cars) == 3
    assert save.player_name == "GT2HERO"
    assert save.to_bytes() == raw


def test_event_results_packed_nibble_indexing_all_248_slots() -> None:
    raw = bytearray(_make_synthetic_save_data())
    expected = [(i % 6) + 1 for i in range(EVENT_COUNT)]
    expected[0] = EventResult.NONE
    expected[1] = EventResult.SIXTH
    expected[124] = EventResult.THIRD
    expected[246] = EventResult.FIRST
    expected[247] = EventResult.FIFTH

    for i in range(0, EVENT_COUNT, 2):
        raw[0x0118 + i // 2] = (expected[i] & 0x0F) | ((expected[i + 1] & 0x0F) << 4)

    save = SaveData.from_bytes(bytes(raw))
    assert save.event_results == expected

    save.event_results[246] = EventResult.FOURTH
    save.event_results[247] = EventResult.SECOND
    reparsed = SaveData.from_bytes(save.to_bytes())
    assert reparsed.event_results[246] == EventResult.FOURTH
    assert reparsed.event_results[247] == EventResult.SECOND
    assert reparsed.event_results[1] == EventResult.SIXTH
    assert reparsed.event_results[124] == EventResult.THIRD


def test_edit_money_garage_and_licenses() -> None:
    raw = _make_synthetic_save_data()
    save = SaveData.from_bytes(raw)
    save.money = 9_999_999
    save.stats.day = 42
    save.licenses["B"][0].best_result = LicenseTestResult.GOLD
    save.cars.pop(1)

    reparsed = SaveData.from_bytes(save.to_bytes())
    assert reparsed.money == 9_999_999
    assert reparsed.stats.day == 42
    assert reparsed.licenses["B"][0].best_result == LicenseTestResult.GOLD
    assert [c.car_id for c in reparsed.cars] == ["tyt1r", "hnd2s"]
    assert struct.unpack_from("<I", reparsed.to_bytes(), SAVE_CRC_RELATIVE_TO_DATA)[0] == save.crc32
