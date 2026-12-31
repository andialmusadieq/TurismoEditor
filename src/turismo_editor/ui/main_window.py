"""GT2 Pause Menu (Dark) / GT2 Spec Sheet (Light) Turismo Editor main window."""

from __future__ import annotations

import hashlib
import logging
import struct
from pathlib import Path

from PySide6.QtCore import QSize, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from turismo_editor import __version__
from turismo_editor.containers import PS1Container, create_blank_memory_card, open_ps1_container
from turismo_editor.core.backups import create_snapshot
from turismo_editor.core.emulator_paths import detect_emulator_memcard_folders
from turismo_editor.core.history import UndoStack
from turismo_editor.core.i18n import normalize_language, tr
from turismo_editor.core.settings import (
    AppSettings,
    load_settings,
    reset_settings_to_default,
    save_settings,
)
from turismo_editor.core.stockyard import StockyardDB
from turismo_editor.games.base import DetectedSave, GameId
from turismo_editor.games.gt1.diff import diff_gt1_save_data
from turismo_editor.games.gt1.models import GT1SaveData
from turismo_editor.games.gt2.diff import diff_save_data
from turismo_editor.games.gt2.models import GarageCar
from turismo_editor.games.gt2.models import SaveData as GT2SaveData
from turismo_editor.games.gt2.profiles import SaveProfile, load_all_profiles, pick_default_profile
from turismo_editor.games.registry import GameRegistry
from turismo_editor.ui.about_dialog import AboutDialog
from turismo_editor.ui.card_browser_tab import CardBrowserTab
from turismo_editor.ui.career_tab import CareerTab
from turismo_editor.ui.command_palette import CommandPaletteDialog, PaletteCommand
from turismo_editor.ui.compare_dialog import CompareSavesDialog
from turismo_editor.ui.doctor_dialog import (
    BackupHistoryDialog,
    DiffPreviewDialog,
    SaveDoctorDialog,
)
from turismo_editor.ui.events_tab import EventsTab
from turismo_editor.ui.garage_tab import GarageTab
from turismo_editor.ui.gt1_editor import GT1EditorWidget
from turismo_editor.ui.licenses_tab import LicensesTab
from turismo_editor.ui.profile_extractor_dialog import ProfileExtractorDialog
from turismo_editor.ui.settings_tab import SettingsTab
from turismo_editor.ui.theme import (
    build_qt_palette,
    build_stylesheet,
    draw_app_emblem,
    get_palette,
    make_icon,
)
from turismo_editor.ui.widgets import StatusPill, ToastBanner, WelcomeDropZone

FILE_FILTER = (
    "PS1 Save Files (*.mcr *.mcd *.srm *.mc *.gme *.mcs *.sc *.psv);;All Files (*)"
)


def _compute_file_sig(path: Path) -> tuple[int, int, str] | None:
    """Return (mtime_ns, size, sha256_hex) for external-modification detection."""
    try:
        st = path.stat()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        return (st.st_mtime_ns, st.st_size, digest)
    except OSError:
        return None


