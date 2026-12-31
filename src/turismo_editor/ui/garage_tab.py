"""Garage editor tab (up to 100 cars, tuning fields, 50-bit purchased parts, .gt2car I/O)."""

from __future__ import annotations

import copy
import csv
import io
import json
import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.containers.ps1_card import atomic_write_bytes
from turismo_editor.core.i18n import tr
from turismo_editor.core.stockyard import (
    StockyardDB,
    export_car_build_card_json,
    import_car_build_card_json,
)
from turismo_editor.games.gt2.encoding import encode_car_id, encode_wheel_hash
from turismo_editor.games.gt2.models import (
    EQUIPPED_PART_FIELDS,
    GARAGE_CAR_SIZE,
    GT2_DRIVETRAIN_LABELS,
    GT2_WEIGHT_MASK,
    MAX_GARAGE_CARS,
    PURCHASED_PART_BITS,
    AspirationType,
    GarageCar,
    SaveData,
)
from turismo_editor.games.gt2.profiles import SaveProfile
from turismo_editor.ui.hybrid_studio_dialog import HybridStudioDialog
from turismo_editor.ui.stockyard_dialog import StockyardDialog
from turismo_editor.ui.widgets import GearChartWidget


def _spin(low: int, high: int) -> QSpinBox:
    box = QSpinBox()
    box.setRange(low, high)
    return box


def _pretty_part_name(key: str) -> str:
    custom = {
        "lsd_1_5_way": "LSD 1.5 Way",
        "lsd_active_yaw_control": "Active Yaw Control (AYC)",
        "racing_modify": "Racing Modify [RM]",
        "brakes": "Sports Brakes",
        "brake_controller": "Brake Balance Controller",
        "na_tune_stage_1": "NA Tune Stage 1",
        "na_tune_stage_2": "NA Tune Stage 2",
        "na_tune_stage_3": "NA Tune Stage 3",
        "turbine_kit_stage_1": "Turbine Kit Stage 1",
        "turbine_kit_stage_2": "Turbine Kit Stage 2",
        "turbine_kit_stage_3": "Turbine Kit Stage 3",
        "turbine_kit_stage_4": "Turbine Kit Stage 4",
        "unused": "Unused Bit (0x01:0)",
    }
    if key in custom:
        return custom[key]
    return (
        key.replace("_", " ")
        .title()
        .replace("Lsd", "LSD")
        .replace("Asc", "ASC")
        .replace("Tcs", "TCS")
        .replace("Na ", "NA ")
    )


# 8 Tune Shop GT2 categories covering all 49 real PurchasedParts flags (+ 'unused' in Advanced).
PURCHASED_PART_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Muffler && Exhaust",
        ("muffler_sports", "muffler_semi_racing", "muffler_racing"),
    ),
    (
        "Brakes",
        ("brakes", "brake_controller"),
    ),
    (
        "Engine",
        (
            "na_tune_stage_1",
            "na_tune_stage_2",
            "na_tune_stage_3",
            "port_polish",
            "engine_balancing",
            "displacement",
            "computer",
        ),
    ),
    (
        "Drivetrain",
        (
            "clutch_single",
            "clutch_twin",
            "clutch_triple",
            "flywheel_sports",
            "flywheel_semi_racing",
            "flywheel_racing",
            "gear_close",
            "gear_super_close",
            "gear_racing",
            "propshaft",
            "lsd_1_way",
            "lsd_2_way",
            "lsd_1_5_way",
            "lsd_racing",
            "lsd_active_yaw_control",
        ),
    ),
    (
        "Turbo && Intercooler",
        (
            "turbine_kit_stage_1",
            "turbine_kit_stage_2",
            "turbine_kit_stage_3",
            "turbine_kit_stage_4",
            "intercooler_sports",
            "intercooler_racing",
        ),
    ),
    (
        "Suspension && Body",
        (
            "suspension_sports",
            "suspension_semi_racing",
            "suspension_racing",
            "lightweight_stage_1",
            "lightweight_stage_2",
            "lightweight_stage_3",
            "racing_modify",
        ),
    ),
    (
        "Tires",
        (
            "tires_sports",
            "tires_racing_hard",
            "tires_racing_medium",
            "tires_racing_soft",
            "tires_racing_super_soft",
            "tires_simulation",
            "tires_dirt",
        ),
    ),
    (
        "Assists (Electronics)",
        ("asc", "tcs"),
    ),
)

_ADVANCED_PART_KEYS = ("unused",)


