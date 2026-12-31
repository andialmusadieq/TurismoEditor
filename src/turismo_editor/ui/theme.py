"""GT2 Pause Menu (Dark) & GT2 Spec Sheet (Light) tokens, QSS, QPalette, and QPainter icons."""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class ThemePalette:
    name: str
    display_name: str
    bg_root: str
    bg_sidebar: str
    bg_surface: str
    bg_elevated: str
    bg_input: str
    bg_hover: str
    border: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    # GT2 Pause Menu / Telemetry signature accents
    accent: str           # Racing Red (active row, Save CTA, selected tab)
    accent_hover: str
    accent_pressed: str
    accent_soft: str
    accent_blue: str      # Steel-Periwinkle / Info accent (inspired by PS1 chrome #777EA4)
    amber: str            # Semantic highlight (warning / gold-adjacent)
    orange: str           # Secondary semantic accent
    harbor: str           # Muted slate-blue
    success: str
    success_bg: str
    warning: str
    warning_bg: str
    error: str
    error_bg: str
    gold: str
    silver: str
    bronze: str
    # StatusPill & Toast colors (single source of truth for Dark & Light)
    pill_ok_bg: str
    pill_ok_fg: str
    pill_ok_brd: str
    pill_warn_bg: str
    pill_warn_fg: str
    pill_warn_brd: str
    pill_error_bg: str
    pill_error_fg: str
    pill_error_brd: str
    pill_accent_bg: str
    pill_accent_fg: str
    pill_accent_brd: str
    pill_info_bg: str
    pill_info_fg: str
    pill_info_brd: str
    pill_neutral_bg: str
    pill_neutral_fg: str
    pill_neutral_brd: str
    # MedalPicker active pill colors
    medal_kids_bg: str
    medal_kids_fg: str
    medal_kids_brd: str
    medal_bronze_bg: str
    medal_bronze_fg: str
    medal_bronze_brd: str
    medal_silver_bg: str
    medal_silver_fg: str
    medal_silver_brd: str
    medal_gold_bg: str
    medal_gold_fg: str
    medal_gold_brd: str
    # Event / Arcade table pill colors
    event_none_bg: str
    event_none_fg: str
    event_none_brd: str
    event_mid_bg: str
    event_mid_fg: str
    event_mid_brd: str
    event_last_bg: str
    event_last_fg: str
    event_last_brd: str
    # Sidebar tile accents (monochrome/steel matching GT2 Pause Menu)
    tile_overview: str
    tile_garage: str
    tile_licenses: str
    tile_events: str
    tile_settings: str
    tile_card: str
    # Checkbox tick asset & chrome accents
    check_icon_name: str
    progress_end: str
    frame_rule: str       # Subtle PS1 steel-periwinkle topbar/info rule


