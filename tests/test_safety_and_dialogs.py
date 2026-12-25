"""Tests for Turismo Editor 0.1.0-alpha engineering, safety, UX, and advanced editor features."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tomllib

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

import turismo_editor
from turismo_editor.containers import open_ps1_container
from turismo_editor.core.backups import backup_folder_stats, create_snapshot, list_snapshots, prune_snapshots
from turismo_editor.core.emulator_paths import detect_emulator_memcard_folders
from turismo_editor.core.history import UndoStack
from turismo_editor.core.i18n import _STRINGS
from turismo_editor.core.logging_utils import setup_logging
from turismo_editor.core.settings import AppSettings, get_settings_path, load_settings, reset_settings_to_default, save_settings
from turismo_editor.core.stockyard import StockyardDB, import_car_build_card_json
from turismo_editor.games.gt2.models import EQUIPPED_PART_FIELDS, GARAGE_CAR_SIZE, GarageCar
from turismo_editor.games.gt2.profiles import load_all_profiles
from turismo_editor.games.registry import GameRegistry
from turismo_editor.ui.about_dialog import AboutDialog
from turismo_editor.ui.command_palette import CommandPaletteDialog, PaletteCommand
from turismo_editor.ui.compare_dialog import CompareSavesDialog
from turismo_editor.ui.doctor_dialog import BackupHistoryDialog
from turismo_editor.ui.garage_tab import GarageTab
from turismo_editor.ui.main_window import MainWindow, _compute_file_sig
from turismo_editor.ui.settings_tab import SettingsTab

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_GT2 = REPO_ROOT / "sample_saves" / "gt2" / "us" / "SCUS-94455-1.mcd"
SAMPLE_GT2_ALT = REPO_ROOT / "sample_saves" / "gt2" / "us" / "1122.gme"
SAMPLE_GT1 = REPO_ROOT / "sample_saves" / "gt1" / "us" / "SCUS-94194-1.mcd"


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_version_locked_to_0_1_0_alpha() -> None:
    assert turismo_editor.__version__ == "0.1.0-alpha"
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["version"] == "0.1.0a1"


def test_hidpi_assets_and_manifest(qapp: QApplication) -> None:
    from PySide6.QtGui import QImage
    from turismo_editor.ui.theme import draw_app_emblem

    logo = QImage(str(REPO_ROOT / "src" / "turismo_editor" / "data" / "turismo_logo.png"))
    assert not logo.isNull()
    assert logo.width() == 512 and logo.height() == 512

    chk = QImage(str(REPO_ROOT / "src" / "turismo_editor" / "data" / "check_white.png"))
    assert not chk.isNull()
    assert chk.width() >= 48 and chk.height() >= 48

    manifest = (REPO_ROOT / "assets" / "turismo_editor.manifest").read_text(encoding="utf-8")
    assert "PerMonitorV2" in manifest

    pm2x = draw_app_emblem(34, dpr=2.0)
    assert pm2x.width() == 68 and pm2x.height() == 68
    assert pm2x.devicePixelRatio() == 2.0


def test_i18n_en_id_key_parity() -> None:
    en_keys = set(_STRINGS["en"])
    id_keys = set(_STRINGS["id"])
    assert en_keys == id_keys, f"Mismatch: EN-only={en_keys - id_keys}, ID-only={id_keys - en_keys}"
    # Keep natural Indonesian UI terminology
    for val in _STRINGS["id"].values():
        assert "perangkat lunak" not in val.lower()
        assert "uji mesin" not in val.lower()
        assert "kartu memori" not in val.lower()


def test_logging_setup_writes_rotating_log(tmp_path: Path) -> None:
    import logging

    log_file = tmp_path / "logs" / "test.log"
    created = setup_logging(log_file)
    assert created == log_file
    logging.getLogger("turismo_editor.test").info("hello alpha log")
    for h in list(logging.getLogger("turismo_editor").handlers):
        h.flush()
    assert log_file.is_file()
    assert "hello alpha log" in log_file.read_text(encoding="utf-8")


def test_emulator_folder_detection_deduplicates(tmp_path: Path) -> None:
    emu_dir = tmp_path / "DuckStation" / "memcards"
    emu_dir.mkdir(parents=True)
    missing_dir = tmp_path / "DoesNotExist"
    found = detect_emulator_memcard_folders(
        extra_candidates=[
            ("FakeDuck", emu_dir),
            ("FakeDuckDup", emu_dir / "."),
            ("Missing", missing_dir),
        ]
    )
    resolved = [f.path for f in found]
    assert emu_dir.resolve() in resolved
    assert resolved.count(emu_dir.resolve()) == 1
    assert missing_dir not in resolved


def test_backup_stats_and_prune_keeps_baseline_plus_newest(tmp_path: Path) -> None:
    save = tmp_path / "test.mcd"
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    for i in range(10):
        save.write_bytes(bytes([i]) * 128)
        create_snapshot(save, max_backups=20, now=t0 + timedelta(seconds=i))

    count, total_bytes = backup_folder_stats(save)
    assert count == 10
    assert total_bytes == 10 * 128

    all_before = sorted(s.backup_path.name for s in list_snapshots(save))
    baseline_name = all_before[0]
    newest_five = all_before[-5:]

    removed = prune_snapshots(save, max_backups=6)
    assert removed == 4
    after = sorted(s.backup_path.name for s in list_snapshots(save))
    assert len(after) == 6
    assert after[0] == baseline_name
    assert after[1:] == newest_five


def test_reset_settings_preserves_stockyard_and_profiles(tmp_path: Path) -> None:
    settings_file = tmp_path / "settings.json"
    stockyard_file = tmp_path / "stockyard.db"
    stockyard_file.write_bytes(b"precious-db-bytes")
    custom_profile = tmp_path / "profiles" / "gt2" / "mod.json"
    custom_profile.parent.mkdir(parents=True)
    custom_profile.write_text('{"id": "mod"}', encoding="utf-8")

    modified = AppSettings(theme="light", language="id", recent_files=["a.mcd"], auto_backup=False)
    save_settings(modified, path=settings_file)
    assert load_settings(settings_file).theme == "light"

    reset = reset_settings_to_default(path=settings_file)
    assert reset.theme == "dark"
    assert reset.language == "en"
    assert reset.auto_backup is True
    assert reset.recent_files == []
    assert load_settings(settings_file) == reset
    assert stockyard_file.read_bytes() == b"precious-db-bytes"
    assert custom_profile.exists()


def test_undo_stack_labels_and_depth() -> None:
    stack = UndoStack(max_steps=10)
    stack.reset(b"v0", label="Initial")
    assert stack.depth == 0
    assert stack.undo_label is None
    assert stack.redo_label is None

    assert stack.push(b"v1", label="Wash All")
    assert stack.push(b"v2", label="Tuning")
    assert stack.depth == 2
    assert stack.undo_label == "Tuning"

    assert stack.undo() == b"v1"
    assert stack.undo_label == "Wash All"
    assert stack.redo_label == "Tuning"
    assert stack.depth == 1

    assert stack.redo() == b"v2"
    assert stack.redo_label is None


def test_error_paths_corrupt_inputs(tmp_path: Path) -> None:
    bad_card = tmp_path / "truncated.mcr"
    bad_card.write_bytes(b"\x00" * 512)
    with pytest.raises((OSError, ValueError)):
        open_ps1_container(bad_card)

    bad_json = tmp_path / "bad_build.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises((ValueError, json.JSONDecodeError)):
        import_car_build_card_json(bad_json)

    bad_car = tmp_path / "short.gt2car"
    bad_car.write_bytes(b"\x00" * 20)
    assert len(bad_car.read_bytes()) != GARAGE_CAR_SIZE


def test_equipped_adv_and_batch_actions(qapp: QApplication, tmp_path: Path, monkeypatch) -> None:
    if not SAMPLE_GT2.is_file():
        pytest.skip("Sample GT2 save not present")

    reg = GameRegistry()
    container = open_ps1_container(SAMPLE_GT2)
    det = [d for d in reg.scan_container(container) if d.editable][0]
    handler = reg.get_handler(det.game_id)
    assert handler is not None
    profiles = load_all_profiles()
    profile = profiles.get("vanilla_us")
    save = handler.parse(det, container.read_entry_payload(det.entry.entry_index), text_encoding="ascii")
    assert len(save.cars) >= 2

    db = StockyardDB(tmp_path / "stock.db")
    tab = GarageTab(lambda: None, stockyard_db=db)
    tab.load(save, profile)

    # Equipped && Adv. round-trip
    assert tab.detail_tabs.count() == 4
    first_eq = EQUIPPED_PART_FIELDS[0]
    tab.equipped_spins[first_eq].setValue(1234)
    tab.adv_byte_spins["lsd_initial_front"].setValue(33)
    tab.adv_byte_spins["spring_frequency_front"].setValue(77)
    tab.turbo1_hex_edit.setText("0x11223344")
    tab.turbo2_spin.setValue(0x55)
    tab.eng_sound_id_spin.setValue(9)
    tab.mfr_spin.setValue(42)

    assert tab.apply_to(save)
    c0 = save.cars[0]
    assert c0.equipped_parts[first_eq] == 1234
    assert c0.lsd_initial_front == 33
    assert c0.spring_frequency_front == 77
    assert c0.turbo_boost_1 == 0x11223344
    assert c0.turbo_boost_2 == 0x55
    assert c0.engine_sound_id == 9
    assert c0.manufacturer == 42

    # Invalid Turbo Boost hex must NOT be silently swallowed
    tab.turbo1_hex_edit.setText("0xZZZZ")
    assert tab.try_commit_silent() is None
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Ok)
    assert tab.apply_to(save) is False
    tab.turbo1_hex_edit.setText("0x11223344")
    assert tab.apply_to(save) is True

    # Multi-select batch wash & unlock tires & export folder
    save.cars[0].dirtiness = 500
    save.cars[1].dirtiness = 400
    tab.load(save, profile)
    tab.car_list.item(0).setSelected(True)
    tab.car_list.item(1).setSelected(True)
    tab._batch_wash_selected()
    tab._batch_unlock_tires_selected()
    assert tab.apply_to(save)
    assert save.cars[0].dirtiness == 0
    assert save.cars[1].dirtiness == 0
    assert save.cars[0].purchased_parts.flags["tires_racing_super_soft"] is True

    exp_dir = tmp_path / "batch_export"
    exp_dir.mkdir()
    monkeypatch.setattr("turismo_editor.ui.garage_tab.QFileDialog.getExistingDirectory", lambda *a, **k: str(exp_dir))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: QMessageBox.StandardButton.Ok)
    tab._batch_export_selected()
    assert len(list(exp_dir.glob("*.gt2car"))) == 2

    # Batch delete with mocked Yes
    before_count = len(save.cars)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Yes)
    tab.car_list.clearSelection()
    tab.car_list.item(0).setSelected(True)
    tab._batch_delete_selected()
    assert tab.apply_to(save)
    assert len(save.cars) == before_count - 1


def test_settings_tab_preserves_garbage_mt_count_and_shows_tables(qapp: QApplication) -> None:
    if not SAMPLE_GT2.is_file():
        pytest.skip("Sample GT2 save not present")

    reg = GameRegistry()
    container = open_ps1_container(SAMPLE_GT2)
    det = [d for d in reg.scan_container(container) if d.editable][0]
    handler = reg.get_handler(det.game_id)
    assert handler is not None
    save = handler.parse(det, container.read_entry_payload(det.entry.entry_index), text_encoding="ascii")
    save.machine_test_400m.record_count = 0x80006B63  # Known garbage value in real saves

    tab = SettingsTab(lambda: None)
    tab.load(save, load_all_profiles().get("vanilla_us"))
    assert tab._mt_tables["400m"].rowCount() == len(save.machine_test_400m.records)
    assert tab._mt_tables["1000m"].rowCount() == len(save.machine_test_1000m.records)
    assert tab._mt_tables["max"].rowCount() == len(save.machine_test_max_speed.records)

    # Untouched apply_to must preserve garbage uint32 value byte-for-byte
    tab.apply_to(save)
    assert save.machine_test_400m.record_count == 0x80006B63

    # Explicit reset clears all three counts to 0
    tab._reset_machine_tests()
    tab.apply_to(save)
    assert save.machine_test_400m.record_count == 0
    assert save.machine_test_1000m.record_count == 0
    assert save.machine_test_max_speed.record_count == 0


def test_dialogs_and_main_window_alpha_wiring(qapp: QApplication, tmp_path: Path, monkeypatch) -> None:
    # Preserve user's real settings.json
    settings_path = get_settings_path()
    had_settings = settings_path.is_file()
    orig_settings_bytes = settings_path.read_bytes() if had_settings else None

    try:
        from PySide6.QtWidgets import QLabel

        about = AboutDialog(lang="en")
        assert any("0.1.0-alpha" in lbl.text() for lbl in about.findChildren(QLabel))
        about.close()

        ran: list[str] = []
        pal = CommandPaletteDialog([
            PaletteCommand("Open Garage", "Navigate", lambda: ran.append("garage")),
            PaletteCommand("Toggle Theme", "View", lambda: ran.append("theme")),
        ])
        pal.search.setText("theme")
        assert pal.list_widget.count() == 1
        pal._run_selected()
        assert ran == ["theme"]

        # BackupHistoryDialog stats + prune button
        save_copy = tmp_path / "bk.mcd"
        t0 = datetime(2026, 2, 1, tzinfo=timezone.utc)
        for i in range(8):
            save_copy.write_bytes(bytes([i]) * 64)
            create_snapshot(save_copy, max_backups=20, now=t0 + timedelta(seconds=i))
        bk_dlg = BackupHistoryDialog(save_copy)
        assert "8 snapshot" in bk_dlg.stats_label.text()
        assert bk_dlg.prune_btn.isEnabled()
        bk_dlg.close()

        # CompareSavesDialog & MainWindow wiring with external-mod guard
        if SAMPLE_GT2.is_file() and SAMPLE_GT2_ALT.is_file():
            transferred: list[GarageCar] = []
            cmp_dlg = CompareSavesDialog(
                GameRegistry(),
                profile=load_all_profiles().get("vanilla_us"),
                initial_left_path=SAMPLE_GT2,
                on_transfer_gt2_car=lambda c: (transferred.append(c), True)[1],
            )
            cmp_dlg._load_side("right", SAMPLE_GT2_ALT)
            assert cmp_dlg.diff_box.toPlainText()
            if cmp_dlg.right_cars_list.count() > 0:
                cmp_dlg.right_cars_list.setCurrentRow(0)
                monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: QMessageBox.StandardButton.Ok)
                cmp_dlg._transfer_selected()
                assert len(transferred) == 1
            cmp_dlg.close()

            local_save = tmp_path / "SCUS-94455-1.mcd"
            local_save.write_bytes(SAMPLE_GT2.read_bytes())
            win = MainWindow(stockyard_db=StockyardDB(tmp_path / "mw_stock.db"))
            win.open_file(local_save)
            assert win._loaded_file_sig == _compute_file_sig(local_save)
            assert win._help_menu.title() == "&Help"

            # Smart Undo/Redo menu label
            win._undo.push(bytes(bytearray(win._undo.current_payload))[:-1] + b"\x01", label="Wash All")
            win._refresh_undo_actions()
            assert win.undo_action.text() == "&Undo: Wash All"

            # Command palette includes Garage Car entries
            cmds = win._build_palette_commands()
            assert any(c.category == "Garage Car" for c in cmds)

            # External modification detection blocks overwrite when user picks No
            raw = bytearray(local_save.read_bytes())
            raw[-1] ^= 0xFF
            local_save.write_bytes(bytes(raw))
            monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.No)
            win._save_current()
            assert local_save.read_bytes() == bytes(raw)

            # Language switch translates new Help menu & Reset Settings item
            win._apply_language("id", persist=False)
            assert win._help_menu.title() == "&Bantuan"
            assert "Reset" in win.reset_settings_action.text()
            win.close()
    finally:
        if had_settings and orig_settings_bytes is not None:
            settings_path.write_bytes(orig_settings_bytes)
        elif not had_settings and settings_path.exists():
            settings_path.unlink()
