"""Application entrypoint for Turismo Editor."""

from __future__ import annotations

import contextlib
import ctypes
import logging
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from turismo_editor import __version__
from turismo_editor.core.logging_utils import install_excepthook, setup_logging
from turismo_editor.ui.main_window import MainWindow
from turismo_editor.ui.theme import draw_app_emblem


def _enable_per_monitor_dpi() -> None:
    """Request Per-Monitor V2 DPI awareness before QApplication initializes."""
    if sys.platform == "win32":
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        with contextlib.suppress(AttributeError, OSError):
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )


def _build_window_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(draw_app_emblem(s, dpr=1.0))
    return icon


def main(argv: list[str] | None = None) -> int:
    log_path = setup_logging()
    install_excepthook()
    _enable_per_monitor_dpi()

    args = list(sys.argv[1:] if argv is None else argv)
    app = QApplication(sys.argv[:1] + args)
    screen = app.primaryScreen()
    dpr = screen.devicePixelRatio() if screen is not None else 1.0
    dpi = screen.logicalDotsPerInch() if screen is not None else 96.0
    logging.getLogger("turismo_editor.app").info(
        "Starting Turismo Editor v%s (dpr=%.2f, logical_dpi=%.1f, log: %s)",
        __version__,
        dpr,
        dpi,
        log_path,
    )

    app.setApplicationName("Turismo Editor")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setWindowIcon(_build_window_icon())

    window = MainWindow()
    window.show()

    if args:
        candidate = Path(args[0])
        if candidate.is_file():
            window.open_file(candidate)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
