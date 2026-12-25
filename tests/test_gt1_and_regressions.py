"""Unit and regression tests for GT1 engine and real-world container/replay/doctor fixes."""

from __future__ import annotations

from pathlib import Path
import struct

from turismo_editor.containers import (
    MC_BLOCK_SIZE,
    MC_FRAME_SIZE,
    MC_RAW_SIZE,
    ContainerFormat,
    open_ps1_container,
    update_mc_frame_xor,
)
from turismo_editor.containers.ps1_card import (
    GME_HEADER_SIZE,
    NEXT_BLOCK_END,
    SC_HEADER_SIZE,
    STATE_IN_USE_FIRST,
    STATE_IN_USE_LAST,
    STATE_IN_USE_MIDDLE,
)
from turismo_editor.games.base import DetectedSave, GameId
from turismo_editor.games.gt1 import (
    GT1_EDC_RELATIVE_TO_SC,
    GT1_GARAGE_CAR_SIZE,
    GT1_MAX_CREDITS,
    GT1_SAVE_DATA_SIZE,
    GT1Damper,
    GT1GameHandler,
    GT1GarageCar,
    GT1LicenseResult,
    GT1SaveData,
    auto_fix_gt1_save,
    compute_gt1_edc,
    diagnose_gt1_save,
    diff_gt1_save_data,
)
from turismo_editor.games.gt1.profiles import GT1_EXPECTED_SLOT_SIZE
from turismo_editor.games.gt2.checksum import (
    SAVE_CRC_RELATIVE_TO_SC,
    SAVE_DATA_SIZE,
    SAVE_SLOT_SIZE,
    compute_gt2_crc32,
)
from turismo_editor.games.gt2.doctor import Severity, auto_fix_gt2_save, diagnose_gt2_save
from turismo_editor.games.gt2.encoding import encode_car_id
from turismo_editor.games.gt2.handler import GT2GameHandler
from turismo_editor.games.gt2.models import SaveData as GT2SaveData
from turismo_editor.games.registry import GameRegistry


def _write_chain(mc: bytearray, chain: tuple[int, ...], payload: bytes, filename: str) -> None:
    for idx, blk in enumerate(chain):
        state = (
            STATE_IN_USE_FIRST
            if idx == 0
            else STATE_IN_USE_LAST
            if idx == len(chain) - 1
            else STATE_IN_USE_MIDDLE
        )
        next_ptr = NEXT_BLOCK_END if idx == len(chain) - 1 else chain[idx + 1] - 1
        frame = bytearray(MC_FRAME_SIZE)
        struct.pack_into("<IIH", frame, 0x00, state, len(payload) if idx == 0 else 0, next_ptr)
        if idx == 0:
            raw_name = filename.encode("ascii")[:20]
            frame[0x0A : 0x0A + len(raw_name)] = raw_name
        update_mc_frame_xor(frame)
        mc[blk * MC_FRAME_SIZE : (blk + 1) * MC_FRAME_SIZE] = frame
        chunk = payload[idx * MC_BLOCK_SIZE : (idx + 1) * MC_BLOCK_SIZE]
        mc[blk * MC_BLOCK_SIZE : (blk + 1) * MC_BLOCK_SIZE] = chunk


def _make_blank_mc_bytes() -> bytearray:
    mc = bytearray(MC_RAW_SIZE)
    hdr = bytearray(MC_FRAME_SIZE)
    hdr[0:2] = b"MC"
    update_mc_frame_xor(hdr)
    mc[0:MC_FRAME_SIZE] = hdr
    return mc


def _make_gt1_slot(credits: int = 250000, day: int = 12, car_id: int = 84, color: int = 3) -> bytes:
    slot = bytearray(GT1_EXPECTED_SLOT_SIZE)
    slot[0:2] = b"SC"
    slot[2] = 0x13
    slot[3] = 0x05
    title = "ＧＴ　ｇａｍｅ　ｄａｔａ".encode("shift_jis")
    slot[0x04 : 0x04 + len(title)] = title

    body = GT1SaveData(
        elapsed_seconds=3661,
        credits=credits,
        game_day=day,
        current_car=0,
        cars=[GT1GarageCar(car_id=car_id, color=color)],
        car_prices=[1_500_000],
    )
    body.licenses["B"][0] = int(GT1LicenseResult.GOLD)
    raw_body = bytearray(body.to_bytes())
    edc = compute_gt1_edc(raw_body[:0x6BA4])
    struct.pack_into("<I", raw_body, 0x6BA4, edc)
    slot[SC_HEADER_SIZE : SC_HEADER_SIZE + GT1_SAVE_DATA_SIZE] = raw_body
    return bytes(slot)