# Inspired by gt-2-pc Pause Menu: #08090C chrome, #101216 panel, #1B1E24/#24272E surfaces,
# #42454C hairline borders, #E0182C racing red (slightly tuned to #D41628 for >5.2:1 AA),
# #777EA4 steel-periwinkle accent.
GT2_DARK = ThemePalette(
    name="dark",
    display_name="GT2 Pause Menu",
    bg_root="#101216",
    bg_sidebar="#08090C",
    bg_surface="#1B1E24",
    bg_elevated="#24272E",
    bg_input="#14161B",
    bg_hover="#2E323C",
    border="#323640",
    border_strong="#42454C",
    text_primary="#F7F8FA",
    text_secondary="#C5C9D4",
    text_muted="#949AA8",
    accent="#D41628",
    accent_hover="#E0182C",
    accent_pressed="#AB101E",
    accent_soft="#34141A",
    accent_blue="#8D96BE",   # Lightened steel-periwinkle for WCAG AA readability on dark
    amber="#EAB348",
    orange="#E07B42",
    harbor="#777EA4",
    success="#37B57E",
    success_bg="#102920",
    warning="#EAB348",
    warning_bg="#2B2210",
    error="#EE5864",
    error_bg="#331418",
    gold="#F2C857",
    silver="#D3D6DD",
    bronze="#D6874A",
    # Pills / Toasts (all >= 4.5:1 WCAG AA)
    pill_ok_bg="#102920",
    pill_ok_fg="#7BE0B2",
    pill_ok_brd="#2E9D6D",
    pill_warn_bg="#2B2210",
    pill_warn_fg="#F5CA72",
    pill_warn_brd="#C89228",
    pill_error_bg="#331418",
    pill_error_fg="#FF8F97",
    pill_error_brd="#D41628",
    pill_accent_bg="#34141A",
    pill_accent_fg="#FF939C",
    pill_accent_brd="#D41628",
    pill_info_bg="#1E2233",
    pill_info_fg="#B8C0E6",
    pill_info_brd="#777EA4",
    pill_neutral_bg="#24272E",
    pill_neutral_fg="#E2E5EC",
    pill_neutral_brd="#42454C",
    # Medals
    medal_kids_bg="#1D2338",
    medal_kids_fg="#B4C4F5",
    medal_kids_brd="#6A7BB8",
    medal_bronze_bg="#332013",
    medal_bronze_fg="#F0B180",
    medal_bronze_brd="#C87D44",
    medal_silver_bg="#2B2E36",
    medal_silver_fg="#F0F2F5",
    medal_silver_brd="#9EA5B3",
    medal_gold_bg="#362A0F",
    medal_gold_fg="#F7D36C",
    medal_gold_brd="#D9A834",
    # Events table
    event_none_bg="#181A20",
    event_none_fg="#949AA8",
    event_none_brd="#363A44",
    event_mid_bg="#1D2230",
    event_mid_fg="#B3BCE0",
    event_mid_brd="#666E91",
    event_last_bg="#24272E",
    event_last_fg="#C8CDD8",
    event_last_brd="#4B505C",
    # Sidebar icons (monochrome console style)
    tile_overview="#F7F8FA",
    tile_garage="#F7F8FA",
    tile_licenses="#F7F8FA",
    tile_events="#F7F8FA",
    tile_settings="#F7F8FA",
    tile_card="#9BA3C9",
    check_icon_name="check_white.png",
    progress_end="#E83C4D",
    frame_rule="#777EA4",
)

