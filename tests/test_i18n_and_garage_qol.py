"""Tests for v1.2: live EN/ID i18n, GT2 PWR/presets/wash, and GT1 wash parity."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from turismo_editor.core.i18n import normalize_language, tr
from turismo_editor.core.settings import AppSettings, load_settings, save_settings
from turismo_editor.games.gt1.models import GT1GarageCar, GT1SaveData
from turismo_editor.games.gt2.models import GarageCar, SaveData
from turismo_editor.games.gt2.profiles import SaveProfile
from turismo_editor.ui.garage_tab import GarageTab
from turismo_editor.ui.gt1_editor import GT1EditorWidget


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_i18n_lookup_and_settings_persistence(tmp_path: Path) -> None:
    assert tr("nav_garage", "en") == "Garage"
    assert tr("nav_garage", "id") == "Garasi"
    assert tr("nonexistent_key", "id") == "nonexistent_key"
    assert normalize_language("jp") == "en"

    cfg = tmp_path / "settings.json"
    save_settings(AppSettings(theme="dark", language="id"), cfg)
    loaded = load_settings(cfg)
    assert loaded.language == "id"


def test_gt2_pwr_wash_and_quick_presets() -> None:
    _ensure_qapp()
    car = GarageCar(
        car_id="s2w5n",
        displayed_power=400,
        displayed_weight=(2 << 13) | 1000,
        dirtiness=500,
        brake_level_front=18,
        brake_level_rear=6,
        asc_level=100,
        tcs_level=80,
    )
    dirty_two = GarageCar(car_id="dvpgn", displayed_power=450, displayed_weight=1350, dirtiness=300)
    save = SaveData(cars=[car, dirty_two])
    prof = SaveProfile(id="t", display_name="T", region="US", cars={"s2w5n": {"name": "Impreza"}})

    tab = GarageTab(on_dirty=lambda: None)
    tab.load(save, prof)
    assert "2.50 kg/HP" in tab._summary_label.text()

    tab._apply_default_brakes()
    assert tab._cars[0].brake_level_front == 12 and tab._cars[0].brake_level_rear == 12

    tab._apply_min_assists()
    assert tab._cars[0].asc_level == 1 and tab._cars[0].tcs_level == 1

    tab._wash_all_cars()
    assert all(c.dirtiness == 0 for c in tab._cars)

    tab._set_group_parts(tab._group_checks["Tires"], True)
    assert tab._cars[0].purchased_parts.flags["tires_racing_super_soft"] is True

    tab.set_language("id")
    assert tab.wash_car_btn.text() == "Cuci Mobil"
    assert tab.export_csv_btn.text() == "Ekspor CSV..."


def test_gt1_wash_all_and_language_switch() -> None:
    _ensure_qapp()
    save = GT1SaveData(
        cars=[GT1GarageCar(car_id=1, dirt=1200), GT1GarageCar(car_id=2, dirt=400)],
        car_prices=[10000, 20000],
    )
    from turismo_editor.containers.ps1_card import PS1SaveEntry
    from turismo_editor.games.base import DetectedSave, GameId

    det = DetectedSave(
        game_id=GameId.GT1,
        game_name="Gran Turismo 1",
        entry=PS1SaveEntry(entry_index=0, serial="SCUS-94194", filename="BASCUS-94194GT"),
        region="US",
        editable=True,
        stored_crc32=0,
        computed_crc32=0,
    )
    editor = GT1EditorWidget(on_dirty=lambda: None)
    editor.load(save, "MC", det)
    editor._wash_all_cars()
    assert all(c.dirt == 0 for c in editor._cars)
    editor.set_language("id")
    assert editor.wash_all_btn.text() == "Cuci Semua"


def test_i18n_key_parity_and_garage_filter_and_pwr_sort() -> None:
    from turismo_editor.core.i18n import _STRINGS

    assert set(_STRINGS["en"]) == set(_STRINGS["id"]), "EN/ID translation keys diverged"

    _ensure_qapp()
    slow = GarageCar(car_id="t2vzn", displayed_power=80, displayed_weight=(1 << 13) | 800, dirtiness=0)
    fast = GarageCar(car_id="x2esr", displayed_power=1000, displayed_weight=(2 << 13) | 800, dirtiness=250, racing_modified=True)
    save = SaveData(cars=[slow, fast])
    tab = GarageTab(on_dirty=lambda: None)
    tab.load(save, SaveProfile(id="t", display_name="T", region="US"))

    # Filter: RM Only
    tab.filter_combo.setCurrentIndex(tab.filter_combo.findData("rm"))
    assert tab.car_list.item(0).isHidden() is True
    assert tab.car_list.item(1).isHidden() is False

    # Filter: Dirty (>0)
    tab.filter_combo.setCurrentIndex(tab.filter_combo.findData("dirty"))
    assert tab.car_list.item(0).isHidden() is True
    assert tab.car_list.item(1).isHidden() is False

    # Filter: FF
    tab.filter_combo.setCurrentIndex(tab.filter_combo.findData("FF"))
    assert tab.car_list.item(0).isHidden() is False
    assert tab.car_list.item(1).isHidden() is True

    # Sort: PWR (best first: 0.80 kg/HP before 10.00 kg/HP)
    tab.filter_combo.setCurrentIndex(tab.filter_combo.findData("all"))
    tab.sort_combo.setCurrentIndex(tab.sort_combo.findData("pwr"))
    tab._sort_cars()
    assert tab._cars[0].car_id == "x2esr"
    assert tab._cars[1].car_id == "t2vzn"

    # Full ID translation on Tune Shop categories
    tab.set_language("id")
    assert tab.detail_tabs.tabText(2) == "Part Terbeli"
    assert tab._part_group_boxes["Muffler && Exhaust"].title() == "Muffler && Exhaust"
    assert tab._part_group_boxes["Drivetrain"].title() == "Drivetrain"
