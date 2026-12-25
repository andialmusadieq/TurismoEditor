"""External unlimited Stockyard car library dialog."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.core.stockyard import (
    StockyardDB,
    StockyardEntry,
    export_car_build_card_json,
    import_car_build_card_json,
)
from turismo_editor.games.gt2.models import GarageCar


class StockyardDialog(QDialog):
    """Browse, search, delete, import/export JSON build cards, and pull cars into the garage."""

    def __init__(self, db: StockyardDB, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("External Stockyard — Unlimited GT2 Car Library")
        self.resize(820, 460)
        self._db = db
        self._entries = []
        self.selected_car: GarageCar | None = None

        layout = QVBoxLayout(self)

        search_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search by label, Car ID, tags, or notes...")
        self.search_edit.textChanged.connect(self._refresh)
        search_row.addWidget(self.search_edit, 1)
        layout.addLayout(search_row)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Label", "Car ID", "HP", "Weight", "Value", "Tags"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4, 5):
            self.table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        btns = QHBoxLayout()
        send_btn = QPushButton("Add Selected to Garage")
        import_json_btn = QPushButton("Import Build Card (.json)")
        export_json_btn = QPushButton("Export Build Card (.json)")
        del_btn = QPushButton("Delete")
        close_btn = QPushButton("Close")
        send_btn.clicked.connect(self._send_to_garage)
        import_json_btn.clicked.connect(self._import_json)
        export_json_btn.clicked.connect(self._export_json)
        del_btn.clicked.connect(self._delete_selected)
        close_btn.clicked.connect(self.reject)
        for b in (send_btn, import_json_btn, export_json_btn, del_btn):
            btns.addWidget(b)
        btns.addStretch(1)
        btns.addWidget(close_btn)
        layout.addLayout(btns)
        self._refresh()

    def _refresh(self) -> None:
        self._entries = self._db.list_cars(game="GT2", query=self.search_edit.text())
        self.table.setRowCount(len(self._entries))
        for row, entry in enumerate(self._entries):
            self.table.setItem(row, 0, QTableWidgetItem(entry.label))
            self.table.setItem(row, 1, QTableWidgetItem(entry.car_id))
            self.table.setItem(row, 2, QTableWidgetItem(str(entry.displayed_power)))
            self.table.setItem(row, 3, QTableWidgetItem(str(entry.displayed_weight)))
            self.table.setItem(row, 4, QTableWidgetItem(f"{entry.car_value:,}"))
            self.table.setItem(row, 5, QTableWidgetItem(entry.tags))

    def _selected_entry(self) -> StockyardEntry | None:
        row = self.table.currentRow()
        if not (0 <= row < len(self._entries)):
            return None
        return self._entries[row]

    def _send_to_garage(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        self.selected_car = GarageCar.from_bytes(entry.raw_bytes)
        self.accept()

    def _import_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Car Build Card", "", "JSON Build Card (*.json)"
        )
        if not path:
            return
        try:
            car, label, tags, notes = import_car_build_card_json(Path(path))
            self._db.add_gt2_car(car, label=label, tags=tags, notes=notes)
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            logging.getLogger(__name__).warning("Stockyard JSON import failed for %s: %s", path, exc)
            QMessageBox.critical(self, "Import Failed", str(exc))
            return
        self._refresh()

    def _export_json(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Car Build Card", f"{entry.car_id or 'car'}.json", "JSON Build Card (*.json)"
        )
        if not path:
            return
        export_car_build_card_json(
            GarageCar.from_bytes(entry.raw_bytes),
            Path(path),
            label=entry.label,
            tags=entry.tags,
            notes=entry.notes,
        )
        QMessageBox.information(self, "Exported", f"Saved shareable build card to:\n{path}")

    def _delete_selected(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        self._db.delete_car(entry.id)
        self._refresh()