# Matching cold technical paper Light Mode ("GT2 Spec Sheet")
GT2_LIGHT = ThemePalette(
    name="light",
    display_name="GT2 Spec Sheet",
    bg_root="#F2F3F6",
    bg_sidebar="#E6E8EE",
    bg_surface="#FFFFFF",
    bg_elevated="#E9ECF2",
    bg_input="#F7F8FA",
    bg_hover="#DCE0E8",
    border="#CDD2DC",
    border_strong="#AEB5C4",
    text_primary="#111318",
    text_secondary="#3F4554",
    text_muted="#555C6E",
    accent="#C41425",
    accent_hover="#D81B2E",
    accent_pressed="#9C0F1D",
    accent_soft="#F9E0E3",
    accent_blue="#454E73",   # Deepened steel-periwinkle for >= 4.5:1 AA on #E6E8EE & #FFFFFF
    amber="#8C5906",         # WCAG AA >= 4.5:1 on both #FFFFFF and #E6E8EE
    orange="#A84312",
    harbor="#464E6B",
    success="#0C7448",
    success_bg="#E2F4EC",
    warning="#8C5906",
    warning_bg="#F8EED8",
    error="#B51727",
    error_bg="#FAE2E5",
    gold="#7A5600",
    silver="#494F5C",
    bronze="#874212",
    # Pills / Toasts (all >= 4.5:1 WCAG AA)
    pill_ok_bg="#E1F3EA",
    pill_ok_fg="#0A5C39",
    pill_ok_brd="#1C8558",
    pill_warn_bg="#F7ECD3",
    pill_warn_fg="#6E4402",
    pill_warn_brd="#A87012",
    pill_error_bg="#F9E0E3",
    pill_error_fg="#91121F",
    pill_error_brd="#C41425",
    pill_accent_bg="#F9E0E3",
    pill_accent_fg="#96111F",
    pill_accent_brd="#C41425",
    pill_info_bg="#E4E7F2",
    pill_info_fg="#2F375C",
    pill_info_brd="#5E678C",
    pill_neutral_bg="#E9ECF2",
    pill_neutral_fg="#2D323E",
    pill_neutral_brd="#A8B0C0",
    # Medals
    medal_kids_bg="#E1E6F7",
    medal_kids_fg="#283770",
    medal_kids_brd="#5666A1",
    medal_bronze_bg="#F5E3D5",
    medal_bronze_fg="#78390B",
    medal_bronze_brd="#A65E24",
    medal_silver_bg="#E4E7ED",
    medal_silver_fg="#2B303A",
    medal_silver_brd="#6E7685",
    medal_gold_bg="#F7E9C4",
    medal_gold_fg="#6B4A00",
    medal_gold_brd="#AB7E14",
    # Events table
    event_none_bg="#EFF1F5",
    event_none_fg="#555C6E",
    event_none_brd="#C8CDD8",
    event_mid_bg="#E4E7F1",
    event_mid_fg="#323B5C",
    event_mid_brd="#677094",
    event_last_bg="#E8EBF0",
    event_last_fg="#3F4554",
    event_last_brd="#98A0B0",
    # Sidebar icons
    tile_overview="#111318",
    tile_garage="#111318",
    tile_licenses="#111318",
    tile_events="#111318",
    tile_settings="#111318",
    tile_card="#454E73",
    check_icon_name="check_white.png",
    progress_end="#E03142",
    frame_rule="#5E678C",
)


def get_palette(theme: str = "dark") -> ThemePalette:
    """Return the active ThemePalette ('dark' or 'light')."""
    return GT2_LIGHT if theme == "light" else GT2_DARK


def _check_icon_qss_path(icon_name: str = "check_white.png") -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS) / "turismo_editor" / "data"  # type: ignore[attr-defined]
    else:
        base = Path(__file__).resolve().parent.parent / "data"
    return (base / icon_name).as_posix()


def build_qt_palette(p: ThemePalette) -> QPalette:
    """Sync Qt's native QPalette so Fusion spinbox/combo arrows stay legible in Dark & Light."""
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(p.bg_root))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(p.text_primary))
    pal.setColor(QPalette.ColorRole.Base, QColor(p.bg_input))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(p.bg_elevated))
    pal.setColor(QPalette.ColorRole.Text, QColor(p.text_primary))
    pal.setColor(QPalette.ColorRole.Button, QColor(p.bg_elevated))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(p.text_primary))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(p.accent))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(p.text_muted))
    pal.setColor(QPalette.ColorRole.Mid, QColor(p.border_strong))
    pal.setColor(QPalette.ColorRole.Dark, QColor(p.border))
    pal.setColor(QPalette.ColorRole.Light, QColor(p.text_secondary))
    return pal