def test_gt1_garage_car_round_trip_and_one_based_code() -> None:
    car = GT1GarageCar(
        car_id=163,
        color=5,
        adjustment=-3,
        gear_ratios=[3100, 2100, 1500, 1200, 950, 800, 0, 0],
        gear_count=5,
        wastegate=2,
        brake_f=10,
        downforce_f=30,
        damper_f=GT1Damper(1, 2, 3, 4),
        damper_r=GT1Damper(5, 6, 7, 8),
        dirt=123,
        special_model=1,
        _pad_5c=b"\xAA\xBB\xCC",
    )
    car.parts["turbine"] = 4
    car.parts["racing_modification"] = 1

    raw = car.to_bytes()
    assert len(raw) == GT1_GARAGE_CAR_SIZE
    (packed_code,) = struct.unpack_from("<H", raw, 0x00)
    assert packed_code == ((5 << 12) | 164)  # 1-based on memory card

    reparsed = GT1GarageCar.from_bytes(raw)
    assert reparsed == car
    assert reparsed.to_bytes() == raw

    # car_id == -1 encodes low 12 bits as 0 and round-trips safely
    empty = GT1GarageCar(car_id=-1, color=1)
    assert GT1GarageCar.from_bytes(empty.to_bytes()).car_id == -1


def test_gt1_handler_parse_edit_edc_and_diff(tmp_path: Path) -> None:
    mc = _make_blank_mc_bytes()
    _write_chain(mc, (1, 2, 3, 4, 5), _make_gt1_slot(), "BASCUS-94194GT")
    card_path = tmp_path / "gt1.mcr"
    card_path.write_bytes(mc)

    container = open_ps1_container(card_path)
    reg = GameRegistry()
    detected = reg.scan_container(container)
    assert len(detected) == 1
    det = detected[0]
    assert det.game_id == GameId.GT1 and det.editable is True and det.checksum_valid is True

    handler = GT1GameHandler()
    orig_payload = container.read_entry_payload(det.entry.entry_index)
    save = handler.parse(det, orig_payload)
    assert save.credits == 250000 and save.game_day == 12 and save.elapsed_seconds == 3661
    assert save.cars[0].car_id == 84 and save.cars[0].color == 3 and save.car_prices[0] == 1_500_000
    assert save.licenses["B"][0] == int(GT1LicenseResult.GOLD)

    # Exact byte-for-byte round-trip
    assert handler.build(det, orig_payload, save) == orig_payload

    # Mutate and verify diff + updated EDC-32 + reload
    before = GT1SaveData.from_bytes(save.to_bytes())
    save.credits = 1_234_567
    save.licenses["IA"][7] = int(GT1LicenseResult.GOLD)
    save.cars[0].color = 7
    changes = diff_gt1_save_data(before, save)
    assert any("Credits" in c for c in changes)
    assert any("IA-8" in c for c in changes)
    assert any("Garage #00" in c for c in changes)

    updated = handler.build(det, orig_payload, save)
    assert updated != orig_payload
    container.write_entry_payload(det.entry.entry_index, updated)
    container.save_to_path(create_backup=False)

    reopened = open_ps1_container(card_path)
    re_det = reg.scan_container(reopened)[0]
    assert re_det.checksum_valid is True
    re_save = handler.parse(re_det, reopened.read_entry_payload(re_det.entry.entry_index))
    assert re_save.credits == 1_234_567
    assert re_save.licenses["IA"][7] == int(GT1LicenseResult.GOLD)
    assert re_save.cars[0].color == 7


def test_gt1_doctor_and_auto_fix() -> None:
    save = GT1SaveData(credits=GT1_MAX_CREDITS + 50, current_car=9, cars=[GT1GarageCar(car_id=10)])
    save._raw_car_count_original = 105
    det = DetectedSave(
        game_id=GameId.GT1,
        game_name="Gran Turismo (PS1)",
        entry=open_ps1_container_stub_entry("SCPS-10045", "BISCPS-10045GT"),
        region="JP",
        editable=True,
        stored_crc32=0x11111111,
        computed_crc32=0x22222222,
    )
    codes = {i.code for i in diagnose_gt1_save(save, det)}
    assert {"EDC32_MISMATCH", "CAR_COUNT_INVALID", "CURRENT_CAR_INVALID", "CREDITS_OUT_OF_RANGE", "JP_YEN_SCALE_INFO"} <= codes

    actions = auto_fix_gt1_save(save)
    assert len(actions) == 3
    assert save.credits == GT1_MAX_CREDITS and save.current_car == 0

    # current_car == -1 with non-empty garage is valid in GT1
    save.current_car = -1
    assert "CURRENT_CAR_INVALID" not in {i.code for i in diagnose_gt1_save(save)}


def open_ps1_container_stub_entry(serial: str, filename: str):
    from turismo_editor.containers.ps1_card import PS1SaveEntry

    return PS1SaveEntry(
        entry_index=0,
        serial=serial,
        filename=filename,
        block_indices=(1, 2, 3, 4, 5),
        payload_size=GT1_EXPECTED_SLOT_SIZE,
    )


