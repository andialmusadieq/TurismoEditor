"""Reusable GT2 Pause Menu / Spec Sheet widgets: StatCard, StatusPill, WelcomeDropZone, BlockMap, GearChart, Toast."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.containers.ps1_card import PS1Container
from turismo_editor.core.i18n import tr
from turismo_editor.ui.theme import ThemePalette, draw_app_emblem, get_palette


def _resolve_accent_hex(p: ThemePalette, accent_role: str) -> str:
    roles = {
        "accent": p.accent,
        "blue": p.accent_blue,
        "amber": p.amber,
        "orange": p.orange,
        "harbor": p.harbor,
        "success": p.success,
        "gold": p.gold,
    }
    return roles.get(accent_role, accent_role)


class StatCard(QFrame):
    """KPI card with GT2 accent stripe and live theme support."""

    def __init__(
        self,
        label: str,
        value: str = "-",
        subtitle: str = "",
        accent: str = "accent",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setMinimumHeight(86)
        self._accent_role = accent
        self._theme = "dark"

        root = QVBoxLayout(self)
        root.setContentsMargins(13, 11, 13, 10)
        root.setSpacing(2)

        top = QHBoxLayout()
        self._bar = QFrame()
        self._bar.setFixedSize(4, 13)
        self._label = QLabel(label.upper())
        top.addWidget(self._bar)
        top.addWidget(self._label)
        top.addStretch(1)
        root.addLayout(top)

        self._value = QLabel(value)
        val_font = QFont("Segoe UI", 17, QFont.Weight.Bold)
        val_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self._value.setFont(val_font)
        self._value.setStyleSheet("border: none; background: transparent;")
        root.addWidget(self._value)

        self._subtitle = QLabel(subtitle)
        root.addWidget(self._subtitle)
        self.set_theme("dark")

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        p = get_palette(theme)
        bar_hex = _resolve_accent_hex(p, self._accent_role)
        self._bar.setStyleSheet(f"background-color: {bar_hex}; border-radius: 1px; border: none;")
        self._label.setStyleSheet(
            f"font-size: 10px; font-weight: 700; letter-spacing: 0.8px; "
            f"color: {p.text_secondary}; border: none; background: transparent;"
        )
        self._value.setStyleSheet(
            f"color: {p.text_primary}; border: none; background: transparent;"
        )
        self._subtitle.setStyleSheet(
            f"font-size: 11px; color: {p.text_muted}; border: none; background: transparent;"
        )

    def set_value(self, value: str, subtitle: str | None = None) -> None:
        self._value.setText(value)
        if subtitle is not None:
            self._subtitle.setText(subtitle)


class StatusPill(QLabel):
    """Compact sharp-edged status badge ('CRC OK', 'GT2', 'US', etc.) synchronized with theme."""

    def __init__(self, text: str = "", kind: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._theme = "dark"
        self._kind = kind
        self.set_state(text, kind)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._apply_style()

    def set_state(self, text: str, kind: str = "neutral") -> None:
        self.setText(text)
        self._kind = kind
        self._apply_style()

    def _apply_style(self) -> None:
        p = get_palette(self._theme)
        colors = {
            "ok": (p.pill_ok_bg, p.pill_ok_fg, p.pill_ok_brd),
            "warn": (p.pill_warn_bg, p.pill_warn_fg, p.pill_warn_brd),
            "error": (p.pill_error_bg, p.pill_error_fg, p.pill_error_brd),
            "accent": (p.pill_accent_bg, p.pill_accent_fg, p.pill_accent_brd),
            "info": (p.pill_info_bg, p.pill_info_fg, p.pill_info_brd),
            "neutral": (p.pill_neutral_bg, p.pill_neutral_fg, p.pill_neutral_brd),
        }
        bg, fg, brd = colors.get(self._kind, colors["neutral"])
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {brd}; "
            "border-radius: 2px; padding: 2px 9px; font-size: 11px; font-weight: 700; letter-spacing: 0.4px;"
        )


class ToastBanner(QLabel):
    """Non-blocking theme-aware feedback banner docked near the top of the workspace."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setVisible(False)
        self.setWordWrap(True)
        self._theme = "dark"
        self._kind = "ok"
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self.setVisible(False))

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        if self.isVisible():
            self._apply_style()

    def _apply_style(self) -> None:
        p = get_palette(self._theme)
        styles = {
            "ok": (p.pill_ok_bg, p.pill_ok_fg, p.pill_ok_brd),
            "warn": (p.pill_warn_bg, p.pill_warn_fg, p.pill_warn_brd),
            "error": (p.pill_error_bg, p.pill_error_fg, p.pill_error_brd),
            "info": (p.pill_info_bg, p.pill_info_fg, p.pill_info_brd),
        }
        bg, fg, brd = styles.get(self._kind, styles["ok"])
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {brd}; "
            f"border-left: 4px solid {brd}; border-radius: 2px; padding: 7px 13px; font-weight: 600;"
        )

    def show_message(self, text: str, kind: str = "ok", duration_ms: int = 3200) -> None:
        self._kind = kind
        self._apply_style()
        self.setText(text)
        self.setVisible(True)
        self._timer.start(duration_ms)