def build_stylesheet(p: ThemePalette) -> str:
    """Build the sharp GT2 Pause Menu / Spec Sheet QSS stylesheet."""
    check_url = _check_icon_qss_path(p.check_icon_name)
    return f"""
QWidget {{
    color: {p.text_primary};
    font-family: "Segoe UI", "Tahoma", system-ui, sans-serif;
    font-size: 13px;
}}
QMainWindow, QDialog, QStackedWidget {{
    background-color: {p.bg_root};
}}
QWidget#scrollHost {{
    background-color: {p.bg_root};
}}
QScrollArea, QScrollArea > QWidget > QWidget {{
    background-color: {p.bg_root};
    border: none;
}}
QLabel#mutedLabel {{
    color: {p.text_muted};
    font-size: 12px;
}}
QLabel#secondaryLabel {{
    color: {p.text_secondary};
    font-size: 12px;
}}
QLabel#sidebarSection {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.1px;
    color: {p.text_muted};
    padding: 9px 10px 3px 10px;
}}
QLabel#sidebarSub {{
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 0.9px;
    color: {p.accent_blue};
}}
QLabel#brandTitle {{
    font-size: 14px;
    font-weight: 800;
    color: {p.text_primary};
    letter-spacing: 0.3px;
}}
QLabel#monoValue {{
    font-weight: 600;
    font-family: "Consolas", monospace;
    color: {p.text_primary};
}}
QLabel#monoMuted {{
    font-family: "Consolas", monospace;
    color: {p.text_secondary};
}}
QLabel#licenseTestLabel {{
    font-weight: 700;
    color: {p.text_primary};
    font-family: "Consolas", monospace;
    font-size: 12px;
}}
QLabel#warnBanner {{
    background-color: {p.pill_warn_bg};
    color: {p.pill_warn_fg};
    padding: 7px 12px;
    border: 1px solid {p.pill_warn_brd};
    border-left: 4px solid {p.warning};
    border-radius: 1px;
    font-weight: 600;
}}
QFrame#infoBanner {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border_strong};
    border-left: 4px solid {p.frame_rule};
    border-radius: 1px;
}}
QLabel#infoBannerText {{
    color: {p.text_secondary};
    font-size: 12px;
    border: none;
    background: transparent;
}}
QToolButton {{
    background-color: {p.bg_elevated};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: 1px;
}}
QToolButton:hover {{
    background-color: {p.bg_hover};
    border-color: {p.frame_rule};
}}
QMenuBar {{
    background-color: {p.bg_sidebar};
    color: {p.text_secondary};
    border-bottom: 1px solid {p.border_strong};
    padding: 1px 6px;
}}
QMenuBar::item {{
    padding: 5px 10px;
    border-radius: 1px;
    background: transparent;
}}
QMenuBar::item:selected {{
    background-color: {p.bg_hover};
    color: {p.text_primary};
}}
QMenu {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border_strong};
    border-radius: 1px;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 18px 6px 12px;
    border-radius: 1px;
}}
QMenu::item:selected {{
    background-color: {p.accent};
    color: #FFFFFF;
}}
QMenu::separator {{
    height: 1px;
    background-color: {p.border};
    margin: 4px 6px;
}}
QFrame#sidebar {{
    background-color: {p.bg_sidebar};
    border-right: 1px solid {p.border_strong};
}}
QFrame#topbar {{
    background-color: {p.bg_sidebar};
    border-bottom: 2px solid {p.frame_rule};
}}
QFrame#card, QGroupBox {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border_strong};
    border-radius: 2px;
}}
QGroupBox {{
    margin-top: 11px;
    padding: 16px 12px 12px 12px;
    font-weight: 700;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    top: 2px;
    padding: 1px 7px;
    color: {p.text_secondary};
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.9px;
    background-color: {p.bg_elevated};
    border: 1px solid {p.border_strong};
    border-radius: 1px;
}}
QFrame#statCard {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border_strong};
    border-radius: 2px;
}}
QFrame#dropZone {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border_strong};
    border-top: 3px solid {p.accent};
    border-radius: 2px;
}}
QFrame#dropZone:hover {{
    border-color: {p.frame_rule};
    border-top-color: {p.accent};
}}
QPushButton {{
    background-color: {p.bg_elevated};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: 1px;
    padding: 5px 12px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {p.bg_hover};
    border-color: {p.frame_rule};
}}
QPushButton:pressed {{
    background-color: {p.accent_soft};
    border-color: {p.accent};
}}
QPushButton:disabled {{
    color: {p.text_muted};
    background-color: {p.bg_surface};
    border-color: {p.border};
}}
QPushButton#primaryBtn {{
    background-color: {p.accent};
    color: #FFFFFF;
    border: 1px solid {p.accent_pressed};
    font-weight: 700;
    padding: 6px 16px;
}}
QPushButton#primaryBtn:hover {{
    background-color: {p.accent_hover};
    border-color: #FFFFFF;
}}
QPushButton#primaryBtn:pressed {{
    background-color: {p.accent_pressed};
}}
QPushButton#primaryBtn:disabled {{
    background-color: {p.bg_elevated};
    color: {p.text_muted};
    border-color: {p.border};
}}
QPushButton#miniBtn {{
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 600;
    border-radius: 1px;
}}
QPushButton#navBtn {{
    background-color: transparent;
    color: {p.text_secondary};
    border: 1px solid transparent;
    border-radius: 1px;
    text-align: left;
    padding: 8px 11px;
    font-weight: 600;
}}
QPushButton#navBtn:hover {{
    background-color: {p.bg_elevated};
    color: {p.text_primary};
    border-color: {p.border_strong};
}}
QPushButton#navBtn:checked {{
    background-color: {p.accent};
    color: #FFFFFF;
    border: 1px solid {p.accent_hover};
    font-weight: 700;
}}
QPushButton#sidebarActionBtn {{
    background-color: transparent;
    color: {p.text_secondary};
    border: 1px solid transparent;
    border-radius: 1px;
    text-align: left;
    padding: 6px 10px;
    font-weight: 600;
}}
QPushButton#sidebarActionBtn:hover {{
    background-color: {p.bg_elevated};
    color: {p.text_primary};
    border-color: {p.border_strong};
}}
QPushButton#sidebarActionBtn:disabled {{
    color: {p.text_muted};
}}
QPushButton#medalBtn {{
    padding: 3px 6px;
    border-radius: 1px;
    font-size: 11px;
    font-weight: 700;
    min-width: 26px;
    background-color: {p.bg_input};
    color: {p.text_muted};
    border: 1px solid {p.border};
}}
QPushButton#medalBtn:hover {{
    border-color: {p.frame_rule};
    color: {p.text_primary};
}}
QPushButton#medalBtn[medal="none"][active="true"] {{
    background-color: {p.bg_elevated};
    color: {p.text_primary};
    border-color: {p.border_strong};
}}
QPushButton#medalBtn[medal="kids"][active="true"] {{
    background-color: {p.medal_kids_bg};
    color: {p.medal_kids_fg};
    border-color: {p.medal_kids_brd};
}}
QPushButton#medalBtn[medal="bronze"][active="true"] {{
    background-color: {p.medal_bronze_bg};
    color: {p.medal_bronze_fg};
    border-color: {p.medal_bronze_brd};
}}
QPushButton#medalBtn[medal="silver"][active="true"] {{
    background-color: {p.medal_silver_bg};
    color: {p.medal_silver_fg};
    border-color: {p.medal_silver_brd};
}}
QPushButton#medalBtn[medal="gold"][active="true"] {{
    background-color: {p.medal_gold_bg};
    color: {p.medal_gold_fg};
    border-color: {p.medal_gold_brd};
}}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: 1px;
    padding: 5px 8px;
    selection-background-color: {p.accent};
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border-color: {p.accent};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background-color: {p.bg_surface};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    selection-background-color: {p.accent};
    selection-color: #FFFFFF;
    outline: none;
}}
QListWidget, QTableWidget, QTableView {{
    background-color: {p.bg_surface};
    alternate-background-color: {p.bg_elevated};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: 1px;
    gridline-color: {p.border};
    outline: none;
}}
QListWidget::item {{
    padding: 6px 9px;
    border-radius: 0px;
    border-bottom: 1px solid {p.border};
}}
QListWidget::item:hover {{
    background-color: {p.bg_hover};
}}
QListWidget::item:selected {{
    background-color: {p.accent};
    color: #FFFFFF;
    font-weight: 700;
}}
QTableWidget::item:selected, QTableView::item:selected {{
    background-color: {p.accent};
    color: #FFFFFF;
}}
QHeaderView::section {{
    background-color: {p.bg_sidebar};
    color: {p.text_secondary};
    border: none;
    border-right: 1px solid {p.border};
    border-bottom: 2px solid {p.border_strong};
    padding: 6px 9px;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.7px;
}}
QTabWidget::pane {{
    border: 1px solid {p.border_strong};
    border-radius: 1px;
    background-color: {p.bg_root};
    top: -1px;
}}
QTabBar::tab {{
    background-color: {p.bg_elevated};
    color: {p.text_secondary};
    padding: 7px 14px;
    border: 1px solid {p.border};
    border-bottom: 2px solid transparent;
    font-weight: 600;
    margin-right: 2px;
}}
QTabBar::tab:hover {{
    color: {p.text_primary};
    background-color: {p.bg_hover};
}}
QTabBar::tab:selected {{
    color: {p.text_primary};
    background-color: {p.bg_surface};
    border-color: {p.border_strong};
    border-bottom: 2px solid {p.accent};
    font-weight: 700;
}}
QProgressBar {{
    background-color: {p.bg_input};
    border: 1px solid {p.border_strong};
    border-radius: 1px;
    text-align: center;
    color: {p.text_primary};
    font-size: 11px;
    font-weight: 700;
    min-height: 18px;
}}
QProgressBar::chunk {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {p.accent}, stop:1 {p.progress_end});
    border-radius: 0px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 1px;
}}
QScrollBar::handle:vertical {{
    background: {p.border_strong};
    border-radius: 1px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {p.frame_rule};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    height: 0; width: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 1px;
}}
QScrollBar::handle:horizontal {{
    background: {p.border_strong};
    border-radius: 1px;
    min-width: 28px;
}}
QSplitter::handle {{
    background-color: {p.border_strong};
}}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QStatusBar {{
    background-color: {p.bg_sidebar};
    color: {p.text_secondary};
    border-top: 1px solid {p.border_strong};
    font-size: 12px;
}}
QCheckBox {{
    spacing: 7px;
    color: {p.text_primary};
}}
QCheckBox:disabled {{
    color: {p.text_muted};
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 1px;
    border: 1px solid {p.border_strong};
    background-color: {p.bg_input};
}}
QCheckBox::indicator:hover {{
    border-color: {p.frame_rule};
}}
QCheckBox::indicator:checked {{
    background-color: {p.accent};
    border-color: {p.accent_pressed};
    image: url("{check_url}");
}}
QCheckBox::indicator:disabled {{
    background-color: {p.bg_elevated};
    border-color: {p.border};
}}
QToolTip {{
    background-color: {p.bg_elevated};
    color: {p.text_primary};
    border: 1px solid {p.frame_rule};
    border-radius: 1px;
    padding: 5px 8px;
}}
"""


