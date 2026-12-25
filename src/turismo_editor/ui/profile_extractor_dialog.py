"""Dialog for inspecting PS1 discs and extracting/importing custom GT2 mod profiles."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import struct

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.core.profile_extractor import (
    import_cars_into_profile,
    import_events_into_profile,
    save_user_profile,
    scaffold_profile_from_disc,
)
from turismo_editor.games.gt2.profiles import SaveProfile, get_user_profiles_dir


class ProfileExtractorDialog(QDialog):
    """Build or enrich custom GT2 mod profiles from PS1 disc images, CSV, TSV, pipe, or JSON."""

    def __init__(
        self,
        existing_profiles: dict[str, SaveProfile],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Profile Extractor & Mod Manager")
        self.resize(680, 560)
        self._existing = existing_profiles
        self._working = SaveProfile(
            id="custom_gt2_mod",
            display_name="Custom GT2 Mod",
            region="US",
            text_encoding="ascii",
            is_mod=True,
            inherits="vanilla_us",
        )
        self.saved_profile_id: str | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        # 1. Profile identity
        id_group = QGroupBox("Target Profile")
        id_form = QFormLayout(id_group)
        self.id_edit = QLineEdit(self._working.id)
        self.name_edit = QLineEdit(self._working.display_name)
        self.region_combo = QComboBox()
        self.region_combo.addItems(["US", "EU", "JP"])
        self.inherit_combo = QComboBox()
        self.inherit_combo.addItem("(None)", "")
        for pid, prof in self._existing.items():
            self.inherit_combo.addItem(f"{prof.display_name} [{pid}]", pid)
        us_idx = self.inherit_combo.findData("vanilla_us")
        if us_idx >= 0:
            self.inherit_combo.setCurrentIndex(us_idx)
        id_form.addRow("Profile ID:", self.id_edit)
        id_form.addRow("Display Name:", self.name_edit)
        id_form.addRow("Region:", self.region_combo)
        id_form.addRow("Inherits From:", self.inherit_combo)
        root.addWidget(id_group)

        # 2. Disc inspector
        disc_group = QGroupBox("Step 1 (Optional) — Inspect PS1 Disc Image (.iso / .bin / .cue)")
        disc_lay = QHBoxLayout(disc_group)
        self.disc_path_edit = QLineEdit()
        self.disc_path_edit.setPlaceholderText("Select a legal GT1/GT2 disc dump...")
        browse_disc = QPushButton("Browse Disc...")
        browse_disc.clicked.connect(self._browse_disc)
        disc_lay.addWidget(self.disc_path_edit, 1)
        disc_lay.addWidget(browse_disc)
        root.addWidget(disc_group)

        # 3. Mapping importers
        imp_group = QGroupBox("Step 2 — Import Car or Event Lookup Tables")
        imp_lay = QHBoxLayout(imp_group)
        cars_btn = QPushButton("Import Cars (CSV/TSV/TXT/JSON)...")
        cars_btn.clicked.connect(self._import_cars)
        events_btn = QPushButton("Import Events (CSV/TSV/JSON)...")
        events_btn.clicked.connect(self._import_events)
        imp_lay.addWidget(cars_btn)
        imp_lay.addWidget(events_btn)
        root.addWidget(imp_group)

        # 4. Log & counts
        self.counts_label = QLabel("Staged overrides: 0 cars, 0 events")
        root.addWidget(self.counts_label)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlainText(
            f"User profiles will be saved to:\n{get_user_profiles_dir('gt2')}\n"
        )
        root.addWidget(self.log, 1)

        btns = QHBoxLayout()
        save_btn = QPushButton("Save Profile")
        save_btn.clicked.connect(self._save_profile)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.reject)
        btns.addStretch(1)
        btns.addWidget(save_btn)
        btns.addWidget(close_btn)
        root.addLayout(btns)

    def _update_counts(self) -> None:
        self.counts_label.setText(
            f"Staged overrides: {len(self._working.cars)} cars, {len(self._working.events)} events"
        )

    def _browse_disc(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select PS1 Disc Image",
            "",
            "PS1 Disc Images (*.cue *.iso *.bin);;All Files (*)",
        )
        if not path:
            return
        self.disc_path_edit.setText(path)
        try:
            info, scaffold = scaffold_profile_from_disc(
                path,
                profile_id=self.id_edit.text().strip() or "custom_gt2_mod",
                display_name=self.name_edit.text().strip() or "Custom GT2 Mod",
                inherits=str(self.inherit_combo.currentData() or ""),
            )
            # Keep any already-imported overrides
            scaffold.cars.update(self._working.cars)
            scaffold.events.update(self._working.events)
            self._working = scaffold
            if info.region in ("US", "EU", "JP"):
                self.region_combo.setCurrentText(info.region)
            self.log.appendPlainText(
                f"[DISC] Volume='{info.volume_id}' Serial={info.serial} "
                f"Region={info.region} Sector={info.sector_size}B "
                f"GT2.VOL={info.has_gt2_vol} CAR.DAT={info.has_gt1_car_dat}"
            )
            for note in info.notes:
                self.log.appendPlainText(f"  - {note}")
        except (OSError, ValueError, RuntimeError, struct.error) as exc:
            logging.getLogger(__name__).warning("Disc inspection failed for %s: %s", path, exc)
            QMessageBox.warning(self, "Disc Inspection Failed", str(exc))
            self.log.appendPlainText(f"[ERROR] {exc}")

    def _import_cars(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import GT2 Car Mappings",
            "",
            "Mapping Files (*.csv *.tsv *.txt *.json);;All Files (*)",
        )
        if not path:
            return
        try:
            summary = import_cars_into_profile(self._working, path)
            self._update_counts()
            self.log.appendPlainText(
                f"[CARS] Imported {summary.cars_added} cars from {Path(path).name} "
                f"({summary.skipped_invalid} skipped)."
            )
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            logging.getLogger(__name__).warning("Car import failed for %s: %s", path, exc)
            QMessageBox.warning(self, "Car Import Failed", str(exc))

    def _import_events(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import GT2 Event Mappings",
            "",
            "Mapping Files (*.csv *.tsv *.json);;All Files (*)",
        )
        if not path:
            return
        try:
            summary = import_events_into_profile(self._working, path)
            self._update_counts()
            self.log.appendPlainText(
                f"[EVENTS] Imported {summary.events_added} events from {Path(path).name} "
                f"({summary.skipped_invalid} skipped)."
            )
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            logging.getLogger(__name__).warning("Event import failed for %s: %s", path, exc)
            QMessageBox.warning(self, "Event Import Failed", str(exc))

    def _save_profile(self) -> None:
        pid = self.id_edit.text().strip()
        name = self.name_edit.text().strip()
        if not pid or not name:
            QMessageBox.warning(self, "Missing Info", "Profile ID and Display Name are required.")
            return
        self._working.id = pid
        self._working.display_name = name
        self._working.region = self.region_combo.currentText()
        self._working.text_encoding = "shift_jis" if self._working.region == "JP" else "ascii"
        self._working.inherits = str(self.inherit_combo.currentData() or "")
        out_path = save_user_profile(self._working, get_user_profiles_dir("gt2"))
        self.saved_profile_id = pid
        QMessageBox.information(
            self,
            "Profile Saved",
            f"Saved profile '{name}' to:\n{out_path}\n\nIt is now available in the Profile selector.",
        )
        self.accept()
