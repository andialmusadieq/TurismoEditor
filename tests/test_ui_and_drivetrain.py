"""Tests for v1.1: GT2 drivetrain/weight split, CWE-22 cue guard, and headless PySide6 UI smoke."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from turismo_editor.core.profile_extractor import _resolve_disc_data_path
from turismo_editor.core.settings import get_settings_path
from turismo_editor.games.gt2.diff import diff_save_data
from turismo_editor.games.gt2.models import GarageCar, SaveData
from turismo_editor.games.gt2.profiles import SaveProfile
from turismo_editor.ui.events_tab import EventsTab
from turismo_editor.ui.garage_tab import GarageTab


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


@pytest.mark.parametrize(
    ("raw", "dt_code", "dt_label", "weight_kg"),
    [
        (0x042E, 0, "FR", 1070),
        (0x22DB, 1, "FF", 731),
        (0x445E, 2, "4WD", 1118),
        (0x6458, 3, "MR", 1112),
        (0x84DE, 4, "RR", 1246),
    ],
)
def test_gt2_displayed_weight_drivetrain_split(
    raw: int, dt_code: int, dt_label: str, weight_kg: int
) -> None:
    car = GarageCar(car_id="s2w5n", displayed_weight=raw)
    assert car.drivetrain_code == dt_code
    assert car.drivetrain_label == dt_label
    assert car.weight_kg == weight_kg

    # Preserve drivetrain when updating weight only
    car.set_weight_and_drivetrain(999)
    assert car.drivetrain_code == dt_code
    assert car.weight_kg == 999
    assert car.displayed_weight == ((dt_code << 13) | 999)


def test_gt2_diff_reports_drivetrain_and_weight_change() -> None:
    before = SaveData(cars=[GarageCar(car_id="s2w5n", displayed_weight=0x445E)])
    after = SaveData(cars=[GarageCar(car_id="s2w5n", displayed_weight=0x63E8)])
    changes = diff_save_data(before, after)
    assert any("4WD 1118kg -> MR 1000kg" in line for line in changes)


def test_cue_parser_blocks_path_traversal(tmp_path: Path) -> None:
    cue = tmp_path / "disc.cue"
    cue.write_text('FILE "../outside.bin" BINARY\n  TRACK 01 MODE2/2352\n', encoding="utf-8")
    with pytest.raises(ValueError, match="Unsafe track path"):
        _resolve_disc_data_path(cue)


def test_garage_tab_weight_sort_mask_and_silent_commit() -> None:
    _ensure_qapp()
    heavy_fr = GarageCar(car_id="dvpgn", displayed_weight=(0 << 13) | 1600)
    light_4wd = GarageCar(car_id="x2esr", displayed_weight=(2 << 13) | 800)
    save = SaveData(cars=[heavy_fr, light_4wd])
    prof = SaveProfile(
        id="test",
        display_name="Test",
        region="US",
        cars={"dvpgn": {"name": "Viper GTS"}, "x2esr": {"name": "Escudo"}},
    )

    tab = GarageTab(on_dirty=lambda: None)
    tab.load(save, prof)
    assert "FR" in tab._summary_label.text() and "1,600 kg" in tab._summary_label.text()

    # Sort by weight must use unpacked weight_kg (800 kg 4WD < 1,600 kg FR)
    pos = tab.sort_combo.findData("weight")
    tab.sort_combo.setCurrentIndex(pos)
    tab._sort_cars()
    assert tab._cars[0].car_id == "x2esr"
    assert tab._cars[1].car_id == "dvpgn"

    # Compatibility mask greys out incompatible parts; Hybrid unlock overrides
    tab.apply_compatibility_mask({"muffler_racing", "brakes"})
    assert tab._part_checks["brakes"].isEnabled() is True
    assert tab._part_checks["turbine_kit_stage_4"].isEnabled() is False
    tab.hybrid_unlock_check.setChecked(True)
    assert tab._part_checks["turbine_kit_stage_4"].isEnabled() is True

    # try_commit_silent rejects invalid car ID cleanly without raising
    tab.car_id_edit.setText("INVALID!!")
    assert tab.try_commit_silent() is None
    tab.car_id_edit.setText("x2esr")
    committed = tab.try_commit_silent()
    assert committed is not None and len(committed) == 2


def test_events_tab_filters_and_profile_mapping_banner() -> None:
    _ensure_qapp()
    save = SaveData()
    save.event_results[0] = 1
    save.event_results[1] = 2
    prof = SaveProfile(
        id="t",
        display_name="T",
        region="US",
        events={"0": {"category": "GT League", "name": "Sunday Cup"}},
    )
    tab = EventsTab(on_dirty=lambda: None)
    tab.load(save, prof)
    assert "1 / 248" in tab._mapping_text.text()

    tab._events_proxy.set_mode("won")
    assert tab._events_proxy.rowCount() == 1
    tab._events_proxy.set_mode("completed")
    assert tab._events_proxy.rowCount() == 2
    tab._events_proxy.set_mode("named")
    assert tab._events_proxy.rowCount() == 1
    tab._events_proxy.set_mode("all")
    assert tab._events_proxy.rowCount() == 248


def test_main_window_real_saves_and_theme_toggle() -> None:
    gt2_path = Path("sample_saves/gt2/us/SCUS-94455-1.mcd")
    gt1_path = Path("sample_saves/gt1/us/SCUS-94194-1.mcd")
    if not (gt2_path.is_file() and gt1_path.is_file()):
        pytest.skip("sample_saves not present in this environment")

    _ensure_qapp()
    from turismo_editor.ui.main_window import MainWindow

    cfg = get_settings_path()
    orig_cfg = cfg.read_bytes() if cfg.exists() else None
    try:
        win = MainWindow()
        win.open_file(gt2_path)
        assert win.game_pill.text() == "GT2"
        assert win.crc_pill.text() == "CRC OK"
        initial_theme = win._settings.theme
        expected_toggled = "light" if initial_theme == "dark" else "dark"
        win._toggle_theme()
        assert win._settings.theme == expected_toggled
        win._toggle_theme()
        assert win._settings.theme == initial_theme

        win.open_file(gt1_path)
        assert win.game_pill.text() == "GT1"
        assert win.crc_pill.text() == "EDC OK"
        win.close()
    finally:
        if orig_cfg is None:
            if cfg.exists():
                cfg.unlink()
        else:
            cfg.write_bytes(orig_cfg)
