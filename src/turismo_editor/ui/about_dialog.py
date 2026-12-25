"""About dialog showing version, portable mode, local paths, and keyboard shortcuts."""

from __future__ import annotations

from pathlib import Path
import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from turismo_editor import __version__
from turismo_editor.core.i18n import tr
from turismo_editor.core.logging_utils import get_log_path
from turismo_editor.core.settings import get_app_data_dir, get_settings_path
from turismo_editor.games.gt2.profiles import get_user_profiles_dir
from turismo_editor.ui.theme import draw_app_emblem


def _is_portable_mode() -> bool:
    if getattr(sys, "frozen", False):
        return (Path(sys.executable).resolve().parent / "portable.flag").exists()
    return (Path.cwd() / "portable.flag").exists()


class AboutDialog(QDialog):
    """Compact About & Shortcuts dialog for Turismo Editor."""

    def __init__(self, lang: str = "en", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lang = lang
        self.setWindowTitle(tr("about_title", lang))
        self.resize(540, 440)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(draw_app_emblem(56))
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Turismo Editor")
        title.setObjectName("brandTitle")
        ver = QLabel(f"v{__version__}  ·  Gran Turismo 1 & 2 (PS1) Save Toolkit")
        ver.setObjectName("secondaryLabel")
        note = QLabel(tr("about_cleanroom", lang))
        note.setObjectName("mutedLabel")
        note.setWordWrap(True)
        title_col.addWidget(title)
        title_col.addWidget(ver)
        title_col.addWidget(note)
        header.addWidget(logo)
        header.addSpacing(10)
        header.addLayout(title_col, 1)
        root.addLayout(header)

        paths_grp = QGroupBox(tr("about_paths", lang))
        pf = QFormLayout(paths_grp)
        mode_lbl = QLabel("Portable (portable.flag)" if _is_portable_mode() else "Standard (User Profile)")
        mode_lbl.setObjectName("monoValue")
        pf.addRow("Mode:", mode_lbl)
        for lbl, val in (
            ("Data:", str(get_app_data_dir())),
            ("Settings:", str(get_settings_path())),
            ("Log:", str(get_log_path())),
            ("Profiles:", str(get_user_profiles_dir("gt2"))),
        ):
            v_lbl = QLabel(val)
            v_lbl.setObjectName("monoMuted")
            v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            v_lbl.setWordWrap(True)
            pf.addRow(lbl, v_lbl)
        root.addWidget(paths_grp)

        keys_grp = QGroupBox(tr("about_shortcuts", lang))
        kf = QFormLayout(keys_grp)
        kf.setHorizontalSpacing(18)
        for combo, desc in (
            ("Ctrl+O", tr("btn_open", lang)),
            ("Ctrl+S / Ctrl+Shift+S", f"{tr('btn_save', lang)} / Save As"),
            ("Ctrl+Z / Ctrl+Y", "Undo / Redo"),
            ("Ctrl+T", tr("theme_to_light", lang) + " / " + tr("theme_to_dark", lang)),
            ("Ctrl+K", tr("cmd_palette_title", lang)),
        ):
            c_lbl = QLabel(combo)
            c_lbl.setObjectName("monoValue")
            kf.addRow(c_lbl, QLabel(desc))
        root.addWidget(keys_grp)

        btns = QHBoxLayout()
        open_dir = QPushButton(tr("about_open_data", lang))
        open_dir.clicked.connect(self._open_data_folder)
        close_btn = QPushButton(tr("btn_close", lang))
        close_btn.setObjectName("primaryBtn")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(open_dir)
        btns.addStretch(1)
        btns.addWidget(close_btn)
        root.addLayout(btns)

    def _open_data_folder(self) -> None:
        folder = get_app_data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
