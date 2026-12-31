"""Visual PS1 Memory Card Browser tab with animated icons and format conversion."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QHideEvent, QIcon, QImage, QPixmap, QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.containers.ps1_card import (
    ContainerFormat,
    PS1Container,
    PS1SaveEntry,
    create_blank_memory_card,
    open_ps1_container,
)
from turismo_editor.containers.ps1_icons import ICON_HEIGHT, ICON_WIDTH, decode_sc_header
from turismo_editor.core.i18n import tr
from turismo_editor.games.registry import GameRegistry
from turismo_editor.ui.theme import active_dpr
from turismo_editor.ui.widgets import BlockMapWidget

CARD_SAVE_FILTER = "Raw PS1 Card (*.mcr *.mcd *.srm *.mc);;DexDrive Card (*.gme)"


def _rgba_to_pixmap(rgba: bytes, size: int = 32) -> QPixmap:
    dpr = active_dpr()
    phys = max(1, round(size * dpr))
    img = QImage(rgba, ICON_WIDTH, ICON_HEIGHT, ICON_WIDTH * 4, QImage.Format.Format_RGBA8888)
    pm = QPixmap.fromImage(img).scaled(
        phys, phys, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
    )
    pm.setDevicePixelRatio(dpr)
    return pm


class CardBrowserTab(QWidget):
    """Memory card browser displaying PS1 blocks, icons, and card management tools."""

    def __init__(
        self,
        registry: GameRegistry,
        on_open_detected: Callable[[int], None],
        on_card_changed: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._registry = registry
        self._on_open_detected = on_open_detected
        self._on_card_changed = on_card_changed
        self._container: PS1Container | None = None
        self._icon_frames: dict[int, list[QIcon]] = {}
        self._anim_tick = 0
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(300)
        self._anim_timer.timeout.connect(self._advance_icons)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        self.summary_label = QLabel("No container loaded.")
        self.summary_label.setObjectName("secondaryLabel")
        root.addWidget(self.summary_label)

        self.block_map = BlockMapWidget()
        root.addWidget(self.block_map)

        actions = QHBoxLayout()
        self.convert_btn = QPushButton("Convert Card...")
        self.new_card_btn = QPushButton("New Blank Card...")
        self.copy_to_btn = QPushButton("Copy to Card...")
        self.delete_btn = QPushButton("Delete Save")
        self.export_btn = QPushButton("Export .mcs...")
        self.convert_btn.clicked.connect(self._convert_card)
        self.new_card_btn.clicked.connect(self._create_blank_card)
        self.copy_to_btn.clicked.connect(self._copy_entry_to_card)
        self.delete_btn.clicked.connect(self._delete_selected)
        self.export_btn.clicked.connect(self._export_selected)
        for btn in (
            self.convert_btn,
            self.new_card_btn,
            self.copy_to_btn,
            self.delete_btn,
            self.export_btn,
        ):
            actions.addWidget(btn)
        actions.addStretch(1)
        root.addLayout(actions)

        self.table = QTableWidget(0, 6)
        self.table.setIconSize(QSize(32, 32))
        self.table.setHorizontalHeaderLabels(["Icon / Title", "Game", "Serial", "Blocks", "Size", "XOR"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4, 5):
            self.table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        root.addWidget(self.table, 1)

        self._hint = QLabel("Tip: Double-click any GT1/GT2 row to jump directly to that slot.")
        self._hint.setObjectName("mutedLabel")
        root.addWidget(self._hint)
        self._set_card_buttons(False, False)

    def _set_card_buttons(self, loaded: bool, is_card: bool) -> None:
        self.convert_btn.setEnabled(loaded and is_card)
        self.copy_to_btn.setEnabled(loaded)
        self.delete_btn.setEnabled(loaded and is_card)
        self.export_btn.setEnabled(loaded)

    def _load_entry_icon(self, row: int, hdr: object | None, item: QTableWidgetItem) -> bool:
        frames = getattr(hdr, "icon_frames_rgba", None) if hdr is not None else None
        if not frames:
            return False
        icons = [QIcon(_rgba_to_pixmap(rgba)) for rgba in frames]
        self._icon_frames[row] = icons
        item.setIcon(icons[0])
        return len(icons) > 1

    def _row_meta_texts(self, entry: PS1SaveEntry, payload: bytes) -> tuple[str, str, str, str, str]:
        detected = self._registry.detect_entry(entry, payload) if payload else None
        badge = detected.game_id.value if detected else "PS1"
        blocks = ",".join(str(b) for b in entry.block_indices) if entry.block_indices else "Single"
        xor_text = "OK" if entry.dir_xor_valid else "INVALID"
        return (badge, entry.serial, blocks, f"{entry.payload_size:,} B", xor_text)

    def _populate_row(self, container: PS1Container, row: int, entry: PS1SaveEntry) -> bool:
        """Populate one memory card table row; returns True when its icon animates."""
        payload = container.read_entry_payload(entry.entry_index) if entry.payload_size > 0 else b""
        hdr = decode_sc_header(payload) if payload else None
        raw_title = hdr.title if hdr else ""
        title_item = QTableWidgetItem(raw_title or entry.filename or "(Untitled)")
        animated = self._load_entry_icon(row, hdr, title_item)

        self.table.setItem(row, 0, title_item)
        for col, text in enumerate(self._row_meta_texts(entry, payload), start=1):
            self.table.setItem(row, col, QTableWidgetItem(text))
        return animated

    def load(self, container: PS1Container) -> None:
        self._container = container
        self.block_map.set_container(container)
        self._icon_frames.clear()
        is_card = container.format in (ContainerFormat.MC, ContainerFormat.GME)
        free_blocks = len(container.free_block_indices()) if is_card else 0
        self.summary_label.setText(
            f"Format: {container.format.value}  |  Saves: {len(container.entries)}"
            + (f"  |  Free Blocks: {free_blocks} / 15" if is_card else "")
        )
        self._set_card_buttons(True, is_card)

        self.table.setRowCount(len(container.entries))
        has_animation = False
        for row, entry in enumerate(container.entries):
            if self._populate_row(container, row, entry):
                has_animation = True
        if has_animation and self.isVisible():
            self._anim_timer.start()
        else:
            self._anim_timer.stop()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if any(len(frames) > 1 for frames in self._icon_frames.values()):
            self._anim_timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        self._anim_timer.stop()
        super().hideEvent(event)

    def set_theme(self, theme: str) -> None:
        self.block_map.set_theme(theme)

    def set_language(self, lang: str) -> None:
        self.convert_btn.setText(tr("mc_convert", lang))
        self.new_card_btn.setText(tr("mc_new_card", lang))
        self.copy_to_btn.setText(tr("mc_copy_to", lang))
        self.delete_btn.setText(tr("mc_delete", lang))
        self.export_btn.setText(tr("mc_export_mcs", lang))
        self._hint.setText(tr("mc_tip", lang))

    def _advance_icons(self) -> None:
        self._anim_tick += 1
        for row, icons in self._icon_frames.items():
            if len(icons) > 1:
                item = self.table.item(row, 0)
                if item is not None:
                    item.setIcon(icons[self._anim_tick % len(icons)])

    def _selected_entry_index(self) -> int | None:
        row = self.table.currentRow()
        if self._container is None or not (0 <= row < len(self._container.entries)):
            return None
        return self._container.entries[row].entry_index

    def _on_double_click(self, row: int, _col: int) -> None:
        if self._container is None or not (0 <= row < len(self._container.entries)):
            return
        self._on_open_detected(self._container.entries[row].entry_index)

    def _convert_card(self) -> None:
        if self._container is None:
            return
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "Convert Memory Card", "", CARD_SAVE_FILTER
        )
        if not path:
            return
        out_path = Path(path)
        target = ContainerFormat.GME if out_path.suffix.lower() == ".gme" or "gme" in selected_filter.lower() else ContainerFormat.MC
        try:
            self._container.export_converted_card(out_path, target)
        except (OSError, ValueError) as exc:
            logging.getLogger(__name__).warning("Card conversion failed: %s", exc)
            QMessageBox.critical(self, "Conversion Failed", str(exc))
            return
        QMessageBox.information(self, "Converted", f"Saved {target.value} card to:\n{out_path}")

    def _create_blank_card(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Create Blank PS1 Memory Card", "blank_card.mcr", "Raw PS1 Card (*.mcr *.mcd *.srm *.mc)"
        )
        if not path:
            return
        card = create_blank_memory_card(Path(path))
        card.save_to_path(create_backup=False)
        QMessageBox.information(self, "Created", f"Created blank 128 KB PS1 memory card:\n{path}")

    def _copy_entry_to_card(self) -> None:
        entry_idx = self._selected_entry_index()
        if self._container is None or entry_idx is None:
            return
        dest_path, _ = QFileDialog.getOpenFileName(
            self, "Select Destination Memory Card", "", "PS1 Cards (*.mcr *.mcd *.srm *.mc *.gme)"
        )
        if not dest_path:
            return
        try:
            dest = open_ps1_container(dest_path)
            allocated = self._container.copy_entry_to(dest, entry_idx)
            dest.save_to_path(create_backup=True)
        except (OSError, ValueError) as exc:
            logging.getLogger(__name__).warning("Card copy failed: %s", exc)
            QMessageBox.critical(self, "Copy Failed", str(exc))
            return
        QMessageBox.information(
            self,
            "Copied",
            f"Copied save into blocks {allocated} of:\n{dest_path}\n(.bak backup created)",
        )

    def _delete_selected(self) -> None:
        entry_idx = self._selected_entry_index()
        if self._container is None or entry_idx is None:
            return
        entry = self._container.get_entry(entry_idx)
        reply = QMessageBox.warning(
            self,
            "Delete Save From Card",
            f"Free blocks {entry.block_indices} for '{entry.filename}'?\n"
            "(Takes effect on disk when you click Save.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._container.delete_entry(entry_idx)
        self.load(self._container)
        self._on_card_changed()

    def _export_selected(self) -> None:
        entry_idx = self._selected_entry_index()
        if self._container is None or entry_idx is None:
            return
        entry = self._container.get_entry(entry_idx)
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Save as .mcs", f"{entry.filename or 'ps1_save'}.mcs", "PS1 Single Save (*.mcs)"
        )
        if not path:
            return
        try:
            self._container.export_entry_mcs(Path(path), entry_idx)
        except (OSError, ValueError) as exc:
            logging.getLogger(__name__).warning("Export .mcs failed: %s", exc)
            QMessageBox.critical(self, "Export Failed", str(exc))
            return
        QMessageBox.information(self, "Exported", f"Exported .mcs to:\n{path}")