_LOGO_IMAGE_CACHE: QImage | None = None


def active_dpr() -> float:
    """Return the active screen's devicePixelRatio (>= 1.0) for HiDPI pixmaps."""
    app = QApplication.instance()
    if app is None:
        return 1.0
    screen = app.primaryScreen()
    if screen is None:
        return 1.0
    return max(1.0, float(screen.devicePixelRatio()))


def _load_logo_image() -> QImage:
    global _LOGO_IMAGE_CACHE
    if _LOGO_IMAGE_CACHE is None:
        path = _check_icon_qss_path("turismo_logo.png")
        img = QImage(path)
        _LOGO_IMAGE_CACHE = img if not img.isNull() else QImage()
    return _LOGO_IMAGE_CACHE


@lru_cache(maxsize=32)
def _draw_app_emblem_cached(size: int, scale: float) -> QPixmap:
    phys = max(1, round(size * scale))
    src = _load_logo_image()
    if not src.isNull():
        scaled = src.scaled(
            phys,
            phys,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        pm = QPixmap.fromImage(scaled)
        pm.setDevicePixelRatio(scale)
        return pm

    # Minimal fallback if logo PNG is missing
    pm = QPixmap(phys, phys)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#08090C"))
    painter.setPen(QPen(QColor("#777EA4"), max(1.0, phys * 0.02)))
    painter.drawRoundedRect(
        QRectF(phys * 0.03, phys * 0.03, phys * 0.94, phys * 0.94),
        phys * 0.22,
        phys * 0.22,
    )
    painter.end()
    pm.setDevicePixelRatio(scale)
    return pm


def draw_app_emblem(size: int = 128, dpr: float | None = None) -> QPixmap:
    """Render the official 'TE' Kinetic Monogram emblem at physical HiDPI resolution."""
    scale = round(active_dpr() if dpr is None else max(1.0, float(dpr)), 2)
    return _draw_app_emblem_cached(int(size), scale)


def _draw_overview(p: QPainter, s: float, _color: str) -> None:
    house = QPainterPath()
    house.moveTo(s * 0.14, s * 0.52)
    house.lineTo(s * 0.50, s * 0.18)
    house.lineTo(s * 0.86, s * 0.52)
    p.drawPath(house)
    p.drawRect(QRectF(s * 0.25, s * 0.48, s * 0.50, s * 0.36))


def _draw_garage(p: QPainter, s: float, _color: str) -> None:
    body = QPainterPath()
    body.moveTo(s * 0.12, s * 0.64)
    body.lineTo(s * 0.22, s * 0.40)
    body.lineTo(s * 0.40, s * 0.28)
    body.lineTo(s * 0.68, s * 0.28)
    body.lineTo(s * 0.84, s * 0.44)
    body.lineTo(s * 0.88, s * 0.64)
    body.closeSubpath()
    p.drawPath(body)
    p.drawEllipse(QPointF(s * 0.30, s * 0.68), s * 0.10, s * 0.10)
    p.drawEllipse(QPointF(s * 0.72, s * 0.68), s * 0.10, s * 0.10)


def _draw_licenses(p: QPainter, s: float, _color: str) -> None:
    p.drawRect(QRectF(s * 0.22, s * 0.74, s * 0.56, s * 0.10))
    cone = QPainterPath()
    cone.moveTo(s * 0.30, s * 0.74)
    cone.lineTo(s * 0.44, s * 0.20)
    cone.lineTo(s * 0.56, s * 0.20)
    cone.lineTo(s * 0.70, s * 0.74)
    p.drawPath(cone)
    p.drawLine(QPointF(s * 0.38, s * 0.50), QPointF(s * 0.62, s * 0.50))


def _draw_events(p: QPainter, s: float, color: str) -> None:
    p.drawRect(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68))
    c = QColor(color)
    sq = s * 0.226
    for r in range(3):
        for col in range(3):
            if (r + col) % 2 == 0:
                p.fillRect(QRectF(s * 0.16 + col * sq, s * 0.16 + r * sq, sq, sq), c)


