"""Keyboard-first Quick Command Palette (Ctrl+K) for actions, tabs, and garage cars."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)


@dataclass(frozen=True)
class PaletteCommand:
    """One searchable action exposed inside the Command Palette."""

    label: str
    category: str
    action: Callable[[], None]


class CommandPaletteDialog(QDialog):
    """Lightweight Ctrl+K fuzzy-substring launcher."""

    def __init__(
        self,
        commands: list[PaletteCommand],
        title: str = "Command Palette",
        placeholder: str = "Type a command, tab, or car name...",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(520, 380)
        self._commands = commands

        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText(placeholder)
        self.search.textChanged.connect(self._refresh)
        self.search.installEventFilter(self)
        layout.addWidget(self.search)

        self.list_widget = QListWidget()
        self.list_widget.itemActivated.connect(self._run_selected)
        layout.addWidget(self.list_widget, 1)

        self._refresh("")
        self.search.setFocus()

    def _refresh(self, query: str) -> None:
        needle = query.strip().lower()
        self.list_widget.clear()
        for cmd in self._commands:
            hay = f"{cmd.category} {cmd.label}".lower()
            if needle and needle not in hay:
                continue
            item = QListWidgetItem(f"[{cmd.category}]  {cmd.label}")
            item.setData(Qt.ItemDataRole.UserRole, cmd)
            self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _run_selected(self, item: QListWidgetItem | None = None) -> None:
        target = item or self.list_widget.currentItem()
        if target is None:
            return
        cmd = target.data(Qt.ItemDataRole.UserRole)
        self.accept()
        if isinstance(cmd, PaletteCommand):
            cmd.action()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._run_selected()
            return
        super().keyPressEvent(event)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if obj is self.search and event.type() == event.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down and self.list_widget.count() > 0:
                self.list_widget.setCurrentRow(
                    min(self.list_widget.currentRow() + 1, self.list_widget.count() - 1)
                )
                return True
            if key == Qt.Key.Key_Up and self.list_widget.count() > 0:
                self.list_widget.setCurrentRow(max(self.list_widget.currentRow() - 1, 0))
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._run_selected()
                return True
        return super().eventFilter(obj, event)
