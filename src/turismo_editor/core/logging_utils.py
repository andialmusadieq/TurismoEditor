"""Rotating local file logging for GUI/frozen builds where no console is attached."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
from types import TracebackType

from turismo_editor.core.settings import get_app_data_dir

LOG_DIR_NAME = "logs"
LOG_FILE_NAME = "turismo_editor.log"
MAX_LOG_BYTES = 512 * 1024  # 512 KB
BACKUP_COUNT = 3

_CONFIGURED = False


def get_log_path() -> Path:
    """Return the active log file location (respects `portable.flag`)."""
    return get_app_data_dir() / LOG_DIR_NAME / LOG_FILE_NAME


def setup_logging(log_path: Path | None = None) -> Path:
    """Configure the package rotating file logger once and return the log path."""
    global _CONFIGURED
    target = log_path or get_log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("turismo_editor")
    if not _CONFIGURED or log_path is not None:
        logger.setLevel(logging.INFO)
        for existing in list(logger.handlers):
            if isinstance(existing, RotatingFileHandler):
                existing.close()
                logger.removeHandler(existing)
        handler = RotatingFileHandler(
            target,
            maxBytes=MAX_LOG_BYTES,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        logger.addHandler(handler)
        if log_path is None:
            _CONFIGURED = True
    return target


def install_excepthook(logger_name: str = "turismo_editor") -> None:
    """Record uncaught exceptions to the rotating log file without hiding them."""
    default_hook = sys.excepthook

    def _hook(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_tb: TracebackType | None,
    ) -> None:
        if not issubclass(exc_type, KeyboardInterrupt):
            logging.getLogger(logger_name).critical(
                "Unhandled exception", exc_info=(exc_type, exc_value, exc_tb)
            )
        default_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = _hook