class WelcomeDropZone(QWidget):
    """GT2 Heritage empty-state landing screen with drag-and-drop card and recent saves."""

    def __init__(
        self,
        on_open_clicked: Callable[[], None],
        on_new_card_clicked: Callable[[], None],
        on_recent_clicked: Callable[[Path], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_recent_clicked = on_recent_clicked
        self._theme = "dark"
        self._lang = "en"
        self._recent_hdr: QLabel | None = None
        self._recent_paths: list[Path] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(36, 28, 36, 28)
        outer.addStretch(1)

        card = QFrame()
        card.setObjectName("dropZone")
        card.setMaximumWidth(640)
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(40, 34, 40, 32)
        card_lay.setSpacing(12)
        card_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        logo = QLabel()
        logo.setPixmap(draw_app_emblem(76))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet("border: none; background: transparent;")
        card_lay.addWidget(logo)

        self._title = QLabel("TURISMO EDITOR")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_lay.addWidget(self._title)

        self._edition = QLabel("GRAN TURISMO 1 & 2  ·  PS1 SAVE TOOLKIT")
        self._edition.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_lay.addWidget(self._edition)

        self._sub = QLabel(
            "Drag & drop a Gran Turismo 1 or Gran Turismo 2 PS1 save file here\n"
            "(.mcr, .mcd, .srm, .mc, .gme, .mcs, .sc, .psv)"
        )
        self._sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_lay.addWidget(self._sub)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self._open_btn = QPushButton(tr("welcome_open", self._lang))
        self._open_btn.setObjectName("primaryBtn")
        self._open_btn.setMinimumHeight(36)
        self._open_btn.clicked.connect(on_open_clicked)
        self._new_btn = QPushButton(tr("welcome_new_card", self._lang))
        self._new_btn.setMinimumHeight(36)
        self._new_btn.clicked.connect(on_new_card_clicked)
        btns.addStretch(1)
        btns.addWidget(self._open_btn)
        btns.addWidget(self._new_btn)
        btns.addStretch(1)
        card_lay.addSpacing(6)
        card_lay.addLayout(btns)

        self._recent_wrap = QWidget()
        self._recent_wrap.setStyleSheet("border: none; background: transparent;")
        self._recent_lay = QVBoxLayout(self._recent_wrap)
        self._recent_lay.setContentsMargins(0, 14, 0, 0)
        self._recent_lay.setSpacing(5)
        card_lay.addWidget(self._recent_wrap)

        center_row = QHBoxLayout()
        center_row.addStretch(1)
        center_row.addWidget(card, 1)
        center_row.addStretch(1)
        outer.addLayout(center_row)
        outer.addStretch(2)
        self.set_theme("dark")

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        p = get_palette(theme)
        self._title.setStyleSheet(
            f"font-size: 24px; font-weight: 800; letter-spacing: 1.6px; "
            f"color: {p.text_primary}; border: none; background: transparent;"
        )
        self._edition.setStyleSheet(
            f"font-size: 10px; font-weight: 700; letter-spacing: 1.4px; "
            f"color: {p.amber}; border: none; background: transparent;"
        )
        self._sub.setStyleSheet(
            f"color: {p.text_secondary}; font-size: 13px; border: none; background: transparent;"
        )
        if self._recent_hdr is not None:
            self._recent_hdr.setStyleSheet(
                f"font-size: 10px; font-weight: 700; letter-spacing: 1.0px; "
                f"color: {p.text_muted}; border: none; background: transparent;"
            )

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self._edition.setText(tr("welcome_edition", lang))
        self._sub.setText(tr("welcome_sub", lang))
        self._open_btn.setText(tr("welcome_open", lang))
        self._new_btn.setText(tr("welcome_new_card", lang))
        if self._recent_hdr is not None:
            self._recent_hdr.setText(tr("welcome_recent", lang))

    def set_recent_files(self, paths: list[Path]) -> None:
        self._recent_paths = list(paths)
        while self._recent_lay.count():
            item = self._recent_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._recent_hdr = None
        if not paths:
            self._recent_wrap.setVisible(False)
            return
        self._recent_wrap.setVisible(True)
        p = get_palette(self._theme)
        hdr = QLabel(tr("welcome_recent", self._lang))
        hdr.setStyleSheet(
            f"font-size: 10px; font-weight: 700; letter-spacing: 1.0px; "
            f"color: {p.text_muted}; border: none; background: transparent;"
        )
        hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._recent_hdr = hdr
        self._recent_lay.addWidget(hdr)
        for path in paths[:5]:
            btn = QPushButton(f"{path.name}   —   {path.parent.name}")
            btn.setToolTip(str(path))
            btn.clicked.connect(lambda _=False, target=path: self._on_recent_clicked(target))
            self._recent_lay.addWidget(btn)


_CHAIN_COLORS = (
    "#D41628",  # Racing Red
    "#777EA4",  # PS1 Steel-Periwinkle
    "#37B57E",  # Racing Green
    "#EAB348",  # Caution Amber
    "#5E88C9",  # Cobalt Steel
    "#E07B42",  # Orange
    "#B85C7A",  # Muted Rose
    "#8FA842",  # Olive
)


class BlockMapWidget(QWidget):
    """Visual 15-block PS1 Memory Card allocation & linked-list chain map."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._container: PS1Container | None = None
        self._theme = "dark"
        self.setFixedHeight(68)
        self.setMouseTracking(True)

    def set_container(self, container: PS1Container | None) -> None:
        self._container = container
        self.update()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def _block_info(self) -> dict[int, tuple[str, str, str]]:
        info: dict[int, tuple[str, str, str]] = {}
        if self._container is None:
            return info
        for idx, entry in enumerate(self._container.entries):
            color = _CHAIN_COLORS[idx % len(_CHAIN_COLORS)]
            for pos, blk in enumerate(entry.block_indices):
                tag = f"{idx + 1}.{pos + 1}"
                tip = f"Block {blk}: {entry.serial} ({entry.filename}) — part {pos + 1}/{len(entry.block_indices)}"
                info[blk] = (color, tag, tip)
        return info

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = get_palette(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        gap = 4.0
        cell_w = max(20.0, (w - gap * 14) / 15.0)
        info = self._block_info()
        alpha = 72 if self._theme == "dark" else 42

        for blk in range(1, 16):
            x = (blk - 1) * (cell_w + gap)
            rect = QRectF(x, 18.0, cell_w, h - 22.0)
            if blk in info:
                color_hex, tag, _ = info[blk]
                c = QColor(color_hex)
                fill = QColor(c.red(), c.green(), c.blue(), alpha)
                painter.setBrush(fill)
                painter.setPen(QPen(c, 1.6))
                painter.drawRoundedRect(rect, 2, 2)
                painter.setPen(QColor(p.text_primary))
                painter.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, tag)
            else:
                painter.setBrush(QColor(p.bg_input))
                painter.setPen(QPen(QColor(p.border), 1.0))
                painter.drawRoundedRect(rect, 2, 2)
                painter.setPen(QColor(p.text_muted))
                painter.setFont(QFont("Segoe UI", 8))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "FREE")

            painter.setPen(QColor(p.text_muted))
            painter.setFont(QFont("Consolas", 8))
            painter.drawText(QRectF(x, 0, cell_w, 16), Qt.AlignmentFlag.AlignCenter, f"B{blk}")

        painter.end()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._container is None:
            return
        w = self.width()
        gap = 4.0
        cell_w = max(20.0, (w - gap * 14) / 15.0)
        blk = int(event.position().x() // (cell_w + gap)) + 1
        info = self._block_info()
        if blk in info:
            self.setToolTip(info[blk][2])
        elif 1 <= blk <= 15:
            self.setToolTip(f"Block {blk}: Free")


class GearChartWidget(QWidget):
    """Lightweight sharp horizontal bar visualization of gear ratios."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ratios: list[tuple[str, int]] = []
        self._theme = "dark"
        self.setMinimumHeight(130)

    def set_ratios(self, ratios: list[tuple[str, int]]) -> None:
        self._ratios = ratios
        self.update()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = get_palette(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        active = [(lbl, val) for lbl, val in self._ratios if val > 0]
        if not active:
            painter.setPen(QColor(p.text_muted))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No non-zero gear ratios")
            painter.end()
            return

        max_val = max(val for _, val in active) or 1
        row_h = min(22.0, max(14.0, (self.height() - 8.0) / max(1, len(active))))
        label_w = 34.0
        val_w = 50.0
        bar_max_w = max(20.0, self.width() - label_w - val_w - 16.0)

        for i, (lbl, val) in enumerate(active):
            y = 4.0 + i * row_h
            painter.setPen(QColor(p.text_secondary))
            painter.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
            painter.drawText(QRectF(0, y, label_w, row_h), Qt.AlignmentFlag.AlignVCenter, lbl)

            track = QRectF(label_w + 4.0, y + row_h * 0.24, bar_max_w, row_h * 0.52)
            painter.setPen(QPen(QColor(p.border), 1.0))
            painter.setBrush(QColor(p.bg_input))
            painter.drawRect(track)

            frac = min(1.0, val / max_val)
            fill = QRectF(track.x(), track.y(), max(4.0, track.width() * frac), track.height())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p.amber if i % 2 == 0 else p.accent))
            painter.drawRect(fill)

            painter.setPen(QColor(p.text_primary))
            painter.setFont(QFont("Consolas", 9))
            painter.drawText(
                QRectF(track.right() + 6.0, y, val_w, row_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                f"{val / 1000.0:.3f}" if val >= 500 else str(val),
            )
        painter.end()
