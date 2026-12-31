"""Side-by-side Compare Two Saves dialog with direct GT2 car transfer into the open garage."""

from __future__ import annotations

import copy
import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.containers import open_ps1_container
from turismo_editor.games.base import GameId
from turismo_editor.games.gt1.diff import diff_gt1_save_data
from turismo_editor.games.gt1.models import GT1SaveData
from turismo_editor.games.gt2.diff import diff_save_data
from turismo_editor.games.gt2.models import GarageCar
from turismo_editor.games.gt2.models import SaveData as GT2SaveData
from turismo_editor.games.gt2.profiles import SaveProfile
from turismo_editor.games.registry import GameRegistry

SAVE_FILTER = "PS1 Save Files (*.mcr *.mcd *.srm *.mc *.gme *.mcs *.sc *.psv);;All Files (*)"


class CompareSavesDialog(QDialog):
    """Compare two PS1 GT1/GT2 saves side by side and optionally transfer GT2 cars."""

    def __init__(
        self,
        registry: GameRegistry,
        profile: SaveProfile | None = None,
        initial_left_path: Path | None = None,
        on_transfer_gt2_car: Callable[[GarageCar], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Compare Two Saves & Transfer Cars")
        self.resize(960, 580)
        self._registry = registry
        self._profile = profile
        self._on_transfer_gt2_car = on_transfer_gt2_car
        self._left_game: GameId | None = None
        self._right_game: GameId | None = None
        self._left_save: GT2SaveData | GT1SaveData | None = None
        self._right_save: GT2SaveData | GT1SaveData | None = None
        self._right_gt2_cars: list[GarageCar] = []
        self._build_ui()
        if initial_left_path is not None and initial_left_path.is_file():
            self._load_side("left", initial_left_path)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        row_a = QHBoxLayout()
        self.left_edit = QLineEdit()
        self.left_edit.setReadOnly(True)
        self.left_edit.setPlaceholderText("Save A (baseline)...")
        btn_a = QPushButton("Browse Save A...")
        btn_a.clicked.connect(lambda: self._browse("left"))
        row_a.addWidget(QLabel("Save A:"))
        row_a.addWidget(self.left_edit, 1)
        row_a.addWidget(btn_a)
        root.addLayout(row_a)

        row_b = QHBoxLayout()
        self.right_edit = QLineEdit()
        self.right_edit.setReadOnly(True)
        self.right_edit.setPlaceholderText("Save B (compare / donor)...")
        btn_b = QPushButton("Browse Save B...")
        btn_b.clicked.connect(lambda: self._browse("right"))
        row_b.addWidget(QLabel("Save B:"))
        row_b.addWidget(self.right_edit, 1)
        row_b.addWidget(btn_b)
        root.addLayout(row_b)

        mid = QHBoxLayout()
        diff_col = QVBoxLayout()
        diff_col.addWidget(QLabel("<b>Differences (Save A → Save B):</b>"))
        self.diff_box = QPlainTextEdit()
        self.diff_box.setReadOnly(True)
        diff_col.addWidget(self.diff_box, 1)
        mid.addLayout(diff_col, 5)

        car_col = QVBoxLayout()
        car_col.addWidget(QLabel("<b>Save B GT2 Cars (Transfer Donor):</b>"))
        self.right_cars_list = QListWidget()
        car_col.addWidget(self.right_cars_list, 1)
        self.transfer_btn = QPushButton("Transfer Selected Car to Open Garage")
        self.transfer_btn.setObjectName("primaryBtn")
        self.transfer_btn.setEnabled(False)
        self.transfer_btn.clicked.connect(self._transfer_selected)
        car_col.addWidget(self.transfer_btn)
        mid.addLayout(car_col, 4)
        root.addLayout(mid, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        root.addLayout(btns)

    def _browse(self, side: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, f"Select Save {'A' if side == 'left' else 'B'}", "", SAVE_FILTER)
        if path:
            self._load_side(side, Path(path))

    def _load_side(self, side: str, path: Path) -> None:
        try:
            container = open_ps1_container(path)
            detected = [d for d in self._registry.scan_container(container) if d.editable]
            if not detected:
                raise ValueError("No editable GT1 or GT2 save found in this file.")
            det = detected[0]
            handler = self._registry.get_handler(det.game_id)
            if handler is None:
                raise RuntimeError(f"Handler missing for {det.game_id.value}")
            payload = container.read_entry_payload(det.entry.entry_index)
            enc = self._profile.text_encoding if (self._profile and det.game_id == GameId.GT2) else "ascii"
            parsed = handler.parse(det, payload, text_encoding=enc) if det.game_id == GameId.GT2 else handler.parse(det, payload)
        except (OSError, ValueError, RuntimeError) as exc:
            logging.getLogger(__name__).warning("Compare load failed for %s: %s", path, exc)
            QMessageBox.warning(self, "Failed to Open Save", str(exc))
            return

        if side == "left":
            self._left_game = det.game_id
            self._left_save = parsed
            self.left_edit.setText(f"{path}  [{det.game_id.value} {det.region}]")
        else:
            self._right_game = det.game_id
            self._right_save = parsed
            self.right_edit.setText(f"{path}  [{det.game_id.value} {det.region}]")
            self._populate_right_cars()
        self._refresh_diff()

    def _populate_right_cars(self) -> None:
        self.right_cars_list.clear()
        self._right_gt2_cars = []
        if isinstance(self._right_save, GT2SaveData):
            self._right_gt2_cars = list(self._right_save.cars)
            for idx, car in enumerate(self._right_gt2_cars):
                name = self._profile.get_car_display_name(car.car_id) if self._profile else car.car_id
                self.right_cars_list.addItem(
                    f"#{idx:02d} {name} · {car.displayed_power} HP · {car.drivetrain_label}"
                )
        self.transfer_btn.setEnabled(bool(self._right_gt2_cars) and self._on_transfer_gt2_car is not None)

    def _refresh_diff(self) -> None:
        if self._left_save is None or self._right_save is None:
            self.diff_box.setPlainText("Select both Save A and Save B to compare.")
            return
        if self._left_game != self._right_game:
            self.diff_box.setPlainText(
                f"Cannot diff different games ({self._left_game} vs {self._right_game}). "
                "You can still transfer compatible GT2 cars when Save B is GT2."
            )
            return
        if isinstance(self._left_save, GT2SaveData) and isinstance(self._right_save, GT2SaveData):
            lines = diff_save_data(self._left_save, self._right_save, profile=self._profile)
        elif isinstance(self._left_save, GT1SaveData) and isinstance(self._right_save, GT1SaveData):
            lines = diff_gt1_save_data(self._left_save, self._right_save)
        else:
            lines = []
        self.diff_box.setPlainText("\n".join(f"• {ln}" for ln in lines) if lines else "No differences found.")

    def _transfer_selected(self) -> None:
        row = self.right_cars_list.currentRow()
        if not (0 <= row < len(self._right_gt2_cars)) or self._on_transfer_gt2_car is None:
            return
        ok = self._on_transfer_gt2_car(copy.deepcopy(self._right_gt2_cars[row]))
        if ok:
            QMessageBox.information(self, "Transferred", "Car copied to your open GT2 garage. Remember to Save.")
