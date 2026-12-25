"""Guided Hybrid Studio dialog for safe GT2 car component swaps and validation."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
import struct

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.core.stockyard import StockyardDB, import_car_build_card_json
from turismo_editor.games.gt2.hybrid import (
    HYBRID_PRESETS,
    HybridSwapOptions,
    apply_hybrid_transplant,
    validate_hybrid_car,
)
from turismo_editor.games.gt2.models import GARAGE_CAR_SIZE, GarageCar
from turismo_editor.games.gt2.profiles import SaveProfile
from turismo_editor.ui.stockyard_dialog import StockyardDialog


class HybridStudioDialog(QDialog):
    """Guided GT2 Hybrid Builder with donor presets, searchable IDs, and live safety checks."""

    def __init__(
        self,
        target_car: GarageCar,
        garage_cars: list[GarageCar],
        profile: SaveProfile | None,
        stockyard_db: StockyardDB,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Guided Hybrid Studio (GT2)")
        self.resize(780, 620)
        self._base_target = copy.deepcopy(target_car)
        self._preview_car = copy.deepcopy(target_car)
        self._garage_cars = garage_cars
        self._profile = profile
        self._stockyard = stockyard_db
        self._donor: GarageCar | None = None
        self.result_car: GarageCar | None = None
        self._loading = False
        self._build_ui()
        self._refresh_preview()

    def _car_label(self, car: GarageCar) -> str:
        name = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
        return f"{name} ({car.displayed_power} HP, {car.drivetrain_label}, {car.weight_kg} kg)"

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        # Target banner
        tgt_lbl = QLabel(f"<b>Target Car:</b> {self._car_label(self._base_target)}")
        tgt_lbl.setWordWrap(True)
        root.addWidget(tgt_lbl)

        # Donor picker
        donor_group = QGroupBox("1. Choose Donor Car")
        donor_lay = QHBoxLayout(donor_group)
        self.donor_combo = QComboBox()
        self.donor_combo.addItem("(Select from current garage...)", None)
        for idx, c in enumerate(self._garage_cars):
            self.donor_combo.addItem(f"#{idx:02d} {self._car_label(c)}", c)
        self.donor_combo.currentIndexChanged.connect(self._on_garage_donor_picked)
        stock_btn = QPushButton("From Stockyard...")
        stock_btn.clicked.connect(self._pick_stockyard_donor)
        file_btn = QPushButton("From .gt2car/.json...")
        file_btn.clicked.connect(self._pick_file_donor)
        donor_lay.addWidget(self.donor_combo, 1)
        donor_lay.addWidget(stock_btn)
        donor_lay.addWidget(file_btn)
        root.addWidget(donor_group)

        # Subsystem checkboxes + presets
        swap_group = QGroupBox("2. Choose Subsystems to Transplant")
        swap_root = QVBoxLayout(swap_group)
        preset_row = QHBoxLayout()
        for label, key in (
            ("Engine Swap", "engine_swap"),
            ("Drivetrain + Gears", "drivetrain_swap"),
            ("Body / RM Swap", "body_swap"),
            ("Handling Pack", "handling_pack"),
            ("Wheels Only", "wheel_swap"),
            ("All Parts", "full_parts"),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, k=key: self._apply_preset(k))
            preset_row.addWidget(btn)
        swap_root.addLayout(preset_row)

        grid = QGridLayout()
        self.chk_engine = QCheckBox("Engine && Sound")
        self.chk_drivetrain = QCheckBox("Drivetrain && Gears")
        self.chk_chassis = QCheckBox("Chassis && Suspension")
        self.chk_brakes = QCheckBox("Brakes && Aero")
        self.chk_turbo = QCheckBox("Turbo Boost")
        self.chk_power_mult = QCheckBox("Power Multiplier")
        self.chk_body = QCheckBox("Body ID && Racing Mod")
        self.chk_wheels = QCheckBox("Wheels")
        self.chk_stats = QCheckBox("Displayed HP/Torque/Wt")
        self.chk_parts = QCheckBox("Purchased Parts Bitfield")
        all_chks = [
            self.chk_engine,
            self.chk_drivetrain,
            self.chk_chassis,
            self.chk_brakes,
            self.chk_turbo,
            self.chk_power_mult,
            self.chk_body,
            self.chk_wheels,
            self.chk_stats,
            self.chk_parts,
        ]
        for idx, cb in enumerate(all_chks):
            cb.toggled.connect(self._recompute_from_donor)
            grid.addWidget(cb, idx // 2, idx % 2)
        swap_root.addLayout(grid)
        root.addWidget(swap_group)

        # Manual overrides with searchable completer
        root.addWidget(self._build_override_group())

        # Live diagnostics
        root.addWidget(QLabel("<b>Live Safety Check:</b>"))
        self.diag_box = QPlainTextEdit()
        self.diag_box.setReadOnly(True)
        self.diag_box.setMaximumHeight(110)
        root.addWidget(self.diag_box)

        btns = QHBoxLayout()
        apply_btn = QPushButton("Apply Hybrid to Car")
        apply_btn.clicked.connect(self._accept_hybrid)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btns.addStretch(1)
        btns.addWidget(apply_btn)
        btns.addWidget(cancel_btn)
        root.addLayout(btns)

    def _build_override_group(self) -> QGroupBox:
        ov_group = QGroupBox("3. Fine-Tune / Searchable ID Overrides")
        ov_form = QFormLayout(ov_group)
        code_choices = (
            [f"{code} — {info['name']}" for code, info in sorted(self._profile.cars.items()) if info.get("name")]
            if (self._profile and self._profile.cars)
            else []
        )
        self.car_id_edit = QLineEdit()
        self.body_id_edit = QLineEdit()
        if code_choices:
            for edit in (self.car_id_edit, self.body_id_edit):
                comp = QCompleter(code_choices, self)
                comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
                comp.setFilterMode(Qt.MatchFlag.MatchContains)
                comp.activated.connect(lambda text, e=edit: e.setText(text.split(" — ")[0].strip()))
                edit.setCompleter(comp)
        self.wheel_edit = QLineEdit()
        self.power_mult_spin = QSpinBox()
        self.power_mult_spin.setRange(0, 65535)
        self.disp_hp_spin = QSpinBox()
        self.disp_hp_spin.setRange(0, 0x3FFF)
        self.disp_wt_spin = QSpinBox()
        self.disp_wt_spin.setRange(0, 0x1FFF)
        self.colour_spin = QSpinBox()
        self.colour_spin.setRange(0, 255)
        self.colour_spin.setToolTip("Paint color index (0-255)")
        self.rm_check = QCheckBox("Racing Modified Flag")

        for edit in (self.car_id_edit, self.body_id_edit, self.wheel_edit):
            edit.editingFinished.connect(self._apply_manual_overrides)
        for sp in (self.power_mult_spin, self.disp_hp_spin, self.disp_wt_spin, self.colour_spin):
            sp.valueChanged.connect(self._apply_manual_overrides)
        self.rm_check.toggled.connect(self._apply_manual_overrides)

        ov_form.addRow("Car Code:", self.car_id_edit)
        ov_form.addRow("Body Code:", self.body_id_edit)
        ov_form.addRow("Wheel Code:", self.wheel_edit)
        ov_form.addRow("Power Multiplier:", self.power_mult_spin)
        ov_form.addRow("Displayed HP:", self.disp_hp_spin)
        ov_form.addRow("Displayed Weight (kg):", self.disp_wt_spin)
        ov_form.addRow("Color Index:", self.colour_spin)
        ov_form.addRow("", self.rm_check)
        return ov_group

    def _current_opts(self) -> HybridSwapOptions:
        return HybridSwapOptions(
            body_and_rm=self.chk_body.isChecked(),
            engine=self.chk_engine.isChecked(),
            drivetrain_and_gears=self.chk_drivetrain.isChecked(),
            chassis_and_suspension=self.chk_chassis.isChecked(),
            brakes_and_aero=self.chk_brakes.isChecked(),
            turbo_boost=self.chk_turbo.isChecked(),
            power_multiplier=self.chk_power_mult.isChecked(),
            wheels=self.chk_wheels.isChecked(),
            displayed_stats=self.chk_stats.isChecked(),
            purchased_parts=self.chk_parts.isChecked(),
        )

    def _apply_preset(self, key: str) -> None:
        opts = HYBRID_PRESETS[key]
        self._loading = True
        try:
            self.chk_body.setChecked(opts.body_and_rm)
            self.chk_engine.setChecked(opts.engine)
            self.chk_drivetrain.setChecked(opts.drivetrain_and_gears)
            self.chk_chassis.setChecked(opts.chassis_and_suspension)
            self.chk_brakes.setChecked(opts.brakes_and_aero)
            self.chk_turbo.setChecked(opts.turbo_boost)
            self.chk_power_mult.setChecked(opts.power_multiplier)
            self.chk_wheels.setChecked(opts.wheels)
            self.chk_stats.setChecked(opts.displayed_stats)
            self.chk_parts.setChecked(opts.purchased_parts)
        finally:
            self._loading = False
        self._recompute_from_donor()

    def _on_garage_donor_picked(self) -> None:
        donor = self.donor_combo.currentData()
        if isinstance(donor, GarageCar):
            self._donor = copy.deepcopy(donor)
            self._recompute_from_donor()

    def _pick_stockyard_donor(self) -> None:
        dlg = StockyardDialog(self._stockyard, self)
        if dlg.exec() and dlg.selected_car is not None:
            self._donor = copy.deepcopy(dlg.selected_car)
            self._recompute_from_donor()

    def _pick_file_donor(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Donor Car", "", "GT2 Cars (*.gt2car *.json);;All Files (*)"
        )
        if not path:
            return
        fp = Path(path)
        try:
            if fp.suffix.lower() == ".json":
                car, _, _, _ = import_car_build_card_json(fp)
            else:
                raw = fp.read_bytes()
                if len(raw) < GARAGE_CAR_SIZE:
                    raise ValueError(f"File too small ({len(raw)} bytes).")
                car = GarageCar.from_bytes(raw[:GARAGE_CAR_SIZE])
        except (OSError, ValueError, KeyError, json.JSONDecodeError, struct.error) as exc:
            logging.getLogger(__name__).warning("Invalid donor file %s: %s", fp, exc)
            QMessageBox.warning(self, "Invalid Donor File", str(exc))
            return
        self._donor = car
        self._recompute_from_donor()

    def _recompute_from_donor(self) -> None:
        if self._loading:
            return
        if self._donor is not None:
            self._preview_car, applied = apply_hybrid_transplant(
                self._base_target, self._donor, self._current_opts()
            )
        else:
            self._preview_car = copy.deepcopy(self._base_target)
            applied = []
        self._refresh_preview(applied)

    def _apply_manual_overrides(self) -> None:
        if self._loading:
            return
        self._preview_car.car_id = self.car_id_edit.text().split(" — ")[0].strip()
        self._preview_car.body_id = self.body_id_edit.text().split(" — ")[0].strip()
        self._preview_car.wheel_code = self.wheel_edit.text().strip()
        self._preview_car.power_multiplier = self.power_mult_spin.value()
        self._preview_car.displayed_power = self.disp_hp_spin.value()
        self._preview_car.set_weight_and_drivetrain(self.disp_wt_spin.value())
        self._preview_car.colour = self.colour_spin.value()
        self._preview_car.racing_modified = self.rm_check.isChecked()
        self._refresh_diagnostics()

    def _refresh_preview(self, applied: list[str] | None = None) -> None:
        self._loading = True
        try:
            c = self._preview_car
            self.car_id_edit.setText(c.car_id)
            self.body_id_edit.setText(c.body_id)
            self.wheel_edit.setText(c.wheel_code)
            self.power_mult_spin.setValue(c.power_multiplier)
            self.disp_hp_spin.setValue(min(c.displayed_power, 0x3FFF))
            self.disp_wt_spin.setValue(c.weight_kg)
            self.colour_spin.setValue(c.colour)
            self.rm_check.setChecked(c.racing_modified)
        finally:
            self._loading = False
        self._refresh_diagnostics(applied)

    def _refresh_diagnostics(self, applied: list[str] | None = None) -> None:
        lines: list[str] = []
        if applied:
            lines.append("Transplanted: " + "; ".join(applied))
        for d in validate_hybrid_car(self._preview_car, self._profile):
            lines.append(f"[{d.severity.upper()}] {d.message}")
        self.diag_box.setPlainText("\n".join(lines))

    def _accept_hybrid(self) -> None:
        diags = validate_hybrid_car(self._preview_car, self._profile)
        errors = [d.message for d in diags if d.severity == "error"]
        if errors:
            reply = QMessageBox.warning(
                self,
                "Hybrid Validation Errors",
                "This hybrid has potentially unsafe settings:\n\n"
                + "\n".join(f"• {e}" for e in errors)
                + "\n\nApply anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.result_car = copy.deepcopy(self._preview_car)
        self.accept()
