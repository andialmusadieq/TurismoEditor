"""Dialogs for Save Doctor diagnostics, Diff Preview, and Time-Machine Backup History."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.core.backups import (
    backup_folder_stats,
    list_snapshots,
    prune_snapshots,
    restore_snapshot,
)
from turismo_editor.games.base import DetectedSave, GameId
from turismo_editor.games.gt1.doctor import auto_fix_gt1_save, diagnose_gt1_save
from turismo_editor.games.gt1.models import GT1SaveData
from turismo_editor.games.gt2.doctor import auto_fix_gt2_save, diagnose_gt2_save
from turismo_editor.games.gt2.models import SaveData


class SaveDoctorDialog(QDialog):
    """Run GT1 or GT2 Save Doctor health checks and apply one-click safe repairs."""

    def __init__(
        self, save: SaveData | GT1SaveData, detected: DetectedSave, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Save Doctor — {detected.game_id.value} Health Check")
        self.resize(740, 420)
        self._save = save
        self._detected = detected
        self.did_fix = False

        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Severity", "Check", "Details", "Fixable"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        btns = QHBoxLayout()
        self.fix_btn = QPushButton("Auto-Fix Safe Issues")
        self.fix_btn.clicked.connect(self._run_auto_fix)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(self.fix_btn)
        btns.addStretch(1)
        btns.addWidget(close_btn)
        layout.addLayout(btns)
        self._refresh()

    def _refresh(self) -> None:
        if self._detected.game_id == GameId.GT1 and isinstance(self._save, GT1SaveData):
            issues = diagnose_gt1_save(self._save, self._detected)
        else:
            issues = diagnose_gt2_save(self._save, self._detected)
        self.table.setRowCount(len(issues))
        any_fixable = False
        for row, issue in enumerate(issues):
            self.table.setItem(row, 0, QTableWidgetItem(issue.severity.value.upper()))
            self.table.setItem(row, 1, QTableWidgetItem(issue.title))
            self.table.setItem(row, 2, QTableWidgetItem(issue.detail))
            self.table.setItem(row, 3, QTableWidgetItem("Yes" if issue.fixable else "No"))
            if issue.fixable and issue.code not in ("CRC32_MISMATCH", "EDC32_MISMATCH"):
                any_fixable = True
        self.fix_btn.setEnabled(any_fixable)

    def _run_auto_fix(self) -> None:
        if self._detected.game_id == GameId.GT1 and isinstance(self._save, GT1SaveData):
            actions = auto_fix_gt1_save(self._save)
        else:
            actions = auto_fix_gt2_save(self._save)
        if actions:
            self.did_fix = True
            QMessageBox.information(
                self,
                "Save Doctor Repairs Applied",
                "\n".join(f"• {a}" for a in actions) + "\n\nRemember to Save to write changes.",
            )
        else:
            QMessageBox.information(self, "Nothing to Fix", "No additional safe repairs were needed.")
        self._refresh()


class DiffPreviewDialog(QDialog):
    """Display human-readable pending changes before writing to disk."""

    def __init__(self, changes: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pending Changes (Diff Preview)")
        self.resize(620, 400)
        layout = QVBoxLayout(self)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        if changes:
            text.setPlainText("\n".join(f"• {line}" for line in changes))
        else:
            text.setPlainText("No unsaved differences compared to the loaded save.")
        layout.addWidget(text, 1)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class BackupHistoryDialog(QDialog):
    """Browse and restore Time-Machine backup snapshots for the current save file."""

    def __init__(self, save_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Time-Machine Backups — {save_path.name}")
        self.resize(640, 380)
        self._save_path = save_path
        self.restored = False

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Snapshots stored for: {save_path}"))
        self.stats_label = QLabel("")
        self.stats_label.setObjectName("secondaryLabel")
        layout.addWidget(self.stats_label)
        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget, 1)

        btns = QHBoxLayout()
        self.restore_btn = QPushButton("Restore Selected Snapshot")
        self.restore_btn.clicked.connect(self._restore_selected)
        self.prune_btn = QPushButton("Prune Old (Keep Baseline + 5)")
        self.prune_btn.clicked.connect(self._prune_old)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(self.restore_btn)
        btns.addWidget(self.prune_btn)
        btns.addStretch(1)
        btns.addWidget(close_btn)
        layout.addLayout(btns)
        self._refresh()

    def _refresh(self) -> None:
        self._snapshots = list_snapshots(self._save_path)
        count, total_bytes = backup_folder_stats(self._save_path)
        self.stats_label.setText(f"Total: {count} snapshot(s)  ·  {total_bytes / 1024:.1f} KB")
        self.list_widget.clear()
        for snap in self._snapshots:
            self.list_widget.addItem(snap.display_label)
        self.restore_btn.setEnabled(bool(self._snapshots))
        self.prune_btn.setEnabled(count > 6)

    def _prune_old(self) -> None:
        removed = prune_snapshots(self._save_path, max_backups=6)
        self._refresh()
        QMessageBox.information(self, "Pruned", f"Removed {removed} intermediate snapshot(s) (baseline + newest 5 kept).")

    def _restore_selected(self) -> None:
        row = self.list_widget.currentRow()
        if not (0 <= row < len(self._snapshots)):
            return
        snap = self._snapshots[row]
        reply = QMessageBox.warning(
            self,
            "Restore Snapshot",
            f"Restore backup from:\n{snap.display_label}\n\n"
            "A safety snapshot of the current file will be saved first.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        restore_snapshot(snap.backup_path, self._save_path)
        self.restored = True
        self.accept()