def _draw_settings(p: QPainter, s: float, _color: str) -> None:
    p.drawEllipse(QPointF(s * 0.50, s * 0.54), s * 0.30, s * 0.30)
    p.drawLine(QPointF(s * 0.40, s * 0.16), QPointF(s * 0.60, s * 0.16))
    p.drawLine(QPointF(s * 0.50, s * 0.54), QPointF(s * 0.64, s * 0.38))


def _draw_card(p: QPainter, s: float, _color: str) -> None:
    p.drawRect(QRectF(s * 0.18, s * 0.14, s * 0.64, s * 0.72))
    for x_off in (0.34, 0.50, 0.66):
        p.drawLine(QPointF(s * x_off, s * 0.26), QPointF(s * x_off, s * 0.42))


def _draw_doctor(p: QPainter, s: float, _color: str) -> None:
    p.drawRect(QRectF(s * 0.16, s * 0.22, s * 0.68, s * 0.56))
    p.drawLine(QPointF(s * 0.50, s * 0.36), QPointF(s * 0.50, s * 0.64))
    p.drawLine(QPointF(s * 0.36, s * 0.50), QPointF(s * 0.64, s * 0.50))


def _draw_hybrid(p: QPainter, s: float, _color: str) -> None:
    p.drawLine(QPointF(s * 0.22, s * 0.34), QPointF(s * 0.78, s * 0.34))
    p.drawLine(QPointF(s * 0.64, s * 0.20), QPointF(s * 0.78, s * 0.34))
    p.drawLine(QPointF(s * 0.78, s * 0.66), QPointF(s * 0.22, s * 0.66))
    p.drawLine(QPointF(s * 0.36, s * 0.80), QPointF(s * 0.22, s * 0.66))


