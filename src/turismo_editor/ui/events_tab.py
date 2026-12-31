"""GT Mode Events (248) and Arcade Tracks (21) editor using QTableView + delegates."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QRectF,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.core.i18n import tr
from turismo_editor.games.gt2.models import (
    ARCADE_TRACK_COUNT,
    EVENT_COUNT,
    ArcadeCompletion,
    EventResult,
    SaveData,
)
from turismo_editor.games.gt2.profiles import SaveProfile
from turismo_editor.ui.theme import ThemePalette, get_palette

_INVALID_INDEX = QModelIndex()

EVENT_RESULT_OPTIONS: tuple[tuple[str, int], ...] = (
    ("None", int(EventResult.NONE)),
    ("1st", int(EventResult.FIRST)),
    ("2nd", int(EventResult.SECOND)),
    ("3rd", int(EventResult.THIRD)),
    ("4th", int(EventResult.FOURTH)),
    ("5th", int(EventResult.FIFTH)),
    ("6th", int(EventResult.SIXTH)),
)

ARCADE_RESULT_OPTIONS: tuple[tuple[str, int], ...] = (
    ("None", int(ArcadeCompletion.NONE)),
    ("Easy", int(ArcadeCompletion.EASY)),
    ("Normal", int(ArcadeCompletion.NORMAL)),
    ("Difficult", int(ArcadeCompletion.DIFFICULT)),
)


def _event_badge_colors(p: ThemePalette) -> dict[int, tuple[str, str, str]]:
    return {
        0: (p.event_none_bg, p.event_none_fg, p.event_none_brd),
        1: (p.medal_gold_bg, p.medal_gold_fg, p.medal_gold_brd),
        2: (p.medal_silver_bg, p.medal_silver_fg, p.medal_silver_brd),
        3: (p.medal_bronze_bg, p.medal_bronze_fg, p.medal_bronze_brd),
        4: (p.event_mid_bg, p.event_mid_fg, p.event_mid_brd),
        5: (p.event_mid_bg, p.event_mid_fg, p.event_mid_brd),
        6: (p.event_last_bg, p.event_last_fg, p.event_last_brd),
    }


def _arcade_badge_colors(p: ThemePalette) -> dict[int, tuple[str, str, str]]:
    return {
        0: (p.event_none_bg, p.event_none_fg, p.event_none_brd),
        1: (p.pill_ok_bg, p.pill_ok_fg, p.pill_ok_brd),
        2: (p.pill_info_bg, p.pill_info_fg, p.pill_info_brd),
        4: (p.pill_accent_bg, p.pill_accent_fg, p.pill_accent_brd),
    }


class _BadgeComboDelegate(QStyledItemDelegate):
    """Paints flat GT2 medal/difficulty pills synced to the active ThemePalette."""

    def __init__(
        self,
        options: tuple[tuple[str, int], ...],
        color_builder: Callable[[ThemePalette], dict[int, tuple[str, str, str]]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._options = options
        self._label_by_val = {val: text for text, val in options}
        self._color_builder = color_builder
        self._palette = get_palette("dark")
        self._color_map = self._color_builder(self._palette)

    def set_theme(self, theme: str) -> None:
        self._palette = get_palette(theme)
        self._color_map = self._color_builder(self._palette)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        val = int(index.data(Qt.ItemDataRole.EditRole) or 0)
        text = self._label_by_val.get(val, str(val))
        bg, fg, brd = self._color_map.get(
            val,
            (self._palette.pill_neutral_bg, self._palette.pill_neutral_fg, self._palette.pill_neutral_brd),
        )

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pill_w = min(option.rect.width() - 16.0, 92.0)
        pill_h = min(option.rect.height() - 8.0, 22.0)
        rect = QRectF(
            option.rect.x() + (option.rect.width() - pill_w) / 2.0,
            option.rect.y() + (option.rect.height() - pill_h) / 2.0,
            pill_w,
            pill_h,
        )
        painter.setBrush(QColor(bg))
        painter.setPen(QPen(QColor(brd), 1.2))
        painter.drawRoundedRect(rect, 2.0, 2.0)
        painter.setPen(QColor(fg))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def createEditor(self, parent: QWidget, _option: QStyleOptionViewItem, _index: QModelIndex) -> QWidget:
        combo = QComboBox(parent)
        for text, val in self._options:
            combo.addItem(text, val)
        return combo

    def setEditorData(self, editor: QWidget, index: QModelIndex) -> None:
        if isinstance(editor, QComboBox):
            val = int(index.data(Qt.ItemDataRole.EditRole) or 0)
            pos = editor.findData(val)
            editor.setCurrentIndex(pos if pos >= 0 else 0)
            editor.showPopup()

    def setModelData(self, editor: QWidget, model: Any, index: QModelIndex) -> None:
        if isinstance(editor, QComboBox):
            model.setData(index, int(editor.currentData()), Qt.ItemDataRole.EditRole)


class _EventsTableModel(QAbstractTableModel):
    """Virtual table model for all 248 GT Mode events."""

    def __init__(self, on_changed: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_changed = on_changed
        self._palette = get_palette("dark")
        self.values: list[int] = [0] * EVENT_COUNT
        self.labels: list[str] = [f"Event #{i:03d}" for i in range(EVENT_COUNT)]
        self.is_mapped: list[bool] = [False] * EVENT_COUNT
        self._name_map = {val: text for text, val in EVENT_RESULT_OPTIONS}

    def set_theme(self, theme: str) -> None:
        self._palette = get_palette(theme)
        self.dataChanged.emit(self.index(0, 0), self.index(EVENT_COUNT - 1, 1), [Qt.ItemDataRole.ForegroundRole])

    def rowCount(self, _parent: QModelIndex = _INVALID_INDEX) -> int:
        return EVENT_COUNT

    def columnCount(self, _parent: QModelIndex = _INVALID_INDEX) -> int:
        return 3

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return ("#", "Event Label", "Best Result")[section]
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        base = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 2:
            return base | Qt.ItemFlag.ItemIsEditable
        return base

    def _display_value(self, row: int, col: int) -> str:
        if col == 0:
            return f"{row:03d}"
        if col == 1:
            return self.labels[row]
        return self._name_map.get(self.values[row], str(self.values[row]))

    def _foreground_color(self, row: int, col: int) -> QColor:
        muted = col == 0 or (col == 1 and not self.is_mapped[row])
        return QColor(self._palette.text_muted if muted else self._palette.text_primary)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return self._display_value(row, col)
        if role == Qt.ItemDataRole.EditRole and col == 2:
            return self.values[row]
        if role == Qt.ItemDataRole.ForegroundRole:
            return self._foreground_color(row, col)
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (0, 2):
            return int(Qt.AlignmentFlag.AlignCenter)
        return None

    def setData(self, index: QModelIndex, value: Any, role: int = Qt.ItemDataRole.EditRole) -> bool:
        if index.isValid() and index.column() == 2 and role == Qt.ItemDataRole.EditRole:
            row = index.row()
            new_val = int(value)
            if self.values[row] != new_val:
                self.values[row] = new_val
                self.dataChanged.emit(index, index, [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole])
                self._on_changed()
            return True
        return False

    def set_values(self, vals: list[int]) -> None:
        self.beginResetModel()
        self.values = [int(vals[i]) if i < len(vals) else 0 for i in range(EVENT_COUNT)]
        self.endResetModel()

    def set_labels(self, labels: list[str], mapped_flags: list[bool]) -> None:
        self.labels = labels
        self.is_mapped = mapped_flags
        self.dataChanged.emit(
            self.index(0, 1),
            self.index(EVENT_COUNT - 1, 1),
            [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ForegroundRole],
        )


class _EventsFilterProxy(QSortFilterProxyModel):
    """Text + completion-status filter proxy for GT2 events."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._mode = "all"

    def set_mode(self, mode: str) -> None:
        if self._mode == mode:
            return
        if hasattr(self, "beginFilterChange") and hasattr(self, "endFilterChange"):
            self.beginFilterChange()
            self._mode = mode
            self.endFilterChange()
        else:
            self._mode = mode
            self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        if isinstance(model, _EventsTableModel):
            val = model.values[source_row]
            if self._mode == "completed" and val == 0:
                return False
            if self._mode == "empty" and val != 0:
                return False
            if self._mode == "won" and val != 1:
                return False
            if self._mode == "named" and not model.is_mapped[source_row]:
                return False
        return super().filterAcceptsRow(source_row, source_parent)


