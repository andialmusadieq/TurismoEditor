"""Lightweight persistent preferences (theme, recent files) with portable.flag support."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import sys

from turismo_editor.containers.ps1_card import atomic_write_bytes

MAX_RECENT_FILES = 8


def get_app_data_dir() -> Path:
    """Return portable folder next to executable when `portable.flag` exists, else `~/.turismo_editor`."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / "portable.flag").exists():
            return exe_dir / "data"
    else:
        cwd_flag = Path.cwd() / "portable.flag"
        if cwd_flag.exists():
            return Path.cwd() / "data"
    return Path.home() / ".turismo_editor"


def get_settings_path() -> Path:
    return get_app_data_dir() / "settings.json"


@dataclass
class AppSettings:
    """User preferences persisted as compact JSON."""

    theme: str = "dark"  # "dark" | "light"
    language: str = "en"  # "en" | "id"
    recent_files: list[str] = field(default_factory=list)
    auto_backup: bool = True

    def add_recent_file(self, path: str | Path) -> None:
        norm = str(Path(path).resolve())
        self.recent_files = [p for p in self.recent_files if p != norm]
        self.recent_files.insert(0, norm)
        self.recent_files = self.recent_files[:MAX_RECENT_FILES]

    def existing_recent_files(self) -> list[Path]:
        out: list[Path] = []
        for raw in self.recent_files:
            p = Path(raw)
            if p.is_file():
                out.append(p)
        return out


def load_settings(path: Path | None = None) -> AppSettings:
    target = path or get_settings_path()
    if not target.is_file():
        return AppSettings()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        theme = raw.get("theme", "dark")
        if theme not in ("dark", "light"):
            theme = "dark"
        language = raw.get("language", "en")
        if language not in ("en", "id"):
            language = "en"
        recent = [str(x) for x in raw.get("recent_files", []) if isinstance(x, str)]
        auto_backup = bool(raw.get("auto_backup", True))
        return AppSettings(
            theme=theme,
            language=language,
            recent_files=recent[:MAX_RECENT_FILES],
            auto_backup=auto_backup,
        )
    except (OSError, ValueError, TypeError):
        return AppSettings()


def reset_settings_to_default(path: Path | None = None) -> AppSettings:
    """Reset app preferences (`theme`, `language`, `auto_backup`, `recent_files`) only.

    Leaves user data (`stockyard.db`, custom profiles, and save backups) untouched.
    """
    defaults = AppSettings()
    save_settings(defaults, path=path)
    return defaults


def save_settings(settings: AppSettings, path: Path | None = None) -> Path:
    target = path or get_settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "theme": settings.theme,
        "language": settings.language,
        "recent_files": settings.recent_files[:MAX_RECENT_FILES],
        "auto_backup": settings.auto_backup,
    }
    atomic_write_bytes(target, (json.dumps(payload, indent=2) + "\n").encode("utf-8"), create_backup=False)
    return target