class GarageTab(QWidget):
    """Master-detail garage editor for GT2 cars."""

    def __init__(
        self,
        on_dirty: Callable[[], None],
        stockyard_db: StockyardDB | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_dirty = on_dirty
        self._stockyard = stockyard_db or StockyardDB()
        self._cars: list[GarageCar] = []
        self._profile: SaveProfile | None = None
        self._current_index: int = -1
        self._loading_car = False
        self._lang = "en"
        self._part_checks: dict[str, QCheckBox] = {}
        self._group_checks: dict[str, list[str]] = {}
        self._allowed_parts_mask: set[str] | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        splitter = QSplitter()
        root.addWidget(splitter, 1)

        # Left pane: search + car list + action buttons
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 6, 0)
        self.count_label = QLabel("Garage: 0 / 100")
        self.count_label.setStyleSheet("font-weight: 700; font-size: 13px;")
        left_layout.addWidget(self.count_label)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search name, code, RM, ghost...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._filter_car_list)
        self.filter_combo = QComboBox()
        self._populate_filter_combo()
        self.filter_combo.currentIndexChanged.connect(lambda _=0: self._filter_car_list())
        filter_row = QHBoxLayout()
        filter_row.addWidget(self.search_edit, 1)
        filter_row.addWidget(self.filter_combo)
        left_layout.addLayout(filter_row)
        self.car_list = QListWidget()
        self.car_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.car_list.currentRowChanged.connect(self._on_row_changed)
        left_layout.addWidget(self.car_list, 1)

        btn_row1 = QHBoxLayout()
        self.up_btn = QPushButton("Up")
        self.down_btn = QPushButton("Down")
        self.dup_btn = QPushButton("Duplicate")
        self.del_btn = QPushButton("Delete")
        self.up_btn.clicked.connect(lambda: self._move_car(-1))
        self.down_btn.clicked.connect(lambda: self._move_car(1))
        self.dup_btn.clicked.connect(self._duplicate_car)
        self.del_btn.clicked.connect(self._delete_car)
        for b in (self.up_btn, self.down_btn, self.dup_btn, self.del_btn):
            btn_row1.addWidget(b)
        left_layout.addLayout(btn_row1)

        sort_row = QHBoxLayout()
        self.sort_combo = QComboBox()
        self._populate_sort_combo()
        self.sort_btn = QPushButton("Apply Sort")
        self.sort_btn.clicked.connect(self._sort_cars)
        sort_row.addWidget(self.sort_combo, 1)
        sort_row.addWidget(self.sort_btn)
        left_layout.addLayout(sort_row)

        btn_row2 = QHBoxLayout()
        self.import_btn = QPushButton("Import")
        self.export_btn = QPushButton("Export")
        self.to_stockyard_btn = QPushButton("Send Stockyard")
        self.open_stockyard_btn = QPushButton("Stockyard...")
        self.import_btn.clicked.connect(self._import_car)
        self.export_btn.clicked.connect(self._export_car)
        self.to_stockyard_btn.clicked.connect(self._send_to_stockyard)
        self.open_stockyard_btn.clicked.connect(self.open_stockyard_dialog)
        for b in (self.import_btn, self.export_btn, self.to_stockyard_btn, self.open_stockyard_btn):
            btn_row2.addWidget(b)
        left_layout.addLayout(btn_row2)

        btn_row3 = QHBoxLayout()
        self.wash_all_btn = QPushButton(tr("garage_wash_all", self._lang))
        self.wash_all_btn.setToolTip("Set dirtiness = 0 for every car in the garage.")
        self.export_csv_btn = QPushButton(tr("garage_export_csv", self._lang))
        self.export_csv_btn.setToolTip("Export garage specs & PWR telemetry to UTF-8 CSV.")
        self.batch_btn = QPushButton("Batch...")
        self.batch_btn.setToolTip("Run actions on multiple Ctrl/Shift-selected cars.")
        self._batch_menu = QMenu(self)
        self._batch_wash_act = self._batch_menu.addAction("Wash Selected", self._batch_wash_selected)
        self._batch_tires_act = self._batch_menu.addAction(
            "Unlock All Tires (Selected)", self._batch_unlock_tires_selected
        )
        self._batch_export_act = self._batch_menu.addAction(
            "Export Selected (.gt2car folder)...", self._batch_export_selected
        )
        self._batch_stock_act = self._batch_menu.addAction(
            "Send Selected to Stockyard", self._batch_send_to_stockyard
        )
        self._batch_menu.addSeparator()
        self._batch_del_act = self._batch_menu.addAction("Delete Selected", self._batch_delete_selected)
        self.batch_btn.setMenu(self._batch_menu)
        self.wash_all_btn.clicked.connect(self._wash_all_cars)
        self.export_csv_btn.clicked.connect(self._export_garage_csv)
        btn_row3.addWidget(self.wash_all_btn)
        btn_row3.addWidget(self.export_csv_btn)
        btn_row3.addWidget(self.batch_btn)
        left_layout.addLayout(btn_row3)

        self.hybrid_btn = QPushButton(tr("garage_hybrid_cta", self._lang))
        self.hybrid_btn.setObjectName("primaryBtn")
        self.hybrid_btn.clicked.connect(self.open_hybrid_studio)
        left_layout.addWidget(self.hybrid_btn)

        splitter.addWidget(left)

        # Right pane: compact summary bar + detail tabs
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(6, 0, 0, 0)
        right_layout.setSpacing(6)

        self._summary_bar = QFrame()
        self._summary_bar.setObjectName("infoBanner")
        sum_lay = QHBoxLayout(self._summary_bar)
        sum_lay.setContentsMargins(10, 6, 10, 6)
        self._summary_label = QLabel("Select a car from the garage to inspect & edit.")
        self._summary_label.setObjectName("monoValue")
        self._summary_label.setWordWrap(True)
        sum_lay.addWidget(self._summary_label, 1)
        self.wash_car_btn = QPushButton(tr("garage_wash_car", self._lang))
        self.wash_car_btn.setObjectName("miniBtn")
        self.wash_car_btn.setToolTip("Reset current car dirtiness to 0.")
        self.wash_car_btn.clicked.connect(self._wash_current_car)
        sum_lay.addWidget(self.wash_car_btn)
        right_layout.addWidget(self._summary_bar)

        self.detail_tabs = QTabWidget()
        self.detail_tabs.addTab(self._build_identity_tab(), "Identity && Display")
        self.detail_tabs.addTab(self._build_tuning_tab(), "Gears && Setup")
        self.detail_tabs.addTab(self._build_parts_tab(), "Purchased Parts")
        self.detail_tabs.addTab(self._build_equipped_advanced_tab(), "Equipped && Adv.")
        right_layout.addWidget(self.detail_tabs, 1)
        splitter.addWidget(right)
        splitter.setSizes([385, 625])

        self._set_detail_enabled(False)

    def _build_identity_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)
        self.car_id_edit = QLineEdit()
        self.body_id_edit = QLineEdit()
        self.colour_spin = _spin(0, 255)
        self.wheel_edit = QLineEdit()
        self.wheel_edit.setPlaceholderText("Empty = stock (e.g. bb001-5s)")
        self.value_spin = _spin(0, 2_147_483_647)
        self.value_spin.setGroupSeparatorShown(True)
        self.power_mult_spin = _spin(0, 65535)
        self.disp_power_spin = _spin(0, 0x3FFF)
        self.disp_torque_spin = _spin(0, 65535)
        self.drivetrain_combo = QComboBox()
        for dt_code in range(8):
            label = GT2_DRIVETRAIN_LABELS.get(dt_code, f"DT{dt_code} (Raw)")
            self.drivetrain_combo.addItem(label, dt_code)
        self.disp_weight_spin = _spin(0, GT2_WEIGHT_MASK)
        self.raw_weight_label = QLabel("0x0000")
        self.raw_weight_label.setObjectName("monoMuted")
        wt_row = QHBoxLayout()
        wt_row.addWidget(self.drivetrain_combo)
        wt_row.addWidget(self.disp_weight_spin, 1)
        wt_row.addWidget(self.raw_weight_label)
        self.dirtiness_spin = _spin(0, 65535)
        self.cvt_check = QCheckBox("CVT Behavior Flag")
        self.rm_check = QCheckBox("Racing Modified Flag")

        form.addRow("Car Code (5 chars):", self.car_id_edit)
        form.addRow("Body Code (5 chars):", self.body_id_edit)
        form.addRow("Color Index:", self.colour_spin)
        form.addRow("Wheel Code:", self.wheel_edit)
        form.addRow("Car Value (Cr):", self.value_spin)
        form.addRow("Power Multiplier:", self.power_mult_spin)
        form.addRow("Displayed HP:", self.disp_power_spin)
        form.addRow("Displayed Torque:", self.disp_torque_spin)
        form.addRow("Drivetrain & Weight (kg):", wt_row)
        form.addRow("Dirtiness:", self.dirtiness_spin)
        form.addRow("", self.cvt_check)
        form.addRow("", self.rm_check)

        for edit in (self.car_id_edit, self.body_id_edit, self.wheel_edit):
            edit.editingFinished.connect(self._apply_current_car_and_dirty)
        for spin in (
            self.colour_spin,
            self.value_spin,
            self.power_mult_spin,
            self.disp_power_spin,
            self.disp_torque_spin,
            self.disp_weight_spin,
            self.dirtiness_spin,
        ):
            spin.valueChanged.connect(self._apply_current_car_and_dirty)
        self.drivetrain_combo.currentIndexChanged.connect(self._apply_current_car_and_dirty)
        self.cvt_check.toggled.connect(self._apply_current_car_and_dirty)
        self.rm_check.toggled.connect(self._apply_current_car_and_dirty)
        return widget

    def _build_tuning_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("scrollHost")
        outer_v = QVBoxLayout(inner)
        preset_row = QHBoxLayout()
        self.brake_default_btn = QPushButton(tr("garage_brake_default", self._lang))
        self.brake_default_btn.setObjectName("miniBtn")
        self.brake_default_btn.setToolTip("Set Front/Rear brake balance to GT2 retail default (12 / 12).")
        self.brake_default_btn.clicked.connect(self._apply_default_brakes)
        self.assists_min_btn = QPushButton(tr("garage_assists_min", self._lang))
        self.assists_min_btn.setObjectName("miniBtn")
        self.assists_min_btn.setToolTip("Set ASC & TCS levels to minimum (1 / 1).")
        self.assists_min_btn.clicked.connect(self._apply_min_assists)
        preset_row.addWidget(self.brake_default_btn)
        preset_row.addWidget(self.assists_min_btn)
        preset_row.addStretch(1)
        outer_v.addLayout(preset_row)
        layout = QHBoxLayout()
        outer_v.addLayout(layout, 1)

        gear_group = QGroupBox("Transmission")
        gear_form = QFormLayout(gear_group)
        self.gear_spins: dict[str, QSpinBox] = {}
        for attr, label in (
            ("gear_reverse", "Reverse"),
            ("gear_1", "1st Gear"),
            ("gear_2", "2nd Gear"),
            ("gear_3", "3rd Gear"),
            ("gear_4", "4th Gear"),
            ("gear_5", "5th Gear"),
            ("gear_6", "6th Gear"),
            ("gear_7", "7th Gear"),
        ):
            sp = _spin(-32768, 32767)
            sp.valueChanged.connect(self._apply_current_car_and_dirty)
            self.gear_spins[attr] = sp
            gear_form.addRow(label + ":", sp)

        self.final_drive_spin = _spin(0, 65535)
        self.auto_gear_spin = _spin(-128, 127)
        self.torque_split_spin = _spin(-128, 127)
        for sp in (self.final_drive_spin, self.auto_gear_spin, self.torque_split_spin):
            sp.valueChanged.connect(self._apply_current_car_and_dirty)
        gear_form.addRow("Final Drive:", self.final_drive_spin)
        gear_form.addRow("Auto Setting:", self.auto_gear_spin)
        gear_form.addRow("Torque Split:", self.torque_split_spin)
        self.gear_chart = GearChartWidget()
        gear_form.addRow(self.gear_chart)
        layout.addWidget(gear_group, 1)

        setup_group = QGroupBox("Chassis, Aero && Assists")
        setup_form = QFormLayout(setup_group)
        self.byte_setup_spins: dict[str, QSpinBox] = {}
        for attr, label in (
            ("brake_level_front", "Brake Level F"),
            ("brake_level_rear", "Brake Level R"),
            ("downforce_front", "Downforce F"),
            ("downforce_rear", "Downforce R"),
            ("camber_front", "Camber F"),
            ("camber_rear", "Camber R"),
            ("ride_height_front", "Ride Height F"),
            ("ride_height_rear", "Ride Height R"),
            ("toe_front", "Toe F"),
            ("toe_rear", "Toe R"),
            ("spring_rate_front", "Spring Rate F"),
            ("spring_rate_rear", "Spring Rate R"),
            ("stabilizer_front", "Stabilizer F"),
            ("stabilizer_rear", "Stabilizer R"),
            ("asc_level", "ASC Level"),
            ("tcs_level", "TCS Level"),
        ):
            sp = _spin(0, 255)
            sp.valueChanged.connect(self._apply_current_car_and_dirty)
            self.byte_setup_spins[attr] = sp
            setup_form.addRow(label + ":", sp)
        layout.addWidget(setup_group, 1)

        scroll.setWidget(inner)
        return scroll

    def _build_parts_toolbar(self) -> list[QHBoxLayout]:
        btn_row1 = QHBoxLayout()
        self._parts_unlock_btn = QPushButton(tr("parts_check_all", self._lang))
        self._parts_clear_btn = QPushButton(tr("parts_clear_all", self._lang))
        self._parts_unlock_btn.clicked.connect(lambda: self._set_all_parts(True))
        self._parts_clear_btn.clicked.connect(lambda: self._set_all_parts(False))
        self.unlock_tires_btn = QPushButton(tr("garage_all_tires", self._lang))
        self.unlock_tires_btn.setObjectName("miniBtn")
        self.unlock_tires_btn.clicked.connect(
            lambda: self._set_group_parts(self._group_checks.get("Tires", []), True)
        )
        btn_row1.addWidget(self._parts_unlock_btn)
        btn_row1.addWidget(self._parts_clear_btn)
        btn_row1.addWidget(self.unlock_tires_btn)
        btn_row1.addStretch(1)

        btn_row2 = QHBoxLayout()
        self.hybrid_unlock_check = QCheckBox(tr("parts_hybrid_unlock", self._lang))
        self.hybrid_unlock_check.setToolTip(
            "Override per-car compatibility locks when a GT2.VOL compatibility table is active."
        )
        self.hybrid_unlock_check.toggled.connect(self._refresh_part_enablement)
        self.show_unused_check = QCheckBox(tr("parts_show_unused", self._lang))
        self.show_unused_check.setToolTip(
            "Reveals reserved bit 0x01:0. Even when hidden, its state is preserved byte-for-byte on save."
        )
        self.show_unused_check.toggled.connect(self._toggle_advanced_parts)
        btn_row2.addWidget(self.hybrid_unlock_check)
        btn_row2.addStretch(1)
        btn_row2.addWidget(self.show_unused_check)
        return [btn_row1, btn_row2]

    def _build_part_category_box(self, cat_title: str, valid_keys: list[str]) -> QGroupBox:
        self._group_checks[cat_title] = valid_keys
        group = QGroupBox(cat_title)
        self._part_group_boxes[cat_title] = group
        g_lay = QVBoxLayout(group)
        g_lay.setSpacing(5)
        g_lay.setContentsMargins(10, 12, 10, 8)

        hdr = QHBoxLayout()
        count_lbl = QLabel(f"{len(valid_keys)} items")
        count_lbl.setObjectName("mutedLabel")
        hdr.addWidget(count_lbl)
        hdr.addStretch(1)
        g_all = QPushButton("All")
        g_all.setObjectName("miniBtn")
        g_clr = QPushButton("Clear")
        g_clr.setObjectName("miniBtn")
        self._part_group_btns.append((g_all, g_clr))
        g_all.clicked.connect(lambda _=False, ks=valid_keys: self._set_group_parts(ks, True))
        g_clr.clicked.connect(lambda _=False, ks=valid_keys: self._set_group_parts(ks, False))
        hdr.addWidget(g_all)
        hdr.addWidget(g_clr)
        g_lay.addLayout(hdr)

        cols = 3 if (len(valid_keys) == 3 and all(len(_pretty_part_name(k)) <= 20 for k in valid_keys)) else 2
        sub_grid = QGridLayout()
        sub_grid.setHorizontalSpacing(18)
        sub_grid.setVerticalSpacing(5)
        for p_idx, part_name in enumerate(valid_keys):
            cb = QCheckBox(_pretty_part_name(part_name))
            cb.toggled.connect(self._apply_current_car_and_dirty)
            self._part_checks[part_name] = cb
            sub_grid.addWidget(cb, p_idx // cols, p_idx % cols)
        for c_idx in range(cols):
            sub_grid.setColumnStretch(c_idx, 1)
        g_lay.addLayout(sub_grid)
        return group

    def _build_advanced_bits_box(self, known_bits: set[str]) -> QGroupBox:
        group = QGroupBox("Advanced / Reserved Bits")
        adv_lay = QHBoxLayout(group)
        for part_name in _ADVANCED_PART_KEYS:
            if part_name in known_bits:
                cb = QCheckBox(_pretty_part_name(part_name))
                cb.toggled.connect(self._apply_current_car_and_dirty)
                self._part_checks[part_name] = cb
                adv_lay.addWidget(cb)
        adv_note = QLabel("Preserved byte-for-byte on round-trip even while hidden.")
        adv_note.setObjectName("mutedLabel")
        adv_lay.addWidget(adv_note)
        adv_lay.addStretch(1)
        group.setVisible(False)
        return group

    def _build_parts_tab(self) -> QWidget:
        widget = QWidget()
        root = QVBoxLayout(widget)
        root.setSpacing(8)
        for row_lay in self._build_parts_toolbar():
            root.addLayout(row_lay)

        info_bar = QFrame()
        info_bar.setObjectName("infoBanner")
        ib_lay = QHBoxLayout(info_bar)
        ib_lay.setContentsMargins(10, 6, 10, 6)
        self._compat_info_label = QLabel(
            "Segmented by GT2 Tune Shop category. Per-car part grey-out activates automatically "
            "when a verified GT2.VOL compatibility mask is loaded in the active profile."
        )
        self._compat_info_label.setObjectName("infoBannerText")
        self._compat_info_label.setWordWrap(True)
        ib_lay.addWidget(self._compat_info_label)
        root.addWidget(info_bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        grid_host = QWidget()
        grid_host.setObjectName("scrollHost")
        outer_grid = QVBoxLayout(grid_host)
        outer_grid.setSpacing(8)
        outer_grid.setContentsMargins(2, 2, 6, 2)

        self._part_group_boxes: dict[str, QGroupBox] = {}
        self._part_group_btns: list[tuple[QPushButton, QPushButton]] = []
        known_bits = {name for name, _, _ in PURCHASED_PART_BITS}
        for cat_title, part_keys in PURCHASED_PART_GROUPS:
            valid_keys = [k for k in part_keys if k in known_bits]
            outer_grid.addWidget(self._build_part_category_box(cat_title, valid_keys))

        self._advanced_group = self._build_advanced_bits_box(known_bits)
        outer_grid.addWidget(self._advanced_group)
        outer_grid.addStretch(1)

        scroll.setWidget(grid_host)
        root.addWidget(scroll, 1)
        return widget

    def _build_equipped_advanced_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        host.setObjectName("scrollHost")
        root = QVBoxLayout(host)
        root.setSpacing(10)

        # 27 equipped part uint16 IDs
        self._eq_group = QGroupBox("Equipped Part IDs (27 × uint16)")
        eq_grid = QGridLayout(self._eq_group)
        eq_grid.setHorizontalSpacing(10)
        eq_grid.setVerticalSpacing(5)
        self.equipped_spins: dict[str, QSpinBox] = {}
        for idx, field_name in enumerate(EQUIPPED_PART_FIELDS):
            sp = _spin(0, 65535)
            sp.valueChanged.connect(self._apply_current_car_and_dirty)
            self.equipped_spins[field_name] = sp
            r, c = divmod(idx, 2)
            lbl = QLabel(field_name.replace("_", " ").title() + ":")
            lbl.setObjectName("mutedLabel")
            eq_grid.addWidget(lbl, r, c * 2)
            eq_grid.addWidget(sp, r, c * 2 + 1)
        eq_grid.setColumnStretch(1, 1)
        eq_grid.setColumnStretch(3, 1)
        root.addWidget(self._eq_group)

        # LSD + Spring Frequency + Dampers
        self._adv_tuning_group = QGroupBox("LSD, Spring Frequency && Dampers")
        adv_grid = QGridLayout(self._adv_tuning_group)
        adv_grid.setHorizontalSpacing(10)
        adv_grid.setVerticalSpacing(5)
        self.adv_byte_spins: dict[str, QSpinBox] = {}
        adv_fields = (
            ("lsd_initial_front", "LSD Init F"),
            ("lsd_initial_rear", "LSD Init R"),
            ("lsd_accel_front", "LSD Accel F"),
            ("lsd_accel_rear", "LSD Accel R"),
            ("lsd_decel_front", "LSD Decel F"),
            ("lsd_decel_rear", "LSD Decel R"),
            ("spring_frequency_front", "Spring Freq F"),
            ("spring_frequency_rear", "Spring Freq R"),
            ("damper_bound_front_1", "Bound F1"),
            ("damper_bound_front_2", "Bound F2"),
            ("damper_rebound_front_1", "Rebound F1"),
            ("damper_rebound_front_2", "Rebound F2"),
            ("damper_bound_rear_1", "Bound R1"),
            ("damper_bound_rear_2", "Bound R2"),
            ("damper_rebound_rear_1", "Rebound R1"),
            ("damper_rebound_rear_2", "Rebound R2"),
        )
        for idx, (attr, label) in enumerate(adv_fields):
            sp = _spin(0, 255)
            sp.valueChanged.connect(self._apply_current_car_and_dirty)
            self.adv_byte_spins[attr] = sp
            r, c = divmod(idx, 2)
            adv_grid.addWidget(QLabel(label + ":"), r, c * 2)
            adv_grid.addWidget(sp, r, c * 2 + 1)
        root.addWidget(self._adv_tuning_group)

        # Turbo boost, engine sound, manufacturer, aspiration
        self._meta_tuning_group = QGroupBox("Turbo Boost, Engine Sound && Aspiration")
        m_form = QFormLayout(self._meta_tuning_group)
        self.turbo1_hex_edit = QLineEdit()
        self.turbo1_hex_edit.setPlaceholderText("0x00000000")
        self.turbo2_spin = _spin(0, 65535)
        self.eng_sound_id_spin = _spin(0, 65535)
        self.eng_sound_var_spin = _spin(0, 255)
        self.mfr_spin = _spin(0, 255)
        self.aspiration_combo = QComboBox()
        self.aspiration_combo.addItem("Non-Turbo (0xC0)", int(AspirationType.NON_TURBO))
        self.aspiration_combo.addItem("Turbo (0xC2)", int(AspirationType.TURBO))
        self.turbo1_hex_edit.editingFinished.connect(self._apply_current_car_and_dirty)
        for sp in (self.turbo2_spin, self.eng_sound_id_spin, self.eng_sound_var_spin, self.mfr_spin):
            sp.valueChanged.connect(self._apply_current_car_and_dirty)
        self.aspiration_combo.currentIndexChanged.connect(self._apply_current_car_and_dirty)
        m_form.addRow("Turbo Boost 1 (uint32 hex):", self.turbo1_hex_edit)
        m_form.addRow("Turbo Boost 2 (uint16):", self.turbo2_spin)
        m_form.addRow("Engine Sound ID:", self.eng_sound_id_spin)
        m_form.addRow("Engine Sound Variant:", self.eng_sound_var_spin)
        m_form.addRow("Manufacturer ID:", self.mfr_spin)
        m_form.addRow("Aspiration:", self.aspiration_combo)
        root.addWidget(self._meta_tuning_group)
        root.addStretch(1)

        scroll.setWidget(host)
        return scroll

    def _selected_rows(self) -> list[int]:
        rows = sorted({idx.row() for idx in self.car_list.selectedIndexes()})
        if rows:
            return [r for r in rows if 0 <= r < len(self._cars)]
        if 0 <= self._current_index < len(self._cars):
            return [self._current_index]
        return []

    def _batch_wash_selected(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        changed = False
        for r in rows:
            if self._cars[r].dirtiness != 0:
                self._cars[r].dirtiness = 0
                changed = True
        if self._current_index in rows:
            self._loading_car = True
            try:
                self.dirtiness_spin.setValue(0)
            finally:
                self._loading_car = False
        if changed:
            self._on_dirty()

    def _batch_unlock_tires_selected(self) -> None:
        rows = self._selected_rows()
        tire_keys = self._group_checks.get("Tires", [])
        if not rows or not tire_keys:
            return
        for r in rows:
            for k in tire_keys:
                self._cars[r].purchased_parts.flags[k] = True
        if self._current_index in rows:
            self._load_car_fields(self._cars[self._current_index])
        self._on_dirty()

    def _batch_export_selected(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        if 0 <= self._current_index < len(self._cars):
            self._commit_fields_to_car(self._cars[self._current_index])
        folder = QFileDialog.getExistingDirectory(self, "Select Output Folder for .gt2car Files")
        if not folder:
            return
        out_dir = Path(folder)
        for r in rows:
            car = self._cars[r]
            safe_id = car.car_id or "car"
            atomic_write_bytes(out_dir / f"{r:02d}_{safe_id}.gt2car", car.to_bytes(), create_backup=False)
        QMessageBox.information(self, "Exported", f"Exported {len(rows)} car(s) to:\n{out_dir}")

    def _batch_send_to_stockyard(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        if 0 <= self._current_index < len(self._cars):
            self._commit_fields_to_car(self._cars[self._current_index])
        for r in rows:
            car = self._cars[r]
            lbl = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
            self._stockyard.add_gt2_car(car, label=lbl, tags="batch")
        QMessageBox.information(self, "Saved to Stockyard", f"Stored {len(rows)} car(s) in Stockyard.")

    def _batch_delete_selected(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        reply = QMessageBox.warning(
            self,
            "Delete Selected Cars",
            f"Remove {len(rows)} selected car(s) from the garage?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        for r in sorted(rows, reverse=True):
            self._cars.pop(r)
        self._refresh_list(select_row=min(rows[0], len(self._cars) - 1) if self._cars else None)
        self._on_dirty()

    def _toggle_advanced_parts(self, visible: bool) -> None:
        self._advanced_group.setVisible(visible)

    def _set_group_parts(self, keys: list[str], checked: bool) -> None:
        if self._current_index < 0:
            return
        self._loading_car = True
        try:
            for k in keys:
                cb = self._part_checks.get(k)
                if cb is not None and cb.isEnabled():
                    cb.setChecked(checked)
        finally:
            self._loading_car = False
        self._apply_current_car_and_dirty()

    def apply_compatibility_mask(self, allowed: set[str] | None) -> None:
        """Apply optional verified per-car part compatibility mask (None = unknown/all enabled)."""
        self._allowed_parts_mask = allowed
        self._refresh_part_enablement()

    def _refresh_part_enablement(self) -> None:
        override = self.hybrid_unlock_check.isChecked()
        mask = self._allowed_parts_mask
        locked_count = 0
        for part_name, cb in self._part_checks.items():
            if part_name in _ADVANCED_PART_KEYS:
                cb.setEnabled(True)
                continue
            allowed = True if (override or mask is None) else (part_name in mask)
            cb.setEnabled(allowed)
            if not allowed:
                locked_count += 1
                cb.setToolTip("Not compatible with this vehicle (check 'Hybrid / Unlock All Parts' to override).")
            else:
                cb.setToolTip("")
        if mask is None:
            self._compat_info_label.setText(
                "Segmented by GT2 Tune Shop category. Per-car part grey-out activates automatically "
                "when a verified GT2.VOL compatibility mask is loaded in the active profile."
            )
        elif override:
            self._compat_info_label.setText(
                "Hybrid override active: all 49 Tune Shop parts unlocked for editing."
            )
        else:
            self._compat_info_label.setText(
                f"Per-car compatibility mask active: {locked_count} incompatible part(s) greyed out."
            )

    def _set_detail_enabled(self, enabled: bool) -> None:
        self.detail_tabs.setEnabled(enabled)
        has_room = len(self._cars) < MAX_GARAGE_CARS
        self.up_btn.setEnabled(enabled and self._current_index > 0)
        self.down_btn.setEnabled(enabled and 0 <= self._current_index < len(self._cars) - 1)
        self.dup_btn.setEnabled(enabled and has_room)
        self.del_btn.setEnabled(enabled)
        self.export_btn.setEnabled(enabled)
        self.to_stockyard_btn.setEnabled(enabled)
        self.hybrid_btn.setEnabled(enabled)
        self.wash_car_btn.setEnabled(enabled)
        self.wash_all_btn.setEnabled(bool(self._cars))
        self.export_csv_btn.setEnabled(bool(self._cars))
        self.batch_btn.setEnabled(bool(self._cars))
        self.sort_btn.setEnabled(len(self._cars) > 1)
        self.import_btn.setEnabled(has_room)

    def _set_all_parts(self, checked: bool) -> None:
        if self._current_index < 0:
            return
        self._loading_car = True
        try:
            for part_name, cb in self._part_checks.items():
                if part_name in _ADVANCED_PART_KEYS:
                    continue
                if cb.isEnabled():
                    cb.setChecked(checked)
        finally:
            self._loading_car = False
        self._apply_current_car_and_dirty()

    def _car_label(self, index: int, car: GarageCar) -> str:
        name = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
        tags = ""
        if not car.car_id or car.car_id.startswith("0x") or car.body_id.startswith("0x"):
            tags += " [GHOST]"
        if car.racing_modified:
            tags += " [RM]"
        return f"#{index:02d}  {name}  ·  {car.displayed_power} HP{tags}"

    def _populate_filter_combo(self) -> None:
        current = self.filter_combo.currentData() if self.filter_combo.count() else "all"
        self.filter_combo.blockSignals(True)
        try:
            self.filter_combo.clear()
            for label, key in (
                (tr("garage_filter_all", self._lang), "all"),
                ("FR", "FR"),
                ("FF", "FF"),
                ("4WD", "4WD"),
                ("MR", "MR"),
                ("RR", "RR"),
                (tr("garage_filter_rm", self._lang), "rm"),
                (tr("garage_filter_dirty", self._lang), "dirty"),
                (tr("garage_filter_ghost", self._lang), "ghost"),
            ):
                self.filter_combo.addItem(label, key)
            pos = self.filter_combo.findData(current)
            self.filter_combo.setCurrentIndex(pos if pos >= 0 else 0)
        finally:
            self.filter_combo.blockSignals(False)

    def _populate_sort_combo(self) -> None:
        current = self.sort_combo.currentData() if self.sort_combo.count() else "id"
        self.sort_combo.blockSignals(True)
        try:
            self.sort_combo.clear()
            for label, key in (
                (tr("garage_sort_id", self._lang), "id"),
                (tr("garage_sort_hp", self._lang), "hp"),
                (tr("garage_sort_pwr", self._lang), "pwr"),
                (tr("garage_sort_weight", self._lang), "weight"),
                (tr("garage_sort_value", self._lang), "value"),
                (tr("garage_sort_mfr", self._lang), "mfr"),
                (tr("garage_sort_color", self._lang), "colour"),
            ):
                self.sort_combo.addItem(label, key)
            pos = self.sort_combo.findData(current)
            self.sort_combo.setCurrentIndex(pos if pos >= 0 else 0)
        finally:
            self.sort_combo.blockSignals(False)

    def _car_matches_filter(self, car: GarageCar, mode: str) -> bool:
        if mode == "all":
            return True
        if mode in ("FR", "FF", "4WD", "MR", "RR"):
            return car.drivetrain_label == mode
        if mode == "rm":
            return car.racing_modified
        if mode == "dirty":
            return car.dirtiness > 0
        if mode == "ghost":
            return (not car.car_id) or car.car_id.startswith("0x") or car.body_id.startswith("0x")
        return True

    def _filter_car_list(self, _query: str = "") -> None:
        needle = self.search_edit.text().strip().lower()
        mode = str(self.filter_combo.currentData() or "all")
        for row in range(self.car_list.count()):
            item = self.car_list.item(row)
            if item is None:
                continue
            text_ok = (not needle) or (needle in item.text().lower())
            mode_ok = row < len(self._cars) and self._car_matches_filter(self._cars[row], mode)
            item.setHidden(not (text_ok and mode_ok))

    def set_theme(self, theme: str) -> None:
        self.gear_chart.set_theme(theme)

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self.count_label.setText(f"{tr('garage_label', lang)}: {len(self._cars)} / {MAX_GARAGE_CARS}")
        self.search_edit.setPlaceholderText(tr("garage_placeholder", lang))
        self._populate_filter_combo()
        self._populate_sort_combo()
        self.up_btn.setText(tr("garage_up", lang))
        self.down_btn.setText(tr("garage_down", lang))
        self.dup_btn.setText(tr("garage_dup", lang))
        self.del_btn.setText(tr("garage_del", lang))
        self.sort_btn.setText(tr("garage_apply_sort", lang))
        self.import_btn.setText(tr("garage_import", lang))
        self.export_btn.setText(tr("garage_export", lang))
        self.to_stockyard_btn.setText(tr("garage_send_stock", lang))
        self.open_stockyard_btn.setText(tr("garage_open_stock", lang))
        self.wash_car_btn.setText(tr("garage_wash_car", lang))
        self.wash_all_btn.setText(tr("garage_wash_all", lang))
        self.export_csv_btn.setText(tr("garage_export_csv", lang))
        self.brake_default_btn.setText(tr("garage_brake_default", lang))
        self.assists_min_btn.setText(tr("garage_assists_min", lang))
        self.unlock_tires_btn.setText(tr("garage_all_tires", lang))
        self.hybrid_btn.setText(tr("garage_hybrid_cta", lang))
        self.detail_tabs.setTabText(0, tr("garage_tab_id", lang))
        self.detail_tabs.setTabText(1, tr("garage_tab_setup", lang))
        self.detail_tabs.setTabText(2, tr("garage_tab_parts", lang))
        self.detail_tabs.setTabText(3, tr("garage_tab_adv", lang))
        self.batch_btn.setText(tr("garage_batch", lang))
        self._eq_group.setTitle(tr("grp_equipped_ids", lang))
        self._adv_tuning_group.setTitle(tr("grp_lsd_dampers", lang))
        self._meta_tuning_group.setTitle(tr("grp_turbo_sound", lang))
        self._parts_unlock_btn.setText(tr("parts_check_all", lang))
        self._parts_clear_btn.setText(tr("parts_clear_all", lang))
        self.hybrid_unlock_check.setText(tr("parts_hybrid_unlock", lang))
        self.show_unused_check.setText(tr("parts_show_unused", lang))
        cat_keys = {
            "Muffler && Exhaust": "parts_cat_muffler",
            "Brakes": "parts_cat_brakes",
            "Engine": "parts_cat_engine",
            "Drivetrain": "parts_cat_drivetrain",
            "Turbo && Intercooler": "parts_cat_turbo",
            "Suspension && Body": "parts_cat_susp",
            "Tires": "parts_cat_tires",
            "Assists (Electronics)": "parts_cat_assists",
        }
        for orig_title, box in self._part_group_boxes.items():
            box.setTitle(tr(cat_keys[orig_title], lang))
        for b_all, b_clr in self._part_group_btns:
            b_all.setText(tr("parts_all", lang))
            b_clr.setText(tr("parts_clear", lang))
        if not self._cars:
            self._summary_label.setText(tr("garage_empty", lang))

    def _wash_current_car(self) -> None:
        if not (0 <= self._current_index < len(self._cars)):
            return
        self.dirtiness_spin.setValue(0)

    def _wash_all_cars(self) -> None:
        if not self._cars:
            return
        changed = False
        for car in self._cars:
            if car.dirtiness != 0:
                car.dirtiness = 0
                changed = True
        if 0 <= self._current_index < len(self._cars):
            self._loading_car = True
            try:
                self.dirtiness_spin.setValue(0)
            finally:
                self._loading_car = False
        if changed:
            self._on_dirty()

    def _apply_default_brakes(self) -> None:
        if not (0 <= self._current_index < len(self._cars)):
            return
        self._loading_car = True
        try:
            self.byte_setup_spins["brake_level_front"].setValue(12)
            self.byte_setup_spins["brake_level_rear"].setValue(12)
        finally:
            self._loading_car = False
        self._apply_current_car_and_dirty()

    def _apply_min_assists(self) -> None:
        if not (0 <= self._current_index < len(self._cars)):
            return
        self._loading_car = True
        try:
            self.byte_setup_spins["asc_level"].setValue(1)
            self.byte_setup_spins["tcs_level"].setValue(1)
        finally:
            self._loading_car = False
        self._apply_current_car_and_dirty()

    def _csv_row_for_car(self, idx: int, car: GarageCar) -> list[object]:
        name = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
        pwr = f"{car.weight_kg / car.displayed_power:.2f}" if (car.displayed_power > 0 and car.weight_kg > 0) else ""
        owned = sum(1 for k, v in car.purchased_parts.flags.items() if v and k not in _ADVANCED_PART_KEYS)
        return [
            idx,
            name,
            car.car_id,
            car.body_id,
            car.drivetrain_label,
            car.weight_kg,
            car.displayed_power,
            car.displayed_torque,
            pwr,
            car.car_value,
            "Yes" if car.racing_modified else "No",
            car.dirtiness,
            f"{owned}/49",
        ]

    def _export_garage_csv(self) -> None:
        if not self._cars:
            return
        if 0 <= self._current_index < len(self._cars):
            self._commit_fields_to_car(self._cars[self._current_index])
        path, _ = QFileDialog.getSaveFileName(
            self, "Export GT2 Garage Summary", "gt2_garage.csv", "CSV Spreadsheet (*.csv)"
        )
        if not path:
            return
        out = Path(path)
        buf = io.StringIO(newline="")
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Slot", "Car Name", "Car Code", "Body Code", "Drivetrain", "Weight (kg)",
                "HP", "Torque", "PWR (kg/HP)", "Value (Cr)", "RM", "Dirtiness", "Parts Owned",
            ]
        )
        for idx, car in enumerate(self._cars):
            writer.writerow(self._csv_row_for_car(idx, car))
        atomic_write_bytes(out, buf.getvalue().encode("utf-8-sig"), create_backup=False)
        QMessageBox.information(self, "Exported", f"Exported {len(self._cars)} cars to:\n{out}")

    def _refresh_list(self, select_row: int | None = None) -> None:
        self.car_list.blockSignals(True)
        try:
            self.car_list.clear()
            for idx, car in enumerate(self._cars):
                self.car_list.addItem(self._car_label(idx, car))
            self.count_label.setText(f"Garage: {len(self._cars)} / {MAX_GARAGE_CARS}")
            if self._cars:
                row = 0 if select_row is None else max(0, min(select_row, len(self._cars) - 1))
                self.car_list.setCurrentRow(row)
                self._current_index = row
            else:
                self._current_index = -1
        finally:
            self.car_list.blockSignals(False)

        if self._current_index >= 0:
            self._load_car_fields(self._cars[self._current_index])
            self._set_detail_enabled(True)
        else:
            self._summary_label.setText("No cars in garage.")
            self._set_detail_enabled(False)

    def load(self, save: SaveData, profile: SaveProfile | None) -> None:
        self._cars = [copy.deepcopy(c) for c in save.cars]
        self._profile = profile
        self._refresh_list(select_row=0 if self._cars else None)

    def update_profile(self, profile: SaveProfile) -> None:
        self._profile = profile
        self._refresh_list(select_row=self._current_index if self._current_index >= 0 else None)

    def _parse_turbo_boost_hex(self) -> int | None:
        raw = self.turbo1_hex_edit.text().strip()
        if not raw:
            return None
        val = int(raw, 0)
        if not (0 <= val <= 0xFFFFFFFF):
            raise ValueError("Turbo Boost 1 must be a valid uint32 hex value (0x00000000..0xFFFFFFFF).")
        return val

    def try_commit_silent(self) -> list[GarageCar] | None:
        """Silently validate and commit current car edits without modal dialogs."""
        if 0 <= self._current_index < len(self._cars):
            try:
                encode_car_id(self.car_id_edit.text().strip())
                encode_car_id(self.body_id_edit.text().strip())
                encode_wheel_hash(self.wheel_edit.text().strip())
                self._parse_turbo_boost_hex()
            except ValueError:
                return None
            if not self._commit_fields_to_car(self._cars[self._current_index]):
                return None
        return [copy.deepcopy(c) for c in self._cars]

    def apply_to(self, save: SaveData) -> bool:
        if (
            self._current_index >= 0
            and not self._commit_fields_to_car(self._cars[self._current_index])
        ):
            return False
        save.cars = [copy.deepcopy(c) for c in self._cars]
        return True

    def _on_row_changed(self, row: int) -> None:
        if 0 <= self._current_index < len(self._cars) and not self._loading_car:
            self._commit_fields_to_car(self._cars[self._current_index])
        self._current_index = row
        if 0 <= row < len(self._cars):
            self._load_car_fields(self._cars[row])
            self._set_detail_enabled(True)
        else:
            self._set_detail_enabled(False)

    def _update_summary_bar(self, car: GarageCar) -> None:
        name = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
        owned = sum(
            1
            for k, v in car.purchased_parts.flags.items()
            if v and k not in _ADVANCED_PART_KEYS
        )
        rm = " · [RM]" if car.racing_modified else ""
        pwr = (
            f" · {car.weight_kg / car.displayed_power:.2f} kg/HP"
            if (car.displayed_power > 0 and car.weight_kg > 0)
            else ""
        )
        self._summary_label.setText(
            f"{name}\n{car.displayed_power:,} HP · {car.drivetrain_label} · "
            f"{car.weight_kg:,} kg{pwr} · {car.car_value:,} Cr · {owned}/49 parts{rm}"
        )

    def _load_car_fields(self, car: GarageCar) -> None:
        self._loading_car = True
        try:
            self.car_id_edit.setText(car.car_id)
            self.body_id_edit.setText(car.body_id)
            self.colour_spin.setValue(car.colour)
            self.wheel_edit.setText(car.wheel_code)
            self.value_spin.setValue(min(car.car_value, self.value_spin.maximum()))
            self.power_mult_spin.setValue(car.power_multiplier)
            self.disp_power_spin.setValue(car.displayed_power)
            self.disp_torque_spin.setValue(car.displayed_torque)
            dt_pos = self.drivetrain_combo.findData(car.drivetrain_code)
            self.drivetrain_combo.setCurrentIndex(dt_pos if dt_pos >= 0 else 0)
            self.disp_weight_spin.setValue(car.weight_kg)
            self.raw_weight_label.setText(f"0x{car.displayed_weight:04X}")
            self.dirtiness_spin.setValue(car.dirtiness)
            self.cvt_check.setChecked(car.has_cvt_behaviour)
            self.rm_check.setChecked(car.racing_modified)

            for attr, sp in self.gear_spins.items():
                sp.setValue(getattr(car, attr))
            self.final_drive_spin.setValue(car.final_drive_ratio)
            self.auto_gear_spin.setValue(car.gear_auto_setting)
            self.torque_split_spin.setValue(car.torque_split)
            self._update_gear_chart(car)

            for attr, sp in self.byte_setup_spins.items():
                sp.setValue(getattr(car, attr))

            for part_name, cb in self._part_checks.items():
                cb.setChecked(car.purchased_parts.flags.get(part_name, False))
            for field_name, sp in self.equipped_spins.items():
                sp.setValue(int(car.equipped_parts.get(field_name, 0)))
            for attr, sp in self.adv_byte_spins.items():
                sp.setValue(int(getattr(car, attr)))
            self.turbo1_hex_edit.setText(f"0x{car.turbo_boost_1:08X}")
            self.turbo2_spin.setValue(int(car.turbo_boost_2))
            self.eng_sound_id_spin.setValue(int(car.engine_sound_id))
            self.eng_sound_var_spin.setValue(int(car.engine_sound_variant))
            self.mfr_spin.setValue(int(car.manufacturer))
            asp_pos = self.aspiration_combo.findData(int(car.aspiration))
            if asp_pos < 0:
                self.aspiration_combo.addItem(f"Raw (0x{car.aspiration:02X})", int(car.aspiration))
                asp_pos = self.aspiration_combo.count() - 1
            self.aspiration_combo.setCurrentIndex(asp_pos)
            mask = self._profile.get_allowed_parts(car.car_id) if self._profile else None
            self.apply_compatibility_mask(mask)
            self._update_summary_bar(car)
        finally:
            self._loading_car = False

    def _validate_text_fields(self) -> tuple[str, str, str, int | None] | None:
        try:
            new_car_id = self.car_id_edit.text().strip()
            encode_car_id(new_car_id)
            new_body_id = self.body_id_edit.text().strip()
            encode_car_id(new_body_id)
            new_wheel = self.wheel_edit.text().strip()
            encode_wheel_hash(new_wheel)
            turbo1 = self._parse_turbo_boost_hex()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Car Field", str(exc))
            return None
        return new_car_id, new_body_id, new_wheel, turbo1

    def _commit_tuning_and_parts(self, car: GarageCar, turbo1: int | None) -> None:
        for attr, sp in self.gear_spins.items():
            setattr(car, attr, sp.value())
        car.final_drive_ratio = self.final_drive_spin.value()
        car.gear_auto_setting = self.auto_gear_spin.value()
        car.torque_split = self.torque_split_spin.value()

        for attr, sp in self.byte_setup_spins.items():
            setattr(car, attr, sp.value())
        for part_name, cb in self._part_checks.items():
            car.purchased_parts.flags[part_name] = cb.isChecked()
        for field_name, sp in self.equipped_spins.items():
            car.equipped_parts[field_name] = sp.value()
        for attr, sp in self.adv_byte_spins.items():
            setattr(car, attr, sp.value())
        if turbo1 is not None:
            car.turbo_boost_1 = turbo1
        car.turbo_boost_2 = self.turbo2_spin.value()
        car.engine_sound_id = self.eng_sound_id_spin.value()
        car.engine_sound_variant = self.eng_sound_var_spin.value()
        car.manufacturer = self.mfr_spin.value()
        car.aspiration = int(self.aspiration_combo.currentData() or AspirationType.NON_TURBO)

    def _commit_fields_to_car(self, car: GarageCar) -> bool:
        validated = self._validate_text_fields()
        if validated is None:
            return False
        new_car_id, new_body_id, new_wheel, turbo1 = validated
        car.car_id = new_car_id
        car.body_id = new_body_id
        car.wheel_code = new_wheel
        car.colour = self.colour_spin.value()
        car.car_value = self.value_spin.value()
        car.power_multiplier = self.power_mult_spin.value()
        car.displayed_power = self.disp_power_spin.value()
        car.displayed_torque = self.disp_torque_spin.value()
        dt_code = int(self.drivetrain_combo.currentData() or 0)
        car.set_weight_and_drivetrain(self.disp_weight_spin.value(), dt_code)
        self.raw_weight_label.setText(f"0x{car.displayed_weight:04X}")
        car.dirtiness = self.dirtiness_spin.value()
        car.has_cvt_behaviour = self.cvt_check.isChecked()
        car.racing_modified = self.rm_check.isChecked()
        self._commit_tuning_and_parts(car, turbo1)
        return True

    def _update_gear_chart(self, car: GarageCar) -> None:
        self.gear_chart.set_ratios(
            [
                ("R", abs(car.gear_reverse)),
                ("1st", abs(car.gear_1)),
                ("2nd", abs(car.gear_2)),
                ("3rd", abs(car.gear_3)),
                ("4th", abs(car.gear_4)),
                ("5th", abs(car.gear_5)),
                ("6th", abs(car.gear_6)),
                ("7th", abs(car.gear_7)),
            ]
        )

    def _apply_current_car_and_dirty(self) -> None:
        if self._loading_car or not (0 <= self._current_index < len(self._cars)):
            return
        car = self._cars[self._current_index]
        if self._commit_fields_to_car(car):
            self._update_gear_chart(car)
            self._update_summary_bar(car)
            item = self.car_list.item(self._current_index)
            if item is not None:
                item.setText(self._car_label(self._current_index, car))
            self._on_dirty()

    def _duplicate_car(self) -> None:
        if not (0 <= self._current_index < len(self._cars)):
            return
        if len(self._cars) >= MAX_GARAGE_CARS:
            QMessageBox.information(self, "Garage Full", f"Maximum {MAX_GARAGE_CARS} cars reached.")
            return
        self._cars.append(copy.deepcopy(self._cars[self._current_index]))
        self._refresh_list(select_row=len(self._cars) - 1)
        self._on_dirty()

    def _delete_car(self) -> None:
        if not (0 <= self._current_index < len(self._cars)):
            return
        self._cars.pop(self._current_index)
        self._refresh_list(select_row=self._current_index)
        self._on_dirty()

    def _move_car(self, delta: int) -> None:
        idx = self._current_index
        target = idx + delta
        if not (0 <= idx < len(self._cars) and 0 <= target < len(self._cars)):
            return
        if not self._commit_fields_to_car(self._cars[idx]):
            return
        self._cars[idx], self._cars[target] = self._cars[target], self._cars[idx]
        self._refresh_list(select_row=target)
        self._on_dirty()

    def _sort_key_for(self, key: str) -> Callable[[GarageCar], object]:
        def id_key(c: GarageCar) -> str:
            return self._profile.get_car_display_name(c.car_id).lower() if self._profile else c.car_id.lower()

        def pwr_key(c: GarageCar) -> tuple[float, str]:
            pwr = (c.weight_kg / c.displayed_power) if (c.displayed_power > 0 and c.weight_kg > 0) else 9999.0
            return (pwr, c.car_id)

        keys: dict[str, Callable[[GarageCar], object]] = {
            "id": id_key,
            "hp": lambda c: (-c.displayed_power, c.car_id),
            "pwr": pwr_key,
            "weight": lambda c: (c.weight_kg, c.car_id),
            "value": lambda c: (-c.car_value, c.car_id),
            "mfr": lambda c: (c.manufacturer, c.car_id),
            "colour": lambda c: (c.colour, c.car_id),
        }
        return keys.get(key, id_key)

    def _sort_cars(self) -> None:
        if len(self._cars) < 2:
            return
        if 0 <= self._current_index < len(self._cars) and not self._commit_fields_to_car(
            self._cars[self._current_index]
        ):
            return
        self._cars.sort(key=self._sort_key_for(str(self.sort_combo.currentData() or "id")))
        self._refresh_list(select_row=0)
        self._on_dirty()

    def _send_to_stockyard(self) -> None:
        if not (0 <= self._current_index < len(self._cars)):
            return
        car = self._cars[self._current_index]
        if not self._commit_fields_to_car(car):
            return
        default_lbl = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
        label, ok = QInputDialog.getText(
            self, "Send Car to Stockyard", "Display label:", text=default_lbl
        )
        if not ok:
            return
        tags, ok_tags = QInputDialog.getText(
            self, "Stockyard Tags (Optional)", "Comma-separated tags (e.g. rally, drift, prize):"
        )
        if not ok_tags:
            tags = ""
        self._stockyard.add_gt2_car(car, label=label, tags=tags)
        QMessageBox.information(self, "Saved to Stockyard", f"Stored '{label or car.car_id}' in Stockyard.")

    def open_hybrid_studio(self) -> None:
        if not (0 <= self._current_index < len(self._cars)):
            QMessageBox.information(self, "No Car Selected", "Select a garage car first.")
            return
        car = self._cars[self._current_index]
        if not self._commit_fields_to_car(car):
            return
        dlg = HybridStudioDialog(car, self._cars, self._profile, self._stockyard, self)
        if dlg.exec() and dlg.result_car is not None:
            self._cars[self._current_index] = dlg.result_car
            self._refresh_list(select_row=self._current_index)
            self._on_dirty()

    def open_stockyard_dialog(self) -> None:
        dlg = StockyardDialog(self._stockyard, self)
        if dlg.exec() and dlg.selected_car is not None:
            if len(self._cars) >= MAX_GARAGE_CARS:
                QMessageBox.information(
                    self, "Garage Full", f"Maximum {MAX_GARAGE_CARS} cars reached. Delete one first."
                )
                return
            self._cars.append(dlg.selected_car)
            self._refresh_list(select_row=len(self._cars) - 1)
            self._on_dirty()

    def _export_car(self) -> None:
        if not (0 <= self._current_index < len(self._cars)):
            return
        car = self._cars[self._current_index]
        if not self._commit_fields_to_car(car):
            return
        default_name = f"{car.car_id or 'car'}.gt2car"
        path, selected = QFileDialog.getSaveFileName(
            self,
            "Export Car",
            default_name,
            "GT2 Car Binary (*.gt2car);;Shareable Build Card (*.json);;All Files (*)",
        )
        if not path:
            return
        out = Path(path)
        if out.suffix.lower() == ".json" or "json" in selected.lower():
            lbl = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
            export_car_build_card_json(car, out, label=lbl)
        else:
            out.write_bytes(car.to_bytes())

    def _import_car(self) -> None:
        if len(self._cars) >= MAX_GARAGE_CARS:
            QMessageBox.information(self, "Garage Full", f"Maximum {MAX_GARAGE_CARS} cars reached.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Car",
            "",
            "GT2 Cars (*.gt2car *.json);;GT2 Car Binary (*.gt2car);;Shareable Build Card (*.json);;All Files (*)",
        )
        if not path:
            return
        in_path = Path(path)
        if in_path.suffix.lower() == ".json":
            try:
                car, _, _, _ = import_car_build_card_json(in_path)
            except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
                logging.getLogger(__name__).warning("Build card import failed: %s", exc)
                QMessageBox.warning(self, "Invalid Build Card", str(exc))
                return
            self._cars.append(car)
            self._refresh_list(select_row=len(self._cars) - 1)
            self._on_dirty()
            return
        raw = in_path.read_bytes()
        if len(raw) == 0 or len(raw) % GARAGE_CAR_SIZE != 0:
            QMessageBox.warning(
                self,
                "Invalid File",
                f"Expected a multiple of {GARAGE_CAR_SIZE} bytes, got {len(raw)} bytes.",
            )
            return
        count = min(len(raw) // GARAGE_CAR_SIZE, MAX_GARAGE_CARS - len(self._cars))
        for i in range(count):
            chunk = raw[i * GARAGE_CAR_SIZE : (i + 1) * GARAGE_CAR_SIZE]
            self._cars.append(GarageCar.from_bytes(chunk))
        self._refresh_list(select_row=len(self._cars) - 1)
        self._on_dirty()

    def add_car(self, car: GarageCar) -> bool:
        """Append a car into the garage (e.g. from Compare & Transfer). Returns False if full."""
        if len(self._cars) >= MAX_GARAGE_CARS:
            QMessageBox.information(
                self, "Garage Full", f"Maximum {MAX_GARAGE_CARS} cars reached. Delete one first."
            )
            return False
        self._cars.append(copy.deepcopy(car))
        self._refresh_list(select_row=len(self._cars) - 1)
        self._on_dirty()
        return True

    def car_search_entries(self) -> list[tuple[int, str]]:
        """Return (index, display label) tuples for the Command Palette."""
        entries: list[tuple[int, str]] = []
        for idx, car in enumerate(self._cars):
            name = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
            entries.append((idx, f"#{idx:02d} {name} ({car.displayed_power} HP · {car.drivetrain_label})"))
        return entries

    def select_car(self, index: int) -> None:
        """Select a garage car row by index, clearing filters if needed so it is visible."""
        if 0 <= index < self.car_list.count():
            item = self.car_list.item(index)
            if item is not None and item.isHidden():
                self.search_edit.clear()
                self.filter_combo.setCurrentIndex(0)
            self.car_list.setCurrentRow(index)