class MainWindow(QMainWindow):
    """Main Turismo Editor desktop window (GT2 Pause Menu / Spec Sheet, GT1 & GT2 full editors)."""

    def __init__(self, stockyard_db: StockyardDB | None = None) -> None:
        super().__init__()
        self.setAcceptDrops(True)
        self.resize(1240, 800)
        self.setMinimumSize(960, 620)

        self._settings: AppSettings = load_settings()
        self._registry = GameRegistry()
        self._stockyard = stockyard_db or StockyardDB()
        self._undo = UndoStack(max_steps=50)
        self._gt2_profiles: dict[str, SaveProfile] = load_all_profiles()
        self._active_profile: SaveProfile | None = None
        self._container: PS1Container | None = None
        self._detected_saves: list[DetectedSave] = []
        self._current_index: int = 0
        self._save_data: GT2SaveData | GT1SaveData | None = None
        self._active_game_id: GameId | None = None
        self._baseline_save_bytes: bytes | None = None
        self._loaded_file_sig: tuple[int, int, str] | None = None
        self._dirty = False
        self._card_dirty = False
        self._applying_history = False

        # Debounce undo snapshots while dragging or scrolling spinboxes
        self._undo_debounce = QTimer(self)
        self._undo_debounce.setSingleShot(True)
        self._undo_debounce.setInterval(150)
        self._undo_debounce.timeout.connect(self._flush_undo_snapshot)

        self._build_menu()
        self._build_ui()
        self._apply_theme(self._settings.theme, persist=False)
        self._apply_language(self._settings.language, persist=False)
        self._update_title()
        self._set_editor_enabled(editable=False, can_export=False, is_gt2=False)
        self._welcome.set_recent_files(self._settings.existing_recent_files())

    def _build_menu(self) -> None:
        self._file_menu = self.menuBar().addMenu("&File")
        file_menu = self._file_menu
        self.open_action = QAction("&Open Save...", self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.triggered.connect(self._choose_open_file)

        self.emu_folder_action = QAction("Open &Emulator Memcard Folder...", self)
        self.emu_folder_action.triggered.connect(self._open_emulator_folder)

        self.new_card_action = QAction("&New Blank Memory Card...", self)
        self.new_card_action.triggered.connect(self._create_new_blank_card)

        self.save_action = QAction("&Save", self)
        self.save_action.setShortcut("Ctrl+S")
        self.save_action.triggered.connect(self._save_current)

        self.save_as_action = QAction("Save &As...", self)
        self.save_as_action.setShortcut("Ctrl+Shift+S")
        self.save_as_action.triggered.connect(self._save_as)

        self.export_mcs_action = QAction("Export Slot as &.mcs...", self)
        self.export_mcs_action.triggered.connect(self._export_mcs)

        exit_action = QAction("E&xit", self)
        exit_action.triggered.connect(self.close)

        file_menu.addAction(self.open_action)
        file_menu.addAction(self.emu_folder_action)
        file_menu.addAction(self.new_card_action)
        file_menu.addSeparator()
        file_menu.addAction(self.save_action)
        file_menu.addAction(self.save_as_action)
        file_menu.addSeparator()
        file_menu.addAction(self.export_mcs_action)
        file_menu.addSeparator()
        file_menu.addAction(exit_action)

        self._edit_menu = self.menuBar().addMenu("&Edit")
        edit_menu = self._edit_menu
        self.undo_action = QAction("&Undo", self)
        self.undo_action.setShortcut("Ctrl+Z")
        self.undo_action.triggered.connect(self._do_undo)
        self.redo_action = QAction("&Redo", self)
        self.redo_action.setShortcut("Ctrl+Y")
        self.redo_action.triggered.connect(self._do_redo)
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)

        self._tools_menu = self.menuBar().addMenu("&Tools")
        tools_menu = self._tools_menu
        self.doctor_action = QAction("Save &Doctor...", self)
        self.doctor_action.triggered.connect(self._open_doctor)
        self.diff_action = QAction("Preview &Changes (Diff)...", self)
        self.diff_action.triggered.connect(self._open_diff)
        self.compare_action = QAction("&Compare Two Saves && Transfer...", self)
        self.compare_action.triggered.connect(self._open_compare)
        self.backups_action = QAction("&Time-Machine Backups...", self)
        self.backups_action.triggered.connect(self._open_backups)
        self.stockyard_action = QAction("External &Stockyard...", self)
        self.stockyard_action.triggered.connect(lambda: self.garage_tab.open_stockyard_dialog())
        self.hybrid_action = QAction("Guided &Hybrid Studio (GT2)...", self)
        self.hybrid_action.triggered.connect(lambda: self.garage_tab.open_hybrid_studio())
        self.extractor_action = QAction("&Profile Extractor / Manager...", self)
        self.extractor_action.triggered.connect(self._open_profile_extractor)
        tools_menu.addAction(self.doctor_action)
        tools_menu.addAction(self.diff_action)
        tools_menu.addAction(self.compare_action)
        tools_menu.addAction(self.backups_action)
        tools_menu.addSeparator()
        tools_menu.addAction(self.stockyard_action)
        tools_menu.addAction(self.hybrid_action)
        tools_menu.addAction(self.extractor_action)

        self._view_menu = self.menuBar().addMenu("&View")
        view_menu = self._view_menu
        self.cmd_palette_action = QAction("&Command Palette...", self)
        self.cmd_palette_action.setShortcut("Ctrl+K")
        self.cmd_palette_action.triggered.connect(self._open_command_palette)
        self.theme_action = QAction("Toggle &Light / Dark Theme", self)
        self.theme_action.setShortcut("Ctrl+T")
        self.theme_action.triggered.connect(self._toggle_theme)
        self.clear_recent_action = QAction("Clear &Recent Saves", self)
        self.clear_recent_action.triggered.connect(self._clear_recent_saves)
        self.reset_settings_action = QAction("&Reset App Settings to Default...", self)
        self.reset_settings_action.triggered.connect(self._reset_app_settings)
        view_menu.addAction(self.cmd_palette_action)
        view_menu.addAction(self.theme_action)
        self._lang_menu = view_menu.addMenu("&Language")
        lang_en = QAction("English", self)
        lang_id = QAction("Bahasa Indonesia", self)
        lang_en.triggered.connect(lambda: self._apply_language("en", persist=True))
        lang_id.triggered.connect(lambda: self._apply_language("id", persist=True))
        self._lang_menu.addAction(lang_en)
        self._lang_menu.addAction(lang_id)
        view_menu.addSeparator()
        view_menu.addAction(self.clear_recent_action)
        view_menu.addAction(self.reset_settings_action)

        self._help_menu = self.menuBar().addMenu("&Help")
        self.about_action = QAction("&About Turismo Editor...", self)
        self.about_action.triggered.connect(self._open_about)
        self._help_menu.addAction(self.about_action)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        shell = QHBoxLayout(central)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        # ---- Left Sidebar Rail ----
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(212)
        side_lay = QVBoxLayout(self.sidebar)
        side_lay.setContentsMargins(10, 14, 10, 12)
        side_lay.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 4, 10)
        logo = QLabel()
        logo.setPixmap(draw_app_emblem(34))
        brand_txt = QVBoxLayout()
        brand_txt.setSpacing(0)
        title_lbl = QLabel("Turismo Editor")
        title_lbl.setObjectName("brandTitle")
        ver_lbl = QLabel(f"PS1 · v{__version__}")
        ver_lbl.setObjectName("sidebarSub")
        brand_txt.addWidget(title_lbl)
        brand_txt.addWidget(ver_lbl)
        brand_row.addWidget(logo)
        brand_row.addSpacing(6)
        brand_row.addLayout(brand_txt, 1)
        side_lay.addLayout(brand_row)

        self._nav_hdr = QLabel("MENU")
        self._nav_hdr.setObjectName("sidebarSection")
        side_lay.addWidget(self._nav_hdr)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: dict[str, QPushButton] = {}
        for key, label, _icon_kind in (
            ("overview", "Overview && Career", "overview"),
            ("garage", "Garage", "garage"),
            ("licenses", "Licenses", "licenses"),
            ("events", "Events && Arcade", "events"),
            ("settings", "Settings && Test", "settings"),
            ("card", "Memory Card", "card"),
        ):
            btn = QPushButton(f"  {label}")
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setIconSize(QSize(18, 18))
            btn.clicked.connect(lambda _=False, k=key: self._navigate(k))
            self._nav_group.addButton(btn)
            self._nav_buttons[key] = btn
            side_lay.addWidget(btn)
        self._nav_buttons["overview"].setChecked(True)

        side_lay.addStretch(1)

        self._tools_hdr = QLabel("TOOLS")
        self._tools_hdr.setObjectName("sidebarSection")
        side_lay.addWidget(self._tools_hdr)

        self.side_doctor_btn = QPushButton("  Save Doctor")
        self.side_doctor_btn.setObjectName("sidebarActionBtn")
        self.side_doctor_btn.clicked.connect(self._open_doctor)

        self.side_hybrid_btn = QPushButton("  Hybrid Studio")
        self.side_hybrid_btn.setObjectName("sidebarActionBtn")
        self.side_hybrid_btn.clicked.connect(lambda: self.garage_tab.open_hybrid_studio())

        self.side_extractor_btn = QPushButton("  Profile Extractor")
        self.side_extractor_btn.setObjectName("sidebarActionBtn")
        self.side_extractor_btn.clicked.connect(self._open_profile_extractor)

        self.side_theme_btn = QPushButton("  Spec Sheet Light")
        self.side_theme_btn.setObjectName("sidebarActionBtn")
        self.side_theme_btn.clicked.connect(self._toggle_theme)

        self.side_lang_btn = QPushButton("  Bahasa: EN")
        self.side_lang_btn.setObjectName("sidebarActionBtn")
        self.side_lang_btn.clicked.connect(self._toggle_language)

        for b in (
            self.side_doctor_btn,
            self.side_hybrid_btn,
            self.side_extractor_btn,
            self.side_theme_btn,
            self.side_lang_btn,
        ):
            side_lay.addWidget(b)

        shell.addWidget(self.sidebar)

        # ---- Right Main Column (Topbar + Banners + Pages) ----
        main_col = QVBoxLayout()
        main_col.setContentsMargins(0, 0, 0, 0)
        main_col.setSpacing(0)

        self.topbar = QFrame()
        self.topbar.setObjectName("topbar")
        self.topbar.setFixedHeight(56)
        bar = QHBoxLayout(self.topbar)
        bar.setContentsMargins(14, 8, 14, 8)
        bar.setSpacing(8)

        self._open_btn = QPushButton(" Open")
        self._open_btn.clicked.connect(self._choose_open_file)
        bar.addWidget(self._open_btn)

        self.file_label = QLabel("No save loaded")
        self.file_label.setStyleSheet("font-weight: 700; font-size: 13px; padding: 0 4px;")
        bar.addWidget(self.file_label)

        self.game_pill = StatusPill("READY", "neutral")
        self.region_pill = StatusPill("", "info")
        self.region_pill.setVisible(False)
        self.crc_pill = StatusPill("", "ok")
        self.crc_pill.setVisible(False)
        bar.addWidget(self.game_pill)
        bar.addWidget(self.region_pill)
        bar.addWidget(self.crc_pill)

        bar.addStretch(1)

        self.slot_combo = QComboBox()
        self.slot_combo.setMinimumWidth(190)
        self.slot_combo.currentIndexChanged.connect(self._on_slot_changed)
        bar.addWidget(self.slot_combo)

        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(190)
        for pid, profile in self._gt2_profiles.items():
            self.profile_combo.addItem(profile.display_name, pid)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        bar.addWidget(self.profile_combo)

        self.backup_check = QCheckBox("Backup")
        self.backup_check.setChecked(self._settings.auto_backup)
        self.backup_check.toggled.connect(self._on_backup_toggled)
        bar.addWidget(self.backup_check)

        self.save_btn = QPushButton(" Save")
        self.save_btn.setObjectName("primaryBtn")
        self.save_btn.setIcon(make_icon("save", "#FFFFFF", 15))
        self.save_btn.clicked.connect(self._save_current)
        bar.addWidget(self.save_btn)
        main_col.addWidget(self.topbar)

        # Workspace body
        body_wrap = QWidget()
        body_lay = QVBoxLayout(body_wrap)
        body_lay.setContentsMargins(14, 10, 14, 10)
        body_lay.setSpacing(8)

        self.warning_label = QLabel()
        self.warning_label.setObjectName("warnBanner")
        self.warning_label.setWordWrap(True)
        self.warning_label.setVisible(False)
        body_lay.addWidget(self.warning_label)

        self.toast = ToastBanner()
        body_lay.addWidget(self.toast)

        # Content stack: 0 = Welcome, 1 = GT2 Editor, 2 = GT1 Editor, 3 = Memory Card Browser
        self.content_stack = QStackedWidget()
        self._welcome = WelcomeDropZone(
            on_open_clicked=self._choose_open_file,
            on_new_card_clicked=self._create_new_blank_card,
            on_recent_clicked=self.open_file,
        )

        # GT2 pages switched from the left sidebar
        self.career_tab = CareerTab(self._mark_dirty)
        self.garage_tab = GarageTab(self._mark_dirty, stockyard_db=self._stockyard)
        self.licenses_tab = LicensesTab(self._mark_dirty)
        self.events_tab = EventsTab(
            self._mark_dirty,
            on_import_events_requested=self._open_profile_extractor,
        )
        self.settings_tab = SettingsTab(self._mark_dirty)
        self.gt2_stack = QStackedWidget()
        for page in (self.career_tab, self.garage_tab, self.licenses_tab, self.events_tab, self.settings_tab):
            self.gt2_stack.addWidget(page)

        # GT1 Editor (re-using internal pages smoothly, hidden tab bar driven by sidebar!)
        self.gt1_editor = GT1EditorWidget(self._mark_dirty)
        self.gt1_editor.tabBar().setVisible(False)

        # Shared Memory Card Browser
        self.card_browser_tab = CardBrowserTab(
            self._registry,
            on_open_detected=self._jump_to_card_entry,
            on_card_changed=self._on_card_mutated,
        )

        self.content_stack.addWidget(self._welcome)          # 0
        self.content_stack.addWidget(self.gt2_stack)         # 1
        self.content_stack.addWidget(self.gt1_editor)        # 2
        self.content_stack.addWidget(self.card_browser_tab)  # 3
        body_lay.addWidget(self.content_stack, 1)

        main_col.addWidget(body_wrap, 1)
        shell.addLayout(main_col, 1)

        self.statusBar().showMessage(
            "Ready. Drag & drop a PS1 save (.mcr, .mcd, .srm, .mc, .gme, .mcs, .sc, .psv) to begin."
        )

    def _refresh_nav_icons(self) -> None:
        palette = get_palette(self._settings.theme)
        tile_colors = {
            "overview": palette.tile_overview,
            "garage": palette.tile_garage,
            "licenses": palette.tile_licenses,
            "events": palette.tile_events,
            "settings": palette.tile_settings,
            "card": palette.tile_card,
        }
        for key, btn in self._nav_buttons.items():
            icon_color = "#FFFFFF" if btn.isChecked() else tile_colors[key]
            btn.setIcon(make_icon(key, icon_color, 18))

    def _apply_theme(self, theme: str, persist: bool = True) -> None:
        self._settings.theme = "light" if theme == "light" else "dark"
        palette = get_palette(self._settings.theme)
        app = QApplication.instance()
        if app is not None:
            app.setPalette(build_qt_palette(palette))
            app.setStyleSheet(build_stylesheet(palette))

        self._refresh_nav_icons()
        self.side_doctor_btn.setIcon(make_icon("doctor", palette.text_secondary, 16))
        self.side_hybrid_btn.setIcon(make_icon("hybrid", palette.text_secondary, 16))
        self.side_extractor_btn.setIcon(make_icon("profile", palette.text_secondary, 16))
        self.side_theme_btn.setIcon(make_icon("theme", palette.text_secondary, 16))
        self._open_btn.setIcon(make_icon("open", palette.text_primary, 15))
        self.save_btn.setIcon(make_icon("save", "#FFFFFF", 15))
        self.side_theme_btn.setText(
            f"  {tr('theme_to_dark' if self._settings.theme == 'light' else 'theme_to_light', self._settings.language)}"
        )

        # Synchronize every custom widget & tab to the active theme
        self.game_pill.set_theme(self._settings.theme)
        self.region_pill.set_theme(self._settings.theme)
        self.crc_pill.set_theme(self._settings.theme)
        self.toast.set_theme(self._settings.theme)
        self._welcome.set_theme(self._settings.theme)
        self.career_tab.set_theme(self._settings.theme)
        self.garage_tab.set_theme(self._settings.theme)
        self.events_tab.set_theme(self._settings.theme)
        self.card_browser_tab.set_theme(self._settings.theme)
        self.gt1_editor.set_theme(self._settings.theme)
        if persist:
            save_settings(self._settings)

    def _toggle_theme(self) -> None:
        nxt = "light" if self._settings.theme == "dark" else "dark"
        self._apply_theme(nxt, persist=True)
        label = get_palette(nxt).display_name
        self.toast.show_message(f"Switched to {label} theme.", "info", 2000)

    def _toggle_language(self) -> None:
        nxt = "id" if self._settings.language == "en" else "en"
        self._apply_language(nxt, persist=True)
        self.toast.show_message(tr("toast_lang", nxt), "info", 2200)

    def _apply_language(self, lang: str, persist: bool = True) -> None:
        code = normalize_language(lang)
        self._settings.language = code
        self._file_menu.setTitle(tr("menu_file", code))
        self._edit_menu.setTitle(tr("menu_edit", code))
        self._tools_menu.setTitle(tr("menu_tools", code))
        self._view_menu.setTitle(tr("menu_view", code))
        self._lang_menu.setTitle(tr("menu_language", code))
        self._help_menu.setTitle(tr("menu_help", code))
        self.emu_folder_action.setText(tr("act_emu_folder", code))
        self.compare_action.setText(tr("act_compare", code))
        self.cmd_palette_action.setText(tr("act_cmd_palette", code))
        self.clear_recent_action.setText(tr("act_clear_recent", code))
        self.reset_settings_action.setText(tr("act_reset_settings", code))
        self.about_action.setText(tr("act_about", code))
        self._nav_hdr.setText(tr("sidebar_menu", code))
        self._tools_hdr.setText(tr("sidebar_tools", code))
        for key, str_key in (
            ("overview", "nav_overview"),
            ("garage", "nav_garage"),
            ("licenses", "nav_licenses"),
            ("events", "nav_events"),
            ("settings", "nav_settings"),
            ("card", "nav_card"),
        ):
            self._nav_buttons[key].setText(f"  {tr(str_key, code)}")
        self.side_doctor_btn.setText(f"  {tr('tool_doctor', code)}")
        self.side_hybrid_btn.setText(f"  {tr('tool_hybrid', code)}")
        self.side_extractor_btn.setText(f"  {tr('tool_extractor', code)}")
        self.side_theme_btn.setText(
            f"  {tr('theme_to_dark' if self._settings.theme == 'light' else 'theme_to_light', code)}"
        )
        self.side_lang_btn.setText(f"  {tr('lang_switch_btn', code)}")
        self._open_btn.setText(f" {tr('btn_open', code)}")
        self.backup_check.setText(tr("chk_backup", code))
        self._welcome.set_language(code)
        self.career_tab.set_language(code)
        self.garage_tab.set_language(code)
        self.licenses_tab.set_language(code)
        self.events_tab.set_language(code)
        self.settings_tab.set_language(code)
        self.card_browser_tab.set_language(code)
        self.gt1_editor.set_language(code)
        self._update_title()
        if self._container is None:
            self.statusBar().showMessage(tr("status_ready", code))
        if persist:
            save_settings(self._settings)

    def _on_backup_toggled(self, checked: bool) -> None:
        self._settings.auto_backup = checked
        save_settings(self._settings)

    def _navigate(self, key: str) -> None:
        self._refresh_nav_icons()
        if self._container is None:
            self.content_stack.setCurrentIndex(0)
            return
        if key == "card":
            self.content_stack.setCurrentIndex(3)
            return
        if self._active_game_id == GameId.GT1:
            mapping = {"overview": 0, "garage": 1, "licenses": 2}
            idx = mapping.get(key, 0)
            self.gt1_editor.setCurrentIndex(idx)
            self.content_stack.setCurrentIndex(2)
        else:
            mapping = {"overview": 0, "garage": 1, "licenses": 2, "events": 3, "settings": 4}
            idx = mapping.get(key, 0)
            if (
                idx == 0
                and isinstance(self._save_data, GT2SaveData)
                and self._commit_tabs_to_model(silent=True)
            ):
                self.career_tab.refresh_dashboard(self._save_data)
            self.gt2_stack.setCurrentIndex(idx)
            self.content_stack.setCurrentIndex(1)

    def _sync_action_states(self, editable: bool, can_export: bool, is_gt2: bool) -> None:
        can_save = editable or self._card_dirty
        self.save_btn.setEnabled(can_save)
        self.save_action.setEnabled(can_save)
        self.save_as_action.setEnabled(can_save)
        self.stockyard_action.setEnabled(editable and is_gt2)
        self.hybrid_action.setEnabled(editable and is_gt2)
        self.side_hybrid_btn.setEnabled(editable and is_gt2)
        self.side_doctor_btn.setEnabled(editable)
        self.doctor_action.setEnabled(editable)
        self.diff_action.setEnabled(editable)
        self.backups_action.setEnabled(can_export)
        self.export_mcs_action.setEnabled(can_export)

    def _set_editor_enabled(self, editable: bool, can_export: bool, is_gt2: bool = False) -> None:
        for key in ("overview", "garage", "licenses"):
            self._nav_buttons[key].setEnabled(editable)
        self._nav_buttons["events"].setEnabled(editable and is_gt2)
        self._nav_buttons["settings"].setEnabled(editable and is_gt2)
        self._nav_buttons["card"].setEnabled(can_export)
        self.slot_combo.setVisible(len(self._detected_saves) > 1)
        self.slot_combo.setEnabled(can_export)
        self.profile_combo.setVisible(editable and is_gt2)
        self.profile_combo.setEnabled(editable and is_gt2)
        self._sync_action_states(editable, can_export, is_gt2)
        self._refresh_undo_actions()

    def _refresh_undo_actions(self) -> None:
        self.undo_action.setEnabled(self._undo.can_undo)
        self.redo_action.setEnabled(self._undo.can_redo)
        u_lbl = self._undo.undo_label
        r_lbl = self._undo.redo_label
        self.undo_action.setText(f"&Undo: {u_lbl}" if u_lbl else "&Undo")
        self.redo_action.setText(f"&Redo: {r_lbl}" if r_lbl else "&Redo")
        tip = f"{self._undo.depth} undo step(s) available"
        self.undo_action.setToolTip(tip)
        self.redo_action.setToolTip(tip)

    def _update_title(self) -> None:
        base = "Turismo Editor"
        if self._container and self._container.path:
            star = " *" if (self._dirty or self._card_dirty) else ""
            self.setWindowTitle(f"{base} - {self._container.path.name}{star}")
            self.file_label.setText(self._container.path.name + star)
            save_lbl = tr("btn_save", self._settings.language)
            self.save_btn.setText(f" {save_lbl} *" if (self._dirty or self._card_dirty) else f" {save_lbl}")
        else:
            self.setWindowTitle(base)
            self.file_label.setText(tr("no_save", self._settings.language))
            self.save_btn.setText(f" {tr('btn_save', self._settings.language)}")

    def _mark_dirty(self) -> None:
        if self._applying_history:
            return
        if not self._dirty:
            self._dirty = True
            self._update_title()
        self._undo_debounce.start()

    def _flush_undo_snapshot(self) -> None:
        if self._applying_history or self._save_data is None:
            return
        if self._commit_tabs_to_model(silent=True):
            if isinstance(self._save_data, GT1SaveData):
                self._undo.push(self._save_data.to_bytes())
            else:
                enc = self._active_profile.text_encoding if self._active_profile else "ascii"
                self._undo.push(self._save_data.to_bytes(text_encoding=enc))
            self._refresh_undo_actions()

    def _on_card_mutated(self) -> None:
        self._card_dirty = True
        self.save_btn.setEnabled(True)
        self.save_action.setEnabled(True)
        self.save_as_action.setEnabled(True)
        self._update_title()
        if self._container is not None:
            self._detected_saves = self._registry.scan_container(self._container)
            self._populate_slot_combo()
        self.toast.show_message("Memory card updated in memory. Remember to Save.", "warn")

    def _jump_to_card_entry(self, entry_index: int) -> None:
        for idx, det in enumerate(self._detected_saves):
            if det.entry.entry_index == entry_index:
                self.slot_combo.setCurrentIndex(idx)
                self._nav_buttons["overview"].setChecked(True)
                self._navigate("overview")
                return

    def _confirm_discard_if_dirty(self) -> bool:
        if not (self._dirty or self._card_dirty):
            return True
        reply = QMessageBox.question(
            self,
            "Unsaved Changes",
            "You have unsaved changes. Discard them and continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    def _choose_open_file(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open PS1 Save File", "", FILE_FILTER)
        if path:
            self.open_file(Path(path))

    def _create_new_blank_card(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Create Blank PS1 Memory Card", "blank_card.mcr", "Raw PS1 Card (*.mcr *.mcd *.srm *.mc)"
        )
        if not path:
            return
        card = create_blank_memory_card(Path(path))
        card.save_to_path(create_backup=False)
        self.toast.show_message(f"Created blank 128 KB card: {Path(path).name}", "ok")

    def _populate_slot_combo(self) -> None:
        self.slot_combo.blockSignals(True)
        try:
            self.slot_combo.clear()
            for idx, item in enumerate(self._detected_saves):
                self.slot_combo.addItem(item.display_label, idx)
            if self._detected_saves:
                self.slot_combo.setCurrentIndex(0)
        finally:
            self.slot_combo.blockSignals(False)

    def open_file(self, path: Path) -> None:
        try:
            container = open_ps1_container(path)
            detected = self._registry.scan_container(container)
            if not detected:
                raise ValueError("No Gran Turismo 1 or Gran Turismo 2 save found in this file.")
        except (OSError, ValueError, RuntimeError, struct.error) as exc:
            logging.getLogger(__name__).exception("Failed to open save %s", path)
            QMessageBox.critical(self, "Failed to Open Save", str(exc))
            return

        self._container = container
        self._detected_saves = detected
        self._loaded_file_sig = _compute_file_sig(path)
        self._card_dirty = False
        self._settings.add_recent_file(path)
        save_settings(self._settings)
        self._welcome.set_recent_files(self._settings.existing_recent_files())
        self._populate_slot_combo()
        self.card_browser_tab.load(container)
        self._load_slot(0)

    def _load_gt2_into_tabs(self, detected: DetectedSave, save: GT2SaveData) -> None:
        if self._container is None:
            return
        self._applying_history = True
        try:
            self.career_tab.load(save, self._container.format.value, detected)
            self.garage_tab.load(save, self._active_profile)
            self.licenses_tab.load(save, self._active_profile)
            self.events_tab.load(save, self._active_profile)
            self.settings_tab.load(save, self._active_profile)
        finally:
            self._applying_history = False

    def _load_gt1_into_tabs(self, detected: DetectedSave, save: GT1SaveData) -> None:
        if self._container is None:
            return
        self._applying_history = True
        try:
            self.gt1_editor.load(save, self._container.format.value, detected)
        finally:
            self._applying_history = False

    def _update_status_pills(self, detected: DetectedSave) -> None:
        self.game_pill.set_state(detected.game_id.value, "accent")
        self.region_pill.set_state(detected.region, "info")
        self.region_pill.setVisible(True)
        if detected.checksum_valid is True:
            lbl = "EDC OK" if detected.game_id == GameId.GT1 else "CRC OK"
            self.crc_pill.set_state(lbl, "ok")
            self.crc_pill.setVisible(True)
        elif detected.checksum_valid is False:
            lbl = "EDC MISMATCH" if detected.game_id == GameId.GT1 else "CRC MISMATCH"
            self.crc_pill.set_state(lbl, "error")
            self.crc_pill.setVisible(True)
        else:
            self.crc_pill.setVisible(False)

    def _select_default_gt2_profile(self, serial: str) -> None:
        default_profile = pick_default_profile(serial, self._gt2_profiles)
        if default_profile is None:
            return
        self._active_profile = default_profile
        p_idx = self.profile_combo.findData(default_profile.id)
        self.profile_combo.blockSignals(True)
        try:
            if p_idx >= 0:
                self.profile_combo.setCurrentIndex(p_idx)
        finally:
            self.profile_combo.blockSignals(False)

    def _load_gt2_slot(self, detected: DetectedSave, payload: bytes) -> None:
        self._select_default_gt2_profile(detected.entry.serial)
        encoding = self._active_profile.text_encoding if self._active_profile else "ascii"
        handler = self._registry.get_handler(GameId.GT2)
        if handler is None:
            raise RuntimeError("GT2 game handler is not registered.")
        self._save_data = handler.parse(detected, payload, text_encoding=encoding)
        self._baseline_save_bytes = self._save_data.to_bytes(text_encoding=encoding)
        self._undo.reset(self._baseline_save_bytes)
        self._load_gt2_into_tabs(detected, self._save_data)
        self._set_editor_enabled(editable=True, can_export=True, is_gt2=True)
        self._nav_buttons["overview"].setChecked(True)
        self._refresh_nav_icons()
        self.gt2_stack.setCurrentIndex(0)
        self.content_stack.setCurrentIndex(1)

    def _load_gt1_slot(self, detected: DetectedSave, payload: bytes) -> None:
        handler = self._registry.get_handler(GameId.GT1)
        if handler is None:
            raise RuntimeError("GT1 game handler is not registered.")
        self._save_data = handler.parse(detected, payload)
        self._baseline_save_bytes = self._save_data.to_bytes()
        self._undo.reset(self._baseline_save_bytes)
        self._load_gt1_into_tabs(detected, self._save_data)
        self._set_editor_enabled(editable=True, can_export=True, is_gt2=False)
        self._nav_buttons["overview"].setChecked(True)
        self._refresh_nav_icons()
        self.gt1_editor.setCurrentIndex(0)
        self.content_stack.setCurrentIndex(2)

    def _load_slot(self, index: int) -> None:
        if self._container is None:
            return
        self._undo_debounce.stop()
        self._current_index = index
        detected = self._detected_saves[index]
        payload = self._container.read_entry_payload(detected.entry.entry_index)
        self._active_game_id = detected.game_id
        self._update_status_pills(detected)

        if detected.game_id == GameId.GT2 and detected.editable:
            self._load_gt2_slot(detected, payload)
        elif detected.game_id == GameId.GT1 and detected.editable:
            self._load_gt1_slot(detected, payload)
        else:
            self._save_data = None
            self._baseline_save_bytes = None
            self._undo = UndoStack(max_steps=50)
            self._set_editor_enabled(editable=False, can_export=True, is_gt2=False)
            self._nav_buttons["card"].setChecked(True)
            self._refresh_nav_icons()
            self.content_stack.setCurrentIndex(3)

        self._refresh_warnings()
        self._dirty = False
        self._update_title()
        self.statusBar().showMessage(f"Loaded {detected.display_label}")

    def _do_undo(self) -> None:
        self._flush_undo_snapshot()
        prev_bytes = self._undo.undo()
        if prev_bytes is None or not self._detected_saves:
            return
        detected = self._detected_saves[self._current_index]
        if self._active_game_id == GameId.GT1:
            self._save_data = GT1SaveData.from_bytes(prev_bytes)
            self._load_gt1_into_tabs(detected, self._save_data)
        else:
            encoding = self._active_profile.text_encoding if self._active_profile else "ascii"
            self._save_data = GT2SaveData.from_bytes(prev_bytes, text_encoding=encoding)
            self._load_gt2_into_tabs(detected, self._save_data)
        self._dirty = prev_bytes != self._baseline_save_bytes
        self._update_title()
        self._refresh_undo_actions()
        self.toast.show_message("Undid last change.", "info", 1600)

    def _do_redo(self) -> None:
        next_bytes = self._undo.redo()
        if next_bytes is None or not self._detected_saves:
            return
        detected = self._detected_saves[self._current_index]
        if self._active_game_id == GameId.GT1:
            self._save_data = GT1SaveData.from_bytes(next_bytes)
            self._load_gt1_into_tabs(detected, self._save_data)
        else:
            encoding = self._active_profile.text_encoding if self._active_profile else "ascii"
            self._save_data = GT2SaveData.from_bytes(next_bytes, text_encoding=encoding)
            self._load_gt2_into_tabs(detected, self._save_data)
        self._dirty = next_bytes != self._baseline_save_bytes
        self._update_title()
        self._refresh_undo_actions()
        self.toast.show_message("Redid change.", "info", 1600)

    def _open_doctor(self) -> None:
        if self._save_data is None or not self._detected_saves:
            return
        if not self._commit_tabs_to_model():
            return
        detected = self._detected_saves[self._current_index]
        dlg = SaveDoctorDialog(self._save_data, detected, self)
        dlg.exec()
        if dlg.did_fix:
            if isinstance(self._save_data, GT1SaveData):
                self._load_gt1_into_tabs(detected, self._save_data)
            else:
                self._load_gt2_into_tabs(detected, self._save_data)
            self._mark_dirty()
            self.toast.show_message("Save Doctor repairs applied. Remember to Save.", "ok")

    def _open_diff(self) -> None:
        if self._save_data is None or self._baseline_save_bytes is None:
            return
        if not self._commit_tabs_to_model():
            return
        if isinstance(self._save_data, GT1SaveData):
            before = GT1SaveData.from_bytes(self._baseline_save_bytes)
            changes = diff_gt1_save_data(before, self._save_data)
        else:
            encoding = self._active_profile.text_encoding if self._active_profile else "ascii"
            before = GT2SaveData.from_bytes(self._baseline_save_bytes, text_encoding=encoding)
            changes = diff_save_data(before, self._save_data, profile=self._active_profile)
        DiffPreviewDialog(changes, self).exec()

    def _open_backups(self) -> None:
        if self._container is None or self._container.path is None:
            return
        dlg = BackupHistoryDialog(self._container.path, self)
        dlg.exec()
        if dlg.restored:
            self.open_file(self._container.path)

    def _open_profile_extractor(self) -> None:
        dlg = ProfileExtractorDialog(self._gt2_profiles, self)
        if dlg.exec() and dlg.saved_profile_id:
            self._gt2_profiles = load_all_profiles()
            self.profile_combo.blockSignals(True)
            try:
                self.profile_combo.clear()
                for pid, profile in self._gt2_profiles.items():
                    self.profile_combo.addItem(profile.display_name, pid)
                idx = self.profile_combo.findData(dlg.saved_profile_id)
                if idx >= 0:
                    self.profile_combo.setCurrentIndex(idx)
            finally:
                self.profile_combo.blockSignals(False)
            self._on_profile_changed(self.profile_combo.currentIndex())
            self.toast.show_message("Custom profile saved & loaded.", "ok")

    def _refresh_warnings(self) -> None:
        if self._container is None or not self._detected_saves:
            self.warning_label.setVisible(False)
            return
        detected = self._detected_saves[self._current_index]
        msgs = list(self._container.container_warnings) + list(detected.warnings)
        if msgs:
            self.warning_label.setText("\n".join(msgs))
            self.warning_label.setVisible(True)
        else:
            self.warning_label.setVisible(False)

    def _on_slot_changed(self, combo_index: int) -> None:
        if self._container is None or combo_index < 0:
            return
        if not self._confirm_discard_if_dirty():
            self.slot_combo.blockSignals(True)
            self.slot_combo.setCurrentIndex(self._current_index)
            self.slot_combo.blockSignals(False)
            return
        self._load_slot(int(self.slot_combo.currentData()))

    def _on_profile_changed(self, _index: int) -> None:
        pid = self.profile_combo.currentData()
        profile = self._gt2_profiles.get(pid)
        if profile is None:
            return
        self._active_profile = profile
        self.garage_tab.update_profile(profile)
        self.licenses_tab.update_profile(profile)
        self.events_tab.update_profile(profile)
        self.settings_tab.update_profile(profile)

    def _commit_tabs_to_model(self, silent: bool = False) -> bool:
        if self._save_data is None:
            return False
        if isinstance(self._save_data, GT1SaveData):
            self.gt1_editor.apply_to(self._save_data)
            return True
        if silent:
            committed_cars = self.garage_tab.try_commit_silent()
            if committed_cars is None:
                return False
            self._save_data.cars = committed_cars
        else:
            if not self.garage_tab.apply_to(self._save_data):
                return False
        self.career_tab.apply_to(self._save_data)
        self.licenses_tab.apply_to(self._save_data)
        self.events_tab.apply_to(self._save_data)
        self.settings_tab.apply_to(self._save_data)
        return True

    def _confirm_psv_save(self) -> bool:
        if self._container is None or self._container.can_resign:
            return True
        proceed = QMessageBox.warning(
            self,
            "PS3 .psv Cannot Be Re-signed",
            "This file is a PS3 .psv save. Turismo Editor updates the internal game checksum, "
            "but cannot regenerate the Sony PS3 cryptographic signature. Save anyway?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return proceed == QMessageBox.StandardButton.Yes

    def _confirm_external_overwrite(self, dest: Path) -> bool:
        if (
            self._container is None
            or self._container.path is None
            or dest != self._container.path
            or not dest.exists()
            or self._loaded_file_sig is None
        ):
            return True
        now_sig = _compute_file_sig(dest)
        if now_sig is None or now_sig == self._loaded_file_sig:
            return True
        proceed_ext = QMessageBox.warning(
            self,
            "File Modified Externally",
            "This save file has changed on disk since you opened it "
            "(for example, by an emulator or another tool).\n\n"
            "Overwrite the external changes anyway?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return proceed_ext == QMessageBox.StandardButton.Yes

    def _build_active_payload(self, detected: DetectedSave, encoding: str) -> bytes | None:
        if self._container is None or self._save_data is None or not detected.editable:
            return None
        if not self._commit_tabs_to_model():
            return None
        handler = self._registry.get_handler(detected.game_id)
        if handler is None:
            raise RuntimeError(f"Handler not registered for {detected.game_id.value}.")
        orig_payload = self._container.read_entry_payload(detected.entry.entry_index)
        return handler.build(detected, orig_payload, self._save_data, text_encoding=encoding)

    def _refresh_after_save(
        self,
        detected: DetectedSave | None,
        encoding: str,
        backup: Path | None,
        snap: Path | None,
    ) -> None:
        if self._container is None:
            return
        if detected is not None and self._save_data is not None:
            if isinstance(self._save_data, GT1SaveData):
                self._baseline_save_bytes = self._save_data.to_bytes()
                self.gt1_editor.load(self._save_data, self._container.format.value, detected)
                crc_msg = f"EDC-32 0x{(detected.stored_crc32 or 0):08X}"
            else:
                self._baseline_save_bytes = self._save_data.to_bytes(text_encoding=encoding)
                self.career_tab.load(self._save_data, self._container.format.value, detected)
                crc_msg = f"CRC-32 0x{(detected.stored_crc32 or 0):08X}"
            self._update_status_pills(detected)
        else:
            crc_msg = "Memory card updated"

        self.card_browser_tab.load(self._container)
        self._refresh_warnings()
        self._dirty = False
        self._card_dirty = False
        self._update_title()
        suffix = f" · backup: {backup.name}" if backup else ""
        suffix += " · snapshot stored" if snap else ""
        msg = f"Saved cleanly ({crc_msg}){suffix}"
        self.toast.show_message(msg, "ok", 3800)
        self.statusBar().showMessage(msg)

    def _stage_active_save(self, encoding: str) -> tuple[bool, DetectedSave | None]:
        if not (self._container and self._save_data and self._detected_saves):
            return True, None
        detected = self._detected_saves[self._current_index]
        if not detected.editable:
            return True, detected
        new_payload = self._build_active_payload(detected, encoding)
        if new_payload is None:
            return False, detected
        self._container.write_entry_payload(detected.entry.entry_index, new_payload)
        return True, detected

    def _write_and_snapshot(self, dest: Path) -> tuple[Path | None, Path | None]:
        container = self._container
        if container is None:
            raise RuntimeError("No active PS1 container to save.")
        do_backup = self.backup_check.isChecked()
        snap = create_snapshot(dest) if (do_backup and dest.exists()) else None
        backup = container.save_to_path(target_path=dest, create_backup=do_backup)
        return backup, snap

    def _save_to(self, target_path: Path | None) -> None:
        if self._container is None:
            return
        dest = target_path or self._container.path
        if dest is None or not self._confirm_psv_save() or not self._confirm_external_overwrite(dest):
            return

        self._undo_debounce.stop()
        encoding = self._active_profile.text_encoding if self._active_profile else "ascii"
        ok, detected = self._stage_active_save(encoding)
        if not ok:
            return

        try:
            backup, snap = self._write_and_snapshot(dest)
        except (OSError, ValueError, RuntimeError, struct.error) as exc:
            logging.getLogger(__name__).exception("Failed to save %s", dest)
            QMessageBox.critical(self, "Save Failed", str(exc))
            return

        self._loaded_file_sig = _compute_file_sig(dest)
        self._refresh_after_save(detected, encoding, backup, snap)

    def _save_current(self) -> None:
        self._save_to(self._container.path if self._container else None)

    def _save_as(self) -> None:
        if self._container is None:
            return
        default = str(self._container.path) if self._container.path else ""
        path, _ = QFileDialog.getSaveFileName(self, "Save PS1 File As", default, FILE_FILTER)
        if path:
            self._save_to(Path(path))

    def _export_mcs(self) -> None:
        if self._container is None or not self._detected_saves:
            return
        detected = self._detected_saves[self._current_index]
        encoding = self._active_profile.text_encoding if self._active_profile else "ascii"
        payload_override: bytes | None = None
        if detected.editable and self._save_data is not None:
            payload_override = self._build_active_payload(detected, encoding)
            if payload_override is None:
                return

        default_name = f"{detected.entry.filename or 'turismo_save'}.mcs"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Slot as .mcs", default_name, "PS1 Single Save (*.mcs);;All Files (*)"
        )
        if not path:
            return
        try:
            self._container.export_entry_mcs(
                Path(path),
                entry_index=detected.entry.entry_index,
                payload_override=payload_override,
            )
        except (OSError, ValueError, RuntimeError, struct.error) as exc:
            logging.getLogger(__name__).exception("Failed to export .mcs to %s", path)
            QMessageBox.critical(self, "Export Failed", str(exc))
            return
        self.toast.show_message(f"Exported {Path(path).name}", "ok")

    def _open_emulator_folder(self) -> None:
        if not self._confirm_discard_if_dirty():
            return
        folders = detect_emulator_memcard_folders()
        if not folders:
            QMessageBox.information(
                self,
                "No Emulator Folders Found",
                "No standard DuckStation, RetroArch, ePSXe, or Mednafen memcard folders were detected.",
            )
            return
        if len(folders) == 1:
            start_dir = str(folders[0].path)
        else:
            choices = [f"{f.name}: {f.path}" for f in folders]
            picked, ok = QInputDialog.getItem(
                self, "Select Emulator Memcard Folder", "Detected folders:", choices, 0, False
            )
            if not ok:
                return
            start_dir = str(folders[choices.index(picked)].path)
        path, _ = QFileDialog.getOpenFileName(self, "Open PS1 Save File", start_dir, FILE_FILTER)
        if path:
            self.open_file(Path(path))

    def _transfer_car_into_open_gt2(self, car: GarageCar) -> bool:
        if self._active_game_id != GameId.GT2 or not isinstance(self._save_data, GT2SaveData):
            return False
        return self.garage_tab.add_car(car)

    def _open_compare(self) -> None:
        left_path = self._container.path if (self._container and self._container.path) else None
        transfer_cb = (
            self._transfer_car_into_open_gt2
            if (self._active_game_id == GameId.GT2 and isinstance(self._save_data, GT2SaveData))
            else None
        )
        CompareSavesDialog(
            self._registry,
            profile=self._active_profile,
            initial_left_path=left_path,
            on_transfer_gt2_car=transfer_cb,
            parent=self,
        ).exec()

    def _build_palette_commands(self) -> list[PaletteCommand]:
        cmds: list[PaletteCommand] = [
            PaletteCommand("Open Save File...", "File", self._choose_open_file),
            PaletteCommand("Open Emulator Memcard Folder...", "File", self._open_emulator_folder),
            PaletteCommand("New Blank Memory Card...", "File", self._create_new_blank_card),
            PaletteCommand("Compare Two Saves & Transfer...", "Tools", self._open_compare),
            PaletteCommand("Profile Extractor / Manager...", "Tools", self._open_profile_extractor),
            PaletteCommand("Toggle Dark / Light Theme", "View", self._toggle_theme),
            PaletteCommand("Switch Language (EN / ID)", "View", self._toggle_language),
            PaletteCommand("Clear Recent Saves", "View", self._clear_recent_saves),
            PaletteCommand("Reset App Settings to Default...", "View", self._reset_app_settings),
            PaletteCommand("About Turismo Editor...", "Help", self._open_about),
        ]
        if self._container is not None:
            cmds.append(PaletteCommand("Save", "File", self._save_current))
            cmds.append(PaletteCommand("Save As...", "File", self._save_as))
            cmds.append(PaletteCommand("Time-Machine Backups...", "Tools", self._open_backups))
            cmds.append(PaletteCommand("Open Memory Card Browser", "Navigate", lambda: self._jump_nav("card")))
        if self._save_data is not None:
            cmds.append(PaletteCommand("Save Doctor...", "Tools", self._open_doctor))
            cmds.append(PaletteCommand("Preview Changes (Diff)...", "Tools", self._open_diff))
            for key, label in (
                ("overview", "Overview & Career"),
                ("garage", "Garage"),
                ("licenses", "Licenses"),
            ):
                cmds.append(PaletteCommand(label, "Navigate", lambda k=key: self._jump_nav(k)))
        if self._active_game_id == GameId.GT2 and isinstance(self._save_data, GT2SaveData):
            cmds.append(PaletteCommand("Events & Arcade", "Navigate", lambda: self._jump_nav("events")))
            cmds.append(PaletteCommand("Settings & Machine Test", "Navigate", lambda: self._jump_nav("settings")))
            cmds.append(PaletteCommand("Guided Hybrid Studio...", "Tools", self.garage_tab.open_hybrid_studio))
            cmds.append(PaletteCommand("External Stockyard...", "Tools", self.garage_tab.open_stockyard_dialog))
            for idx, lbl in self.garage_tab.car_search_entries():
                cmds.append(
                    PaletteCommand(lbl, "Garage Car", lambda i=idx: self._jump_to_gt2_car(i))
                )
        return cmds

    def _jump_nav(self, key: str) -> None:
        if key in self._nav_buttons and self._nav_buttons[key].isEnabled():
            self._nav_buttons[key].setChecked(True)
            self._navigate(key)

    def _jump_to_gt2_car(self, index: int) -> None:
        self._jump_nav("garage")
        self.garage_tab.select_car(index)

    def _open_command_palette(self) -> None:
        lang = self._settings.language
        dlg = CommandPaletteDialog(
            self._build_palette_commands(),
            title=tr("cmd_palette_title", lang),
            placeholder=tr("cmd_palette_hint", lang),
            parent=self,
        )
        dlg.exec()

    def _clear_recent_saves(self) -> None:
        self._settings.recent_files = []
        save_settings(self._settings)
        self._welcome.set_recent_files([])
        self.toast.show_message(tr("recent_cleared", self._settings.language), "info", 2200)

    def _reset_app_settings(self) -> None:
        lang = self._settings.language
        reply = QMessageBox.question(
            self,
            tr("reset_confirm_title", lang),
            tr("reset_confirm_body", lang),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._settings = reset_settings_to_default()
        self._apply_theme("dark", persist=False)
        self._apply_language("en", persist=False)
        self.backup_check.setChecked(True)
        self._welcome.set_recent_files([])
        self.toast.show_message(tr("reset_done", "en"), "ok", 2800)

    def _open_about(self) -> None:
        AboutDialog(self._settings.language, self).exec()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        if not urls:
            return
        local_path = Path(urls[0].toLocalFile())
        if local_path.is_file() and self._confirm_discard_if_dirty():
            self.open_file(local_path)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._confirm_discard_if_dirty():
            event.accept()
        else:
            event.ignore()