class _ArcadeTableModel(QAbstractTableModel):
    """Virtual model for all 21 Arcade Mode tracks."""

    def __init__(self, on_changed: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_changed = on_changed
        self.values: list[int] = [0] * ARCADE_TRACK_COUNT
        self.labels: list[str] = [f"Track #{i:02d}" for i in range(ARCADE_TRACK_COUNT)]
        self._name_map = {val: text for text, val in ARCADE_RESULT_OPTIONS}

    def rowCount(self, _parent: QModelIndex = _INVALID_INDEX) -> int:
        return ARCADE_TRACK_COUNT

    def columnCount(self, _parent: QModelIndex = _INVALID_INDEX) -> int:
        return 2

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return ("Track", "Best Completion")[section]
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        base = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        return base | Qt.ItemFlag.ItemIsEditable if index.column() == 1 else base

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return self.labels[row] if col == 0 else self._name_map.get(self.values[row], str(self.values[row]))
        if role == Qt.ItemDataRole.EditRole and col == 1:
            return self.values[row]
        return None

    def setData(self, index: QModelIndex, value: Any, role: int = Qt.ItemDataRole.EditRole) -> bool:
        if index.isValid() and index.column() == 1 and role == Qt.ItemDataRole.EditRole:
            row = index.row()
            new_val = int(value)
            if self.values[row] != new_val:
                self.values[row] = new_val
                self.dataChanged.emit(index, index, [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole])
                self._on_changed()
            return True
        return False

    def set_values(self, vals: list[int]) -> None:
        self.beginResetModel()
        self.values = [int(vals[i]) if i < len(vals) else 0 for i in range(ARCADE_TRACK_COUNT)]
        self.endResetModel()

    def set_labels(self, labels: list[str]) -> None:
        self.labels = labels
        self.dataChanged.emit(self.index(0, 0), self.index(ARCADE_TRACK_COUNT - 1, 0), [Qt.ItemDataRole.DisplayRole])


class EventsTab(QWidget):
    """High-speed GT Mode Events (248) and Arcade Tracks (21) editor."""

    def __init__(
        self,
        on_dirty: Callable[[], None],
        on_import_events_requested: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_dirty = on_dirty
        self._on_import_events_requested = on_import_events_requested
        self._events_model = _EventsTableModel(self._on_dirty, self)
        self._events_proxy = _EventsFilterProxy(self)
        self._events_proxy.setSourceModel(self._events_model)
        self._events_proxy.setFilterKeyColumn(-1)
        self._events_proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

        self._arcade_model = _ArcadeTableModel(self._on_dirty, self)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_events_subtab(), f"GT Mode Events ({EVENT_COUNT})")
        self._tabs.addTab(self._build_arcade_subtab(), f"Arcade Tracks ({ARCADE_TRACK_COUNT})")
        root.addWidget(self._tabs, 1)

    def _build_events_subtab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(8)

        # Honest status banner explaining unmapped event indices
        self._mapping_banner = QFrame()
        self._mapping_banner.setObjectName("infoBanner")
        b_lay = QHBoxLayout(self._mapping_banner)
        b_lay.setContentsMargins(10, 7, 10, 7)
        self._mapping_text = QLabel("")
        self._mapping_text.setObjectName("infoBannerText")
        self._mapping_text.setWordWrap(True)
        b_lay.addWidget(self._mapping_text, 1)
        self._import_btn: QPushButton | None = None
        if self._on_import_events_requested is not None:
            self._import_btn = QPushButton("Import Event Names...")
            self._import_btn.setObjectName("miniBtn")
            self._import_btn.clicked.connect(self._on_import_events_requested)
            b_lay.addWidget(self._import_btn)
        layout.addWidget(self._mapping_banner)

        controls = QHBoxLayout()
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Search events by index, name, or result...")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.textChanged.connect(self._events_proxy.setFilterFixedString)
        self.status_filter = QComboBox()
        self.status_filter.addItem("Show: All (248)", "all")
        self.status_filter.addItem("Show: Has Result", "completed")
        self.status_filter.addItem("Show: 1st Place", "won")
        self.status_filter.addItem("Show: Not Attempted", "empty")
        self.status_filter.addItem("Show: Named Only", "named")
        self.status_filter.currentIndexChanged.connect(
            lambda _=0: self._events_proxy.set_mode(str(self.status_filter.currentData()))
        )
        self._all_1st_btn = QPushButton("Set Visible 1st")
        self._all_none_btn = QPushButton("Clear Visible")
        self._all_1st_btn.clicked.connect(lambda: self._fill_visible_events(int(EventResult.FIRST)))
        self._all_none_btn.clicked.connect(lambda: self._fill_visible_events(int(EventResult.NONE)))
        controls.addWidget(self.filter_edit, 1)
        controls.addWidget(self.status_filter)
        controls.addWidget(self._all_1st_btn)
        controls.addWidget(self._all_none_btn)
        layout.addLayout(controls)

        self.events_view = QTableView()
        self.events_view.setModel(self._events_proxy)
        self.events_view.setAlternatingRowColors(True)
        self.events_view.verticalHeader().setVisible(False)
        self.events_view.verticalHeader().setDefaultSectionSize(31)
        self.events_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.events_view.setEditTriggers(QAbstractItemView.EditTrigger.AllEditTriggers)
        self.events_view.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.events_view.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.events_view.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.events_view.setColumnWidth(2, 124)
        self._events_delegate = _BadgeComboDelegate(EVENT_RESULT_OPTIONS, _event_badge_colors, self.events_view)
        self.events_view.setItemDelegateForColumn(2, self._events_delegate)
        layout.addWidget(self.events_view, 1)
        self._refresh_mapping_banner(0)
        return widget

    def _build_arcade_subtab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        controls = QHBoxLayout()
        self._all_hard_btn = QPushButton("Set All Difficult")
        self._all_clear_arcade_btn = QPushButton("Clear All Arcade")
        self._all_hard_btn.clicked.connect(lambda: self._fill_all_arcade(int(ArcadeCompletion.DIFFICULT)))
        self._all_clear_arcade_btn.clicked.connect(lambda: self._fill_all_arcade(int(ArcadeCompletion.NONE)))
        controls.addWidget(self._all_hard_btn)
        controls.addWidget(self._all_clear_arcade_btn)
        controls.addStretch(1)
        layout.addLayout(controls)

        self.arcade_view = QTableView()
        self.arcade_view.setModel(self._arcade_model)
        self.arcade_view.setAlternatingRowColors(True)
        self.arcade_view.verticalHeader().setVisible(False)
        self.arcade_view.verticalHeader().setDefaultSectionSize(33)
        self.arcade_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.arcade_view.setEditTriggers(QAbstractItemView.EditTrigger.AllEditTriggers)
        self.arcade_view.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.arcade_view.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.arcade_view.setColumnWidth(1, 132)
        self._arcade_delegate = _BadgeComboDelegate(ARCADE_RESULT_OPTIONS, _arcade_badge_colors, self.arcade_view)
        self.arcade_view.setItemDelegateForColumn(1, self._arcade_delegate)
        layout.addWidget(self.arcade_view, 1)
        return widget

    def _refresh_mapping_banner(self, mapped_count: int) -> None:
        if mapped_count == 0:
            self._mapping_text.setText(
                "0 / 248 event names mapped in this profile. GT2 stores only 4-bit race results in saves "
                "(no verified public 0–247 index table without GT2.VOL). Import a verified event CSV/JSON "
                "via Profile Extractor to display category & race names."
            )
            self._mapping_banner.setVisible(True)
        elif mapped_count < EVENT_COUNT:
            self._mapping_text.setText(
                f"{mapped_count} / {EVENT_COUNT} event names mapped in active profile. Unmapped indices remain shown by slot number."
            )
            self._mapping_banner.setVisible(True)
        else:
            self._mapping_banner.setVisible(False)

    def set_theme(self, theme: str) -> None:
        self._events_model.set_theme(theme)
        self._events_delegate.set_theme(theme)
        self._arcade_delegate.set_theme(theme)
        self.events_view.viewport().update()
        self.arcade_view.viewport().update()

    def set_language(self, lang: str) -> None:
        self._tabs.setTabText(0, tr("ev_tab_events", lang))
        self._tabs.setTabText(1, tr("ev_tab_arcade", lang))
        self.filter_edit.setPlaceholderText(tr("ev_search", lang))
        self._all_1st_btn.setText(tr("ev_set_visible", lang))
        self._all_none_btn.setText(tr("ev_clear_visible", lang))
        self._all_hard_btn.setText(tr("ev_all_hard", lang))
        self._all_clear_arcade_btn.setText(tr("ev_clear_arcade", lang))
        if self._import_btn is not None:
            self._import_btn.setText(tr("ev_import_btn", lang))

    def _fill_visible_events(self, result: int) -> None:
        changed = False
        for row in range(self._events_proxy.rowCount()):
            src_row = self._events_proxy.mapToSource(self._events_proxy.index(row, 0)).row()
            if self._events_model.values[src_row] != result:
                self._events_model.values[src_row] = result
                changed = True
        if changed:
            self._events_model.dataChanged.emit(
                self._events_model.index(0, 2),
                self._events_model.index(EVENT_COUNT - 1, 2),
                [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole],
            )
            self._on_dirty()

    def _fill_all_arcade(self, result: int) -> None:
        self._arcade_model.values = [result] * ARCADE_TRACK_COUNT
        self._arcade_model.dataChanged.emit(
            self._arcade_model.index(0, 1),
            self._arcade_model.index(ARCADE_TRACK_COUNT - 1, 1),
            [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole],
        )
        self._on_dirty()

    def update_profile(self, profile: SaveProfile) -> None:
        labels: list[str] = []
        mapped: list[bool] = []
        for i in range(EVENT_COUNT):
            entry = profile.events.get(str(i))
            has_name = bool(entry and entry.get("name"))
            mapped.append(has_name)
            labels.append(profile.get_event_label(i))
        self._events_model.set_labels(labels, mapped)
        self._refresh_mapping_banner(sum(1 for m in mapped if m))
        self._arcade_model.set_labels([profile.get_arcade_track_name(i) for i in range(ARCADE_TRACK_COUNT)])

    def load(self, save: SaveData, profile: SaveProfile | None) -> None:
        self._events_model.set_values(save.event_results)
        self._arcade_model.set_values(save.arcade_results)
        if profile is not None:
            self.update_profile(profile)

    def apply_to(self, save: SaveData) -> None:
        save.event_results = list(self._events_model.values)
        save.arcade_results = list(self._arcade_model.values)