def _draw_profile(p: QPainter, s: float, _color: str) -> None:
    p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.34, s * 0.34)
    p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.10, s * 0.10)


def _draw_theme(p: QPainter, s: float, _color: str) -> None:
    p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.22, s * 0.22)
    for dx, dy in ((0, -0.36), (0, 0.36), (-0.36, 0), (0.36, 0)):
        p.drawLine(
            QPointF(s * (0.50 + dx * 0.78), s * (0.50 + dy * 0.78)),
            QPointF(s * (0.50 + dx), s * (0.50 + dy)),
        )


def _draw_open(p: QPainter, s: float, _color: str) -> None:
    folder = QPainterPath()
    folder.moveTo(s * 0.14, s * 0.30)
    folder.lineTo(s * 0.40, s * 0.30)
    folder.lineTo(s * 0.48, s * 0.38)
    folder.lineTo(s * 0.86, s * 0.38)
    folder.lineTo(s * 0.86, s * 0.78)
    folder.lineTo(s * 0.14, s * 0.78)
    folder.closeSubpath()
    p.drawPath(folder)


def _draw_save(p: QPainter, s: float, _color: str) -> None:
    p.drawRect(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64))
    p.drawRect(QRectF(s * 0.32, s * 0.18, s * 0.34, s * 0.22))
    p.drawRect(QRectF(s * 0.30, s * 0.54, s * 0.40, s * 0.28))