def test_gt1_rejects_car_settings_and_replays(tmp_path: Path) -> None:
    mc = _make_blank_mc_bytes()
    cs_slot = bytearray(_make_gt1_slot())
    rt_slot = bytearray(_make_gt1_slot())
    title_rt = "ＧＴ　ｒｅｐｌａｙ　ｄａｔａ".encode("shift_jis")
    rt_slot[0x04 : 0x04 + len(title_rt)] = title_rt
    _write_chain(mc, (1, 2, 3, 4, 5), bytes(cs_slot), "BASCUS-94194CS")
    _write_chain(mc, (6, 7, 8, 9, 10), bytes(rt_slot), "BASCUS-94194RT")
    path = tmp_path / "gt1_non_game.mcr"
    path.write_bytes(mc)

    assert GameRegistry().scan_container(open_ps1_container(path)) == []


def test_zero_header_gme_and_gt2_large_replay_guard(tmp_path: Path) -> None:
    mc = _make_blank_mc_bytes()
    # Valid 4-block GT2 save
    gt2_slot = bytearray(SAVE_SLOT_SIZE)
    gt2_slot[0:2] = b"SC"
    gt2_slot[2] = 0x13
    gt2_slot[3] = 0x04
    t_game = "ＧＴ２　Ｇａｍｅ　Ｆｉｌｅ".encode("shift_jis")
    gt2_slot[0x04 : 0x04 + len(t_game)] = t_game
    struct.pack_into("<I", gt2_slot, SC_HEADER_SIZE + 0x7C88, 77777)
    struct.pack_into("<I", gt2_slot, SAVE_CRC_RELATIVE_TO_SC, compute_gt2_crc32(gt2_slot))
    _write_chain(mc, (1, 2, 3, 4), bytes(gt2_slot), "BASCUS-94455GAME")

    # 6-block GT2 Replay that previously fooled GT2GameHandler.detect()
    replay_slot = bytearray(6 * MC_BLOCK_SIZE)
    replay_slot[0:2] = b"SC"
    replay_slot[2] = 0x13
    replay_slot[3] = 0x06
    t_rep = "ＧＴ２　Ｒｅｐｌａｙ　Ｆｉｌｅ".encode("shift_jis")
    replay_slot[0x04 : 0x04 + len(t_rep)] = t_rep
    _write_chain(mc, (5, 6, 7, 8, 9, 10), bytes(replay_slot), "BASCUS-94455REPLAY")

    # Zeroed 3,904-byte DexDrive header
    gme_path = tmp_path / "zero_hdr.gme"
    gme_path.write_bytes(bytes(GME_HEADER_SIZE) + bytes(mc))

    container = open_ps1_container(gme_path)
    assert container.format == ContainerFormat.GME
    detected = GameRegistry().scan_container(container)
    assert len(detected) == 1
    assert detected[0].entry.filename == "BASCUS-94455GAME"
    assert detected[0].checksum_valid is True

    # Also verify replay rejected even if filename didn't contain 'REPLAY'
    entry_no_tag = open_ps1_container_stub_entry("SCUS-94455", "BASCUS-94455MISC")
    assert GT2GameHandler().detect(entry_no_tag, bytes(replay_slot)) is None


def test_gt2_doctor_allows_minus_one_car_and_flags_corrupt_mt_count() -> None:
    raw = bytearray(SAVE_DATA_SIZE)
    struct.pack_into("<I", raw, 0x3C74, 1)
    struct.pack_into("<I", raw, 0x3C78, encode_car_id("tyt1r"))
    struct.pack_into("<I", raw, 0x3C78 + 0x8C, encode_car_id("tyt1r"))
    struct.pack_into("<h", raw, 0x7C8C, -1)  # valid in authentic GT2 saves
    struct.pack_into("<I", raw, 0x3A88 + 164, 0x80006B63)  # leftover RAM value in 1000m count
    struct.pack_into("<I", raw, 0x3A88, 9)  # normal full 400m count

    save = GT2SaveData.from_bytes(bytes(raw))
    eu_det = DetectedSave(
        game_id=GameId.GT2,
        game_name="Gran Turismo 2 (PS1)",
        entry=open_ps1_container_stub_entry("SCES-02380", "BESCES-02380GAME"),
        region="EU",
        editable=True,
        stored_crc32=1,
        computed_crc32=1,
    )
    issues = {i.code: i for i in diagnose_gt2_save(save, eu_det)}
    assert "CURRENT_CAR_INVALID" not in issues
    assert "MACHINE_TEST_COUNT_CORRUPT" in issues
    assert issues["MACHINE_TEST_BUG_RISK"].severity == Severity.INFO
    assert issues["MACHINE_TEST_BUG_RISK"].fixable is False

    # Auto-fix resets normal 400m >= 8, preserves 0x80006B63 corrupt marker
    actions = auto_fix_gt2_save(save)
    assert len(actions) == 1
    assert save.machine_test_400m.record_count == 0
    assert save.machine_test_1000m.record_count == 0x80006B63
