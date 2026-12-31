"""Tests for PS1 icons, card ops, backups, undo/redo, diff, Save Doctor, and stockyard."""

from __future__ import annotations

import sqlite3
import struct
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from turismo_editor.containers import (
    MC_BLOCK_SIZE,
    ContainerFormat,
    open_ps1_container,
)
from turismo_editor.containers.ps1_card import SC_HEADER_SIZE, create_blank_memory_card
from turismo_editor.containers.ps1_icons import ICON_HEIGHT, ICON_WIDTH, decode_sc_header
from turismo_editor.core.backups import create_snapshot, list_snapshots, restore_snapshot
from turismo_editor.core.history import UndoStack
from turismo_editor.core.stockyard import (
    SCHEMA_VERSION,
    StockyardDB,
    export_car_build_card_json,
    import_car_build_card_json,
)
from turismo_editor.games.gt2.checksum import (
    SAVE_CRC_RELATIVE_TO_SC,
    SAVE_DATA_SIZE,
    SAVE_SLOT_SIZE,
    compute_gt2_crc32,
)
from turismo_editor.games.gt2.diff import diff_save_data
from turismo_editor.games.gt2.doctor import Severity, auto_fix_gt2_save, diagnose_gt2_save
from turismo_editor.games.gt2.encoding import encode_car_id
from turismo_editor.games.gt2.models import EventResult, GarageCar, Language, SaveData
from turismo_editor.games.registry import GameRegistry


def _make_gt2_slot(money: int = 10000) -> bytes:
    slot = bytearray(SAVE_SLOT_SIZE)
    slot[0:2] = b"SC"
    slot[2] = 0x13  # 3 icon frames
    slot[3] = 0x04
    title = "GRAN TURISMO 2".encode("shift_jis")
    slot[0x04 : 0x04 + len(title)] = title
    # Palette index 0 = transparent black, index 1 = pure red (BGR555: 0x001F)
    struct.pack_into("<16H", slot, 0x60, 0x0000, 0x001F, *([0x7FFF] * 14))
    # Fill frame 1 pixel 0 = idx 1 (red), pixel 1 = idx 0 (transparent)
    slot[0x80] = 0x01
    slot[SC_HEADER_SIZE] = Language.EN_US
    struct.pack_into("<I", slot, SC_HEADER_SIZE + 0x7C88, money)
    struct.pack_into("<I", slot, SAVE_CRC_RELATIVE_TO_SC, compute_gt2_crc32(slot))
    return bytes(slot)


def test_ps1_icon_and_title_decoding() -> None:
    slot = _make_gt2_slot()
    hdr = decode_sc_header(slot)
    assert hdr is not None
    assert hdr.title == "GRAN TURISMO 2"
    assert hdr.icon_frame_count == 3
    assert hdr.block_count == 4
    assert len(hdr.icon_frames_rgba) == 3
    assert len(hdr.icon_frames_rgba[0]) == ICON_WIDTH * ICON_HEIGHT * 4
    # Pixel 0: pure red, opaque
    assert hdr.icon_frames_rgba[0][0:4] == bytes([255, 0, 0, 255])
    # Pixel 1: transparent black
    assert hdr.icon_frames_rgba[0][4:8] == bytes([0, 0, 0, 0])


def test_blank_card_import_copy_convert_and_delete(tmp_path: Path) -> None:
    card_a = create_blank_memory_card(tmp_path / "a.mcr")
    assert len(card_a.free_block_indices()) == 15
    allocated = card_a.import_payload_as_entry(_make_gt2_slot(money=55555), "BASCUS-94488GT2")
    assert allocated == (1, 2, 3, 4)
    assert len(card_a.free_block_indices()) == 11
    card_a.save_to_path(create_backup=False)

    # Convert to GME and reopen
    gme_path = tmp_path / "a.gme"
    card_a.export_converted_card(gme_path, ContainerFormat.GME)
    gme_card = open_ps1_container(gme_path)
    assert gme_card.format == ContainerFormat.GME
    assert len(GameRegistry().scan_container(gme_card)) == 1

    # Convert back to raw SRM
    srm_path = tmp_path / "a.srm"
    gme_card.export_converted_card(srm_path, ContainerFormat.MC)
    assert srm_path.read_bytes() == (tmp_path / "a.mcr").read_bytes()

    # Copy entry to card B
    card_b = create_blank_memory_card(tmp_path / "b.mcr")
    card_a.copy_entry_to(card_b, 0)
    assert len(card_b.free_block_indices()) == 11
    assert card_b.entries[0].payload_size == 4 * MC_BLOCK_SIZE

    # Delete entry from card A
    card_a.delete_entry(0)
    assert len(card_a.free_block_indices()) == 15
    assert card_a.entries == []


def test_time_machine_backups_prune_and_restore(tmp_path: Path) -> None:
    target = tmp_path / "save.mcr"
    base_time = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    for i in range(6):
        target.write_bytes(f"version-{i}".encode("ascii"))
        create_snapshot(target, max_backups=4, now=base_time + timedelta(seconds=i))

    snaps = list_snapshots(target)
    assert len(snaps) == 4
    # Baseline (earliest) must always be retained
    assert snaps[-1].backup_path.read_bytes() == b"version-0"
    assert snaps[0].backup_path.read_bytes() == b"version-5"

    # Restore baseline
    restore_snapshot(snaps[-1].backup_path, target)
    assert target.read_bytes() == b"version-0"