_ICON_DRAWERS: dict[str, Callable[[QPainter, float, str], None]] = {
    "overview": _draw_overview,
    "garage": _draw_garage,
    "licenses": _draw_licenses,
    "events": _draw_events,
    "settings": _draw_settings,
    "card": _draw_card,
    "doctor": _draw_doctor,
    "hybrid": _draw_hybrid,
    "profile": _draw_profile,
    "theme": _draw_theme,
    "open": _draw_open,
    "save": _draw_save,
}


@lru_cache(maxsize=256)
def _render_icon_pixmap(kind: str, color: str, size: int, dpr: float) -> QPixmap:
    phys = max(1, round(size * dpr))
    pm = QPixmap(phys, phys)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(
        QColor(color),
        max(1.5, phys * 0.095),
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.SquareCap,
        Qt.PenJoinStyle.MiterJoin,
    )
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    drawer = _ICON_DRAWERS.get(kind)
    if drawer is not None:
        drawer(p, float(phys), color)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def make_icon(kind: str, color: str = "#F7F8FA", size: int = 18) -> QIcon:
    """Create a HiDPI multi-DPR QPainter icon (no QtSvg DLL needed)."""
    icon = QIcon()
    scales = {1.0, 2.0, round(active_dpr(), 2)}
    for dpr in sorted(scales):
        icon.addPixmap(_render_icon_pixmap(kind, color, size, dpr))
    return icon
