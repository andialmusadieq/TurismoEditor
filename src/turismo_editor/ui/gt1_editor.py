"""Modern Gran Turismo 1 (PS1) editor with KPI cards, search, chassis/damper setup, and medal pills."""

from __future__ import annotations

import copy
import csv
import io
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressBar,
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
from turismo_editor.games.base import DetectedSave
from turismo_editor.games.gt1.models import (
    GT1_LICENSE_CLASSES,
    GT1_MAX_CREDITS,
    GT1_MAX_GARAGE_CARS,
    GT1_PART_FIELDS,
    GT1_TESTS_PER_LICENSE,
    GT1GarageCar,
    GT1LicenseResult,
    GT1SaveData,
)
from turismo_editor.ui.licenses_tab import MedalPicker
from turismo_editor.ui.widgets import GearChartWidget, StatCard

GT1_MEDAL_BUTTONS: tuple[tuple[str, str, int], ...] = (
    ("—", "none", int(GT1LicenseResult.NONE)),
    ("B", "bronze", int(GT1LicenseResult.BRONZE)),
    ("S", "silver", int(GT1LicenseResult.SILVER)),
    ("G", "gold", int(GT1LicenseResult.GOLD)),
)


def _format_duration(seconds: int) -> str:
    s = max(0, seconds)
    hours, rem = divmod(s, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _spin_u8() -> QSpinBox:
    b = QSpinBox()
    b.setRange(0, 255)
    return b


class GT1EditorWidget(QTabWidget):
    """Modern tabbed editor for Gran Turismo 1 (PS1) saves."""

    def __init__(self, on_dirty: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_dirty = on_dirty
        self._loading = False
        self._lang = "en"
        self._region = "US"
        self._cars: list[GT1GarageCar] = []
        self._prices: list[int] = []
        self._current_car_idx = -1
        self._part_spins: dict[str, QSpinBox] = {}
        self._gear_spins: list[QSpinBox] = []
        self._setup_spins: dict[str, QSpinBox] = {}
        self._license_pickers: dict[str, list[MedalPicker]] = {}

        self._build_career_tab()
        self._build_garage_tab()
        self._build_licenses_tab()
        self.currentChanged.connect(self._on_tab_switched)

    def _emit_dirty(self) -> None:
        if not self._loading:
            self._on_dirty()

    def set_theme(self, theme: str) -> None:
        self.gear_chart.set_theme(theme)
        for card in (self.card_credits, self.card_day, self.card_time, self.card_garage, self.card_golds):
            card.set_theme(theme)

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self.wash_car_btn.setText(tr("gt1_wash_car", lang))
        self.wash_all_btn.setText(tr("gt1_wash_all", lang))
        self.export_csv_btn.setText(tr("gt1_export_csv", lang))
        self._detail_tabs.setTabText(0, tr("gt1_tab_id", lang))
        self._detail_tabs.setTabText(1, tr("gt1_tab_setup", lang))
        self._lic_gold_btn.setText(tr("gt1_lic_all_gold", lang))
        self._lic_pass_btn.setText(tr("gt1_lic_all_bronze", lang))
        self._lic_clear_btn.setText(tr("gt1_lic_clear", lang))

    # ------------------------------------------------------------------
    # Tab 1: Overview & Career (KPI Cards)
    # ------------------------------------------------------------------
    def _build_career_tab(self) -> None:
        outer = QScrollArea()
        outer.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("scrollHost")
        root = QVBoxLayout(page)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(12)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.card_credits = StatCard("Credits", "-", "Stored units", "accent")
        self.card_day = StatCard("In-Game Day", "-", "Simulation day", "blue")
        self.card_time = StatCard("Playtime", "-", "HH:MM:SS", "orange")
        self.card_garage = StatCard("Garage", "-", "of 100 max slots", "amber")
        self.card_golds = StatCard("License Golds", "-", "of 24 tests", "gold")
        for c in (self.card_credits, self.card_day, self.card_time, self.card_garage, self.card_golds):
            kpi_row.addWidget(c, 1)
        root.addLayout(kpi_row)

        dash_group = QGroupBox("Completion Snapshot")
        dash_form = QFormLayout(dash_group)
        self.lic_bar = QProgressBar()
        self.lic_bar.setRange(0, len(GT1_LICENSE_CLASSES) * GT1_TESTS_PER_LICENSE)
        self.lic_bar.setFormat("%v / %m tests passed")
        self.gold_bar = QProgressBar()
        self.gold_bar.setRange(0, len(GT1_LICENSE_CLASSES) * GT1_TESTS_PER_LICENSE)
        self.gold_bar.setFormat("%v / %m gold")
        self.garage_bar = QProgressBar()
        self.garage_bar.setRange(0, GT1_MAX_GARAGE_CARS)
        self.garage_bar.setFormat("%v / %m cars")
        dash_form.addRow("Licenses Passed:", self.lic_bar)
        dash_form.addRow("License Golds:", self.gold_bar)
        dash_form.addRow("Garage Capacity:", self.garage_bar)
        root.addWidget(dash_group)

        edit_group = QGroupBox("Career && Economy")
        edit_form = QFormLayout(edit_group)
        self.credits_spin = QSpinBox()
        self.credits_spin.setRange(0, GT1_MAX_CREDITS)
        self.credits_spin.setSingleStep(10000)
        self.credits_spin.setGroupSeparatorShown(True)
        self.credits_spin.valueChanged.connect(self._update_credit_note)
        self.credits_spin.valueChanged.connect(self._emit_dirty)
        self.credit_note_label = QLabel("")
        self.credit_note_label.setObjectName("secondaryLabel")
        cr_999m = QPushButton("9.99M")
        cr_999m.setToolTip("Set stored credits value to 9,999,999 (on JP discs displays as ¥999,999,900).")
        cr_999m.clicked.connect(lambda: self.credits_spin.setValue(9_999_999))
        cr_row = QHBoxLayout()
        cr_row.addWidget(self.credits_spin, 1)
        cr_row.addWidget(cr_999m)
        cr_row.addWidget(self.credit_note_label)
        edit_form.addRow("Credits (stored):", cr_row)

        self.day_spin = QSpinBox()
        self.day_spin.setRange(0, 2_000_000_000)
        self.day_spin.setGroupSeparatorShown(True)
        self.day_spin.valueChanged.connect(self._on_career_stat_changed)
        edit_form.addRow("In-Game Day:", self.day_spin)

        self.elapsed_spin = QSpinBox()
        self.elapsed_spin.setRange(0, 2_000_000_000)
        self.elapsed_spin.valueChanged.connect(self._on_career_stat_changed)
        self.elapsed_fmt_label = QLabel("00:00:00")
        self.elapsed_fmt_label.setObjectName("monoMuted")
        el_row = QHBoxLayout()
        el_row.addWidget(self.elapsed_spin, 1)
        el_row.addWidget(self.elapsed_fmt_label)
        edit_form.addRow("Playtime (sec):", el_row)

        self.current_car_spin = QSpinBox()
        self.current_car_spin.setRange(-1, GT1_MAX_GARAGE_CARS - 1)
        self.current_car_spin.valueChanged.connect(self._emit_dirty)
        edit_form.addRow("Current Car Index (-1 = none):", self.current_car_spin)
        root.addWidget(edit_group)

        meta_group = QGroupBox("Save Slot Technical Info")
        meta_row = QHBoxLayout(meta_group)
        self.fmt_label = QLabel("-")
        self.serial_label = QLabel("-")
        self.blocks_label = QLabel("-")
        self.edc_label = QLabel("-")
        for title, lbl in (
            ("Container:", self.fmt_label),
            ("Serial:", self.serial_label),
            ("Blocks:", self.blocks_label),
            ("EDC-32:", self.edc_label),
        ):
            t = QLabel(title)
            t.setObjectName("mutedLabel")
            lbl.setObjectName("monoValue")
            meta_row.addWidget(t)
            meta_row.addWidget(lbl)
            meta_row.addSpacing(16)
        meta_row.addStretch(1)
        root.addWidget(meta_group)
        root.addStretch(1)

        outer.setWidget(page)
        self.addTab(outer, "Overview && Career")

    # ------------------------------------------------------------------
    # Tab 2: Garage (Search + Identity + Parts + Gears Chart + Chassis/Damper Setup)
    # ------------------------------------------------------------------
    def _build_garage_tab(self) -> None:
        page = QWidget()
        root = QVBoxLayout(page)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 6, 0)
        self.garage_count_label = QLabel("Cars: 0 / 100")
        self.garage_count_label.setStyleSheet("font-weight: 700; font-size: 13px;")
        left_lay.addWidget(self.garage_count_label)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filter by ID, color, SP...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._filter_car_list)
        left_lay.addWidget(self.search_edit)
        self.car_list = QListWidget()
        self.car_list.currentRowChanged.connect(self._on_car_selected)
        left_lay.addWidget(self.car_list, 1)

        btn_row1 = QHBoxLayout()
        for label, slot in (("Add", self._add_car), ("Duplicate", self._duplicate_car), ("Delete", self._delete_car)):
            b = QPushButton(label)
            b.clicked.connect(slot)
            btn_row1.addWidget(b)
        btn_row2 = QHBoxLayout()
        for label, slot in (
            ("Up", lambda: self._move_car(-1)),
            ("Down", lambda: self._move_car(1)),
            ("Sort ID", self._sort_cars_by_id),
        ):
            b = QPushButton(label)
            b.clicked.connect(slot)
            btn_row2.addWidget(b)
        btn_row3 = QHBoxLayout()
        self.wash_car_btn = QPushButton(tr("gt1_wash_car", self._lang))
        self.wash_car_btn.setToolTip("Reset dirt to 0 on the selected GT1 car.")
        self.wash_car_btn.clicked.connect(self._wash_current_car)
        self.wash_all_btn = QPushButton(tr("gt1_wash_all", self._lang))
        self.wash_all_btn.setToolTip("Reset dirt to 0 for every GT1 car in the garage.")
        self.wash_all_btn.clicked.connect(self._wash_all_cars)
        self.export_csv_btn = QPushButton(tr("gt1_export_csv", self._lang))
        self.export_csv_btn.setToolTip("Export GT1 garage table to UTF-8 CSV.")
        self.export_csv_btn.clicked.connect(self._export_garage_csv)
        for b in (self.wash_car_btn, self.wash_all_btn, self.export_csv_btn):
            btn_row3.addWidget(b)
        left_lay.addLayout(btn_row1)
        left_lay.addLayout(btn_row2)
        left_lay.addLayout(btn_row3)
        splitter.addWidget(left)

        self._detail_tabs = QTabWidget()
        detail_tabs = self._detail_tabs

        # Subtab A: Identity & Parts
        id_scroll = QScrollArea()
        id_scroll.setWidgetResizable(True)
        id_host = QWidget()
        id_host.setObjectName("scrollHost")
        id_lay = QVBoxLayout(id_host)
        id_group = QGroupBox("Car Identity && State (GT1)")
        id_form = QFormLayout(id_group)
        self.car_id_spin = QSpinBox()
        self.car_id_spin.setRange(-1, 4094)
        self.car_color_spin = QSpinBox()
        self.car_color_spin.setRange(0, 15)
        self.car_price_spin = QSpinBox()
        self.car_price_spin.setRange(0, 2_000_000_000)
        self.car_price_spin.setSingleStep(10000)
        self.car_price_spin.setGroupSeparatorShown(True)
        self.car_adj_spin = QSpinBox()
        self.car_adj_spin.setRange(-32768, 32767)
        self.car_dirt_spin = QSpinBox()
        self.car_dirt_spin.setRange(0, 65535)
        self.car_special_spin = _spin_u8()
        self.car_gears_count_spin = _spin_u8()
        self.car_wastegate_spin = _spin_u8()
        for sp in (
            self.car_id_spin,
            self.car_color_spin,
            self.car_price_spin,
            self.car_adj_spin,
            self.car_dirt_spin,
            self.car_special_spin,
            self.car_gears_count_spin,
            self.car_wastegate_spin,
        ):
            sp.valueChanged.connect(self._on_car_field_changed)
        id_form.addRow("Car DB Index (0-based, -1 = empty):", self.car_id_spin)
        id_form.addRow("Color Index (0..15):", self.car_color_spin)
        id_form.addRow("Stored Price (yen-scale):", self.car_price_spin)
        id_form.addRow("Adjustment:", self.car_adj_spin)
        id_form.addRow("Dirtiness:", self.car_dirt_spin)
        id_form.addRow("Special Model Flag:", self.car_special_spin)
        id_form.addRow("Gear Count:", self.car_gears_count_spin)
        id_form.addRow("Wastegate:", self.car_wastegate_spin)
        id_lay.addWidget(id_group)

        parts_group = QGroupBox("Equipped Parts (1-based ID, 0 = stock/none)")
        parts_grid = QGridLayout(parts_group)
        for idx, pname in enumerate(GT1_PART_FIELDS):
            spin = QSpinBox()
            spin.setRange(0, 65535)
            spin.valueChanged.connect(self._on_car_field_changed)
            self._part_spins[pname] = spin
            r, c = divmod(idx, 3)
            parts_grid.addWidget(QLabel(pname.replace("_", " ").title() + ":"), r, c * 2)
            parts_grid.addWidget(spin, r, c * 2 + 1)
        id_lay.addWidget(parts_group)
        id_lay.addStretch(1)
        id_scroll.setWidget(id_host)
        detail_tabs.addTab(id_scroll, "Identity && Parts")

        # Subtab B: Gears & Chassis / Suspension / Dampers
        setup_scroll = QScrollArea()
        setup_scroll.setWidgetResizable(True)
        setup_host = QWidget()
        setup_host.setObjectName("scrollHost")
        setup_lay = QVBoxLayout(setup_host)
        gears_group = QGroupBox("Gear Ratios && Curve")
        gears_v = QVBoxLayout(gears_group)
        gears_grid = QGridLayout()
        for g in range(8):
            spin = QSpinBox()
            spin.setRange(0, 65535)
            spin.valueChanged.connect(self._on_car_field_changed)
            self._gear_spins.append(spin)
            r, c = divmod(g, 4)
            gears_grid.addWidget(QLabel(f"G{g}:"), r, c * 2)
            gears_grid.addWidget(spin, r, c * 2 + 1)
        gears_v.addLayout(gears_grid)
        self.gear_chart = GearChartWidget()
        gears_v.addWidget(self.gear_chart)
        setup_lay.addWidget(gears_group)

        chassis_row = QHBoxLayout()
        for side, title, attrs in (
            ("f", "Front Suspension && Aero", (
                "brake_f", "downforce_f", "stabilizer_f", "camber_f", "ride_height_f", "spring_f",
                "brake_f_level", "stabilizer_f_level", "damper_f_level",
            )),
            ("r", "Rear Suspension && Aero", (
                "brake_r", "downforce_r", "stabilizer_r", "camber_r", "ride_height_r", "spring_r",
                "brake_r_level", "stabilizer_r_level", "damper_r_level",
            )),
        ):
            grp = QGroupBox(title)
            form = QFormLayout(grp)
            for attr in attrs:
                sp = _spin_u8()
                sp.valueChanged.connect(self._on_car_field_changed)
                self._setup_spins[attr] = sp
                form.addRow(attr.replace(f"_{side}", "").replace("_", " ").title() + ":", sp)
            for d_attr in ("f1_bump", "f1_rev", "f2_bump", "f2_rev"):
                key = f"damper_{side}.{d_attr}"
                sp = _spin_u8()
                sp.valueChanged.connect(self._on_car_field_changed)
                self._setup_spins[key] = sp
                form.addRow(f"Damper {d_attr.replace('_', ' ').title()}:", sp)
            chassis_row.addWidget(grp, 1)
        setup_lay.addLayout(chassis_row)
        setup_lay.addStretch(1)
        setup_scroll.setWidget(setup_host)
        detail_tabs.addTab(setup_scroll, "Gears && Chassis")

        splitter.addWidget(detail_tabs)
        splitter.setSizes([270, 650])
        root.addWidget(splitter, 1)
        self.addTab(page, "Garage")

    # Tab 3: Licenses (B, A, IA x 8 tests)
    def _build_licenses_tab(self) -> None:
        page = QWidget()
        root = QVBoxLayout(page)

        quick = QHBoxLayout()
        self._lic_gold_btn = QPushButton("Set All 24 Gold")
        self._lic_gold_btn.setObjectName("primaryBtn")
        self._lic_gold_btn.clicked.connect(lambda: self._fill_all_licenses(GT1LicenseResult.GOLD))
        self._lic_pass_btn = QPushButton("Set All Bronze (Pass)")
        self._lic_pass_btn.clicked.connect(lambda: self._fill_all_licenses(GT1LicenseResult.BRONZE))
        self._lic_clear_btn = QPushButton("Clear All")
        self._lic_clear_btn.clicked.connect(lambda: self._fill_all_licenses(GT1LicenseResult.NONE))
        quick.addWidget(self._lic_gold_btn)
        quick.addWidget(self._lic_pass_btn)
        quick.addWidget(self._lic_clear_btn)
        quick.addStretch(1)
        root.addLayout(quick)

        cols = QHBoxLayout()
        cols.setSpacing(12)
        for cls_name in GT1_LICENSE_CLASSES:
            group = QGroupBox(f"{cls_name} License")
            g_lay = QVBoxLayout(group)
            cls_gold = QPushButton("All Gold")
            cls_gold.clicked.connect(
                lambda _=False, cn=cls_name: self._fill_class_licenses(cn, GT1LicenseResult.GOLD)
            )
            g_lay.addWidget(cls_gold)
            grid = QGridLayout()
            grid.setVerticalSpacing(6)
            pickers: list[MedalPicker] = []
            for t_idx in range(GT1_TESTS_PER_LICENSE):
                lbl = QLabel(f"{cls_name}-{t_idx + 1}")
                lbl.setObjectName("licenseTestLabel")
                picker = MedalPicker(GT1_MEDAL_BUTTONS, self._on_license_changed)
                grid.addWidget(lbl, t_idx, 0)
                grid.addWidget(picker, t_idx, 1)
                pickers.append(picker)
            g_lay.addLayout(grid)
            g_lay.addStretch(1)
            self._license_pickers[cls_name] = pickers
            cols.addWidget(group, 1)
        root.addLayout(cols)
        root.addStretch(1)
        self.addTab(page, "Licenses")

    # ------------------------------------------------------------------
    # Data load / refresh / commit
    # ------------------------------------------------------------------
    def _update_credit_note(self) -> None:
        val = self.credits_spin.value()
        if self._region == "JP":
            self.credit_note_label.setText(f"displays as ¥{val * 100:,} (JP)")
            self.card_credits.set_value(f"{val:,}", f"¥{val * 100:,} in NTSC-J")
        else:
            self.credit_note_label.setText(f"displays as {val:,} Cr")
            self.card_credits.set_value(f"{val:,}", "Retail cap 2,000,000,000")

    def _on_career_stat_changed(self) -> None:
        if not self._loading:
            self.elapsed_fmt_label.setText(_format_duration(self.elapsed_spin.value()))
            self.card_day.set_value(f"{self.day_spin.value():,}")
            self.card_time.set_value(_format_duration(self.elapsed_spin.value()))
            self._emit_dirty()

    def _on_license_changed(self, _val: int) -> None:
        if not self._loading:
            self._refresh_completion_bars()
            self._emit_dirty()

    def _on_tab_switched(self, idx: int) -> None:
        if idx == 0 and not self._loading:
            self._refresh_completion_bars()

    def _refresh_completion_bars(self) -> None:
        passed = 0
        golds = 0
        for cls_name in GT1_LICENSE_CLASSES:
            for picker in self._license_pickers[cls_name]:
                val = picker.value()
                if val >= GT1LicenseResult.BRONZE:
                    passed += 1
                if val == GT1LicenseResult.GOLD:
                    golds += 1
        self.lic_bar.setValue(passed)
        self.gold_bar.setValue(golds)
        self.garage_bar.setValue(len(self._cars))
        self.card_garage.set_value(f"{len(self._cars)} / {GT1_MAX_GARAGE_CARS}")
        self.card_golds.set_value(f"{golds} / 24", f"{passed} tests passed")

    def load(self, save: GT1SaveData, container_format: str, detected: DetectedSave) -> None:
        self._loading = True
        try:
            self._region = detected.region
            self.fmt_label.setText(container_format)
            self.serial_label.setText(f"{detected.entry.serial} [{detected.region}]")
            self.blocks_label.setText(
                ",".join(str(b) for b in detected.entry.block_indices)
                if detected.entry.block_indices
                else "single slot"
            )
            status = "OK" if detected.checksum_valid else "MISMATCH"
            self.edc_label.setText(f"0x{(detected.stored_crc32 or 0):08X} ({status})")

            self.credits_spin.setValue(max(0, min(save.credits, GT1_MAX_CREDITS)))
            self.day_spin.setValue(max(0, save.game_day))
            self.elapsed_spin.setValue(max(0, save.elapsed_seconds))
            self.elapsed_fmt_label.setText(_format_duration(save.elapsed_seconds))
            self.current_car_spin.setValue(max(-1, min(save.current_car, GT1_MAX_GARAGE_CARS - 1)))
            self.card_day.set_value(f"{save.game_day:,}")
            self.card_time.set_value(_format_duration(save.elapsed_seconds))
            self._update_credit_note()

            self._cars = [copy.deepcopy(c) for c in save.cars]
            self._prices = list(save.car_prices) + [0] * max(0, len(save.cars) - len(save.car_prices))
            self._rebuild_car_list(select_idx=0 if self._cars else -1)

            for cls_name in GT1_LICENSE_CLASSES:
                vals = save.licenses.get(cls_name, [])
                for t_idx, picker in enumerate(self._license_pickers[cls_name]):
                    picker.set_value(vals[t_idx] if t_idx < len(vals) else 0)

            self._refresh_completion_bars()
        finally:
            self._loading = False

    def apply_to(self, save: GT1SaveData) -> None:
        self._commit_current_car_fields()
        save.credits = self.credits_spin.value()
        save.game_day = self.day_spin.value()
        save.elapsed_seconds = self.elapsed_spin.value()
        save.current_car = self.current_car_spin.value()
        save.cars = [copy.deepcopy(c) for c in self._cars]
        save.car_prices = list(self._prices[: len(self._cars)])
        for cls_name in GT1_LICENSE_CLASSES:
            save.licenses[cls_name] = [p.value() for p in self._license_pickers[cls_name]]

    # ------------------------------------------------------------------
    # Garage helpers
    # ------------------------------------------------------------------
    def _wash_current_car(self) -> None:
        if 0 <= self._current_car_idx < len(self._cars):
            self.car_dirt_spin.setValue(0)

    def _wash_all_cars(self) -> None:
        if not self._cars:
            return
        changed = False
        for car in self._cars:
            if car.dirt != 0:
                car.dirt = 0
                changed = True
        if 0 <= self._current_car_idx < len(self._cars):
            prev = self._loading
            self._loading = True
            try:
                self.car_dirt_spin.setValue(0)
            finally:
                self._loading = prev
        if changed:
            self._emit_dirty()

    def _export_garage_csv(self) -> None:
        if not self._cars:
            return
        self._commit_current_car_fields()
        path, _ = QFileDialog.getSaveFileName(
            self, "Export GT1 Garage Summary", "gt1_garage.csv", "CSV Spreadsheet (*.csv)"
        )
        if not path:
            return
        buf = io.StringIO(newline="")
        writer = csv.writer(buf)
        writer.writerow(["Slot", "DB Index", "Color", "Stored Price", "Special", "Gear Count", "Dirt"])
        for i, car in enumerate(self._cars):
            price = self._prices[i] if i < len(self._prices) else 0
            writer.writerow([i, car.car_id, car.color, price, car.special_model, car.gear_count, car.dirt])
        out = Path(path)
        atomic_write_bytes(out, buf.getvalue().encode("utf-8-sig"), create_backup=False)
        QMessageBox.information(self, "Exported", f"Exported {len(self._cars)} GT1 cars to:\n{out}")

    def _car_label(self, idx: int) -> str:
        c = self._cars[idx]
        price = self._prices[idx] if idx < len(self._prices) else 0
        sp = " [SP]" if c.special_model else ""
        return f"#{idx:02d}  ID {c.car_id}  ·  Col {c.color}  ·  {price:,}{sp}"

    def _filter_car_list(self, query: str) -> None:
        needle = query.strip().lower()
        for row in range(self.car_list.count()):
            item = self.car_list.item(row)
            if item is not None:
                item.setHidden(bool(needle) and needle not in item.text().lower())

    def _rebuild_car_list(self, select_idx: int) -> None:
        self.car_list.blockSignals(True)
        try:
            self.car_list.clear()
            for i in range(len(self._cars)):
                self.car_list.addItem(self._car_label(i))
            self.garage_count_label.setText(f"Cars: {len(self._cars)} / {GT1_MAX_GARAGE_CARS}")
            if 0 <= select_idx < len(self._cars):
                self.car_list.setCurrentRow(select_idx)
                self._current_car_idx = select_idx
                self._populate_car_fields(select_idx)
            else:
                self._current_car_idx = -1
            self._filter_car_list(self.search_edit.text())
        finally:
            self.car_list.blockSignals(False)

    def _populate_car_fields(self, idx: int) -> None:
        car = self._cars[idx]
        price = self._prices[idx] if idx < len(self._prices) else 0
        prev = self._loading
        self._loading = True
        try:
            self.car_id_spin.setValue(car.car_id)
            self.car_color_spin.setValue(car.color)
            self.car_price_spin.setValue(max(0, min(price, 2_000_000_000)))
            self.car_adj_spin.setValue(car.adjustment)
            self.car_dirt_spin.setValue(car.dirt)
            self.car_special_spin.setValue(car.special_model)
            self.car_gears_count_spin.setValue(car.gear_count)
            self.car_wastegate_spin.setValue(car.wastegate)
            for pname, spin in self._part_spins.items():
                spin.setValue(car.parts.get(pname, 0))
            for g_idx, spin in enumerate(self._gear_spins):
                spin.setValue(car.gear_ratios[g_idx] if g_idx < len(car.gear_ratios) else 0)
            for key, spin in self._setup_spins.items():
                if "." in key:
                    obj_name, sub = key.split(".")
                    spin.setValue(getattr(getattr(car, obj_name), sub))
                else:
                    spin.setValue(getattr(car, key))
            self.gear_chart.set_ratios([(f"G{i}", val) for i, val in enumerate(car.gear_ratios)])
        finally:
            self._loading = prev

    def _commit_current_car_fields(self) -> None:
        if not (0 <= self._current_car_idx < len(self._cars)):
            return
        car = self._cars[self._current_car_idx]
        car.car_id = self.car_id_spin.value()
        car.color = self.car_color_spin.value()
        if self._current_car_idx < len(self._prices):
            self._prices[self._current_car_idx] = self.car_price_spin.value()
        car.adjustment = self.car_adj_spin.value()
        car.dirt = self.car_dirt_spin.value()
        car.special_model = self.car_special_spin.value()
        car.gear_count = self.car_gears_count_spin.value()
        car.wastegate = self.car_wastegate_spin.value()
        for pname, spin in self._part_spins.items():
            car.parts[pname] = spin.value()
        car.gear_ratios = [s.value() for s in self._gear_spins]
        for key, spin in self._setup_spins.items():
            if "." in key:
                obj_name, sub = key.split(".")
                setattr(getattr(car, obj_name), sub, spin.value())
            else:
                setattr(car, key, spin.value())

    def _on_car_selected(self, row: int) -> None:
        if self._loading:
            return
        self._commit_current_car_fields()
        self._current_car_idx = row
        if 0 <= row < len(self._cars):
            self._populate_car_fields(row)

    def _on_car_field_changed(self) -> None:
        if self._loading or not (0 <= self._current_car_idx < len(self._cars)):
            return
        self._commit_current_car_fields()
        car = self._cars[self._current_car_idx]
        self.gear_chart.set_ratios([(f"G{i}", val) for i, val in enumerate(car.gear_ratios)])
        item = self.car_list.item(self._current_car_idx)
        if item is not None:
            item.setText(self._car_label(self._current_car_idx))
        self._emit_dirty()

    def _add_car(self) -> None:
        if len(self._cars) >= GT1_MAX_GARAGE_CARS:
            QMessageBox.information(self, "Garage Full", f"GT1 supports at most {GT1_MAX_GARAGE_CARS} cars.")
            return
        self._commit_current_car_fields()
        self._cars.append(GT1GarageCar(car_id=0, color=0))
        self._prices.append(0)
        self._rebuild_car_list(len(self._cars) - 1)
        self._refresh_completion_bars()
        self._emit_dirty()

    def _duplicate_car(self) -> None:
        if not (0 <= self._current_car_idx < len(self._cars)):
            return
        if len(self._cars) >= GT1_MAX_GARAGE_CARS:
            QMessageBox.information(self, "Garage Full", f"GT1 supports at most {GT1_MAX_GARAGE_CARS} cars.")
            return
        self._commit_current_car_fields()
        self._cars.append(copy.deepcopy(self._cars[self._current_car_idx]))
        self._prices.append(self._prices[self._current_car_idx])
        self._rebuild_car_list(len(self._cars) - 1)
        self._refresh_completion_bars()
        self._emit_dirty()

    def _delete_car(self) -> None:
        idx = self._current_car_idx
        if not (0 <= idx < len(self._cars)):
            return
        self._cars.pop(idx)
        self._prices.pop(idx)
        if self.current_car_spin.value() == idx:
            self.current_car_spin.setValue(-1 if not self._cars else 0)
        elif self.current_car_spin.value() > idx:
            self.current_car_spin.setValue(self.current_car_spin.value() - 1)
        self._rebuild_car_list(min(idx, len(self._cars) - 1))
        self._refresh_completion_bars()
        self._emit_dirty()

    def _move_car(self, delta: int) -> None:
        idx = self._current_car_idx
        target = idx + delta
        if not (0 <= idx < len(self._cars) and 0 <= target < len(self._cars)):
            return
        self._commit_current_car_fields()
        self._cars[idx], self._cars[target] = self._cars[target], self._cars[idx]
        self._prices[idx], self._prices[target] = self._prices[target], self._prices[idx]
        self._rebuild_car_list(target)
        self._emit_dirty()

    def _sort_cars_by_id(self) -> None:
        if len(self._cars) <= 1:
            return
        self._commit_current_car_fields()
        paired = sorted(
            zip(self._cars, self._prices, strict=True),
            key=lambda pair: (pair[0].car_id, pair[0].color),
        )
        self._cars = [p[0] for p in paired]
        self._prices = [p[1] for p in paired]
        self._rebuild_car_list(0)
        self._emit_dirty()

    def _fill_class_licenses(self, cls_name: str, result: GT1LicenseResult) -> None:
        self._loading = True
        try:
            for picker in self._license_pickers[cls_name]:
                picker.set_value(int(result))
        finally:
            self._loading = False
        self._refresh_completion_bars()
        self._emit_dirty()

    def _fill_all_licenses(self, result: GT1LicenseResult) -> None:
        self._loading = True
        try:
            for pickers in self._license_pickers.values():
                for picker in pickers:
                    picker.set_value(int(result))
        finally:
            self._loading = False
        self._refresh_completion_bars()
        self._emit_dirty()