def test_undo_redo_stack() -> None:
    stack = UndoStack(max_steps=4)
    stack.reset(b"s0")
    assert not stack.can_undo and not stack.can_redo
    assert stack.push(b"s0") is False  # identical tip ignored
    assert stack.push(b"s1") is True
    assert stack.push(b"s2") is True
    assert stack.undo() == b"s1"
    assert stack.undo() == b"s0"
    assert stack.undo() is None
    assert stack.redo() == b"s1"
    stack.push(b"s3")  # discards s2 branch
    assert not stack.can_redo
    assert stack.current_payload == b"s3"


def test_save_doctor_and_auto_fix() -> None:
    raw = bytearray(SAVE_DATA_SIZE)
    struct.pack_into("<I", raw, 0x3C74, 1)
    struct.pack_into("<I", raw, 0x3C78, encode_car_id("tyt1r"))
    struct.pack_into("<I", raw, 0x3C78 + 0x8C, encode_car_id("tyt1r"))
    struct.pack_into("<h", raw, 0x7C8C, 5)  # out-of-range current_car
    struct.pack_into("<I", raw, 0x3A88, 8)  # full 400m machine test risk

    save = SaveData.from_bytes(bytes(raw))
    issues = diagnose_gt2_save(save)
    codes = {i.code for i in issues}
    assert "CURRENT_CAR_INVALID" in codes
    assert "MACHINE_TEST_BUG_RISK" in codes
    assert any(i.severity == Severity.WARNING for i in issues)

    actions = auto_fix_gt2_save(save)
    assert len(actions) == 2
    assert save.current_car == 0
    assert save.machine_test_400m.record_count == 0
    codes_after = {i.code for i in diagnose_gt2_save(save)}
    assert "CURRENT_CAR_INVALID" not in codes_after
    assert "MACHINE_TEST_BUG_RISK" not in codes_after


def test_diff_and_settings_round_trip() -> None:
    before = SaveData.from_bytes(bytes(SAVE_DATA_SIZE))
    after = SaveData.from_bytes(before.to_bytes())
    after.money = 99999
    after.event_results[0] = EventResult.FIRST
    after.global_settings.music_volume = 55
    after.arcade_settings.damage_enabled = True
    after.two_player_settings.handicap = -3
    reparsed = SaveData.from_bytes(after.to_bytes())
    assert reparsed.global_settings.music_volume == 55
    assert reparsed.arcade_settings.damage_enabled is True
    assert reparsed.two_player_settings.handicap == -3

    changes = diff_save_data(before, reparsed)
    assert any("Credits" in c for c in changes)
    assert any("Event #000" in c for c in changes)
    assert any("music_volume" in c for c in changes)
    assert any("handicap" in c for c in changes)


def test_stockyard_sqlite_and_json_build_card(tmp_path: Path) -> None:
    db = StockyardDB(tmp_path / "stockyard.db")
    car = GarageCar(
        car_id="tyt1r",
        body_id="tyt1r",
        displayed_power=512,
        displayed_weight=1100,
        car_value=80000,
    )
    car_id = db.add_gt2_car(car, label="Supra Drift", tags="drift,toyota", notes="Test tune")
    assert db.list_cars(query="drift")[0].id == car_id
    assert db.list_cars(query="rally") == []

    card_path = tmp_path / "supra.json"
    export_car_build_card_json(car, card_path, label="Supra Drift", tags="drift")
    loaded_car, lbl, tags, _ = import_car_build_card_json(card_path)
    assert loaded_car.to_bytes() == car.to_bytes()
    assert lbl == "Supra Drift" and tags == "drift"

    db.delete_car(car_id)
    assert db.list_cars() == []


def test_stockyard_schema_version_and_backup(tmp_path: Path) -> None:
    db_path = tmp_path / "stockyard.db"
    db = StockyardDB(db_path)
    assert db.schema_version() == SCHEMA_VERSION

    car = GarageCar(
        car_id="tyt1r",
        body_id="tyt1r",
        displayed_power=400,
        displayed_weight=1200,
        car_value=50000,
    )
    added_id = db.add_gt2_car(car, label="Backup Test")

    backup_path = tmp_path / "backups" / "stockyard_backup.db"
    result = db.backup_db(backup_path)
    assert result == backup_path.resolve()
    assert backup_path.is_file()

    with pytest.raises(ValueError):
        db.backup_db(db_path)

    restored = StockyardDB(backup_path)
    assert restored.schema_version() == SCHEMA_VERSION
    assert restored.get_car(added_id) is not None
    assert restored.get_car(added_id).raw_bytes == car.to_bytes()

    newer_path = tmp_path / "newer.db"
    conn = sqlite3.connect(str(newer_path))
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    conn.commit()
    conn.close()
    with pytest.raises(RuntimeError, match="newer than supported"):
        StockyardDB(newer_path)
