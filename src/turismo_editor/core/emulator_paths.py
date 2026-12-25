"""Auto-detection for common PS1 emulator memory card folders (DuckStation, RetroArch, ePSXe)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class EmulatorFolder:
    """One discovered emulator memory card directory on the local machine."""

    name: str
    path: Path


def _candidate_folders() -> list[tuple[str, Path]]:
    home = Path.home()
    candidates: list[tuple[str, Path]] = []

    if os.name == "nt":
        docs = home / "Documents"
        appdata = Path(os.environ["APPDATA"]) if os.environ.get("APPDATA") else None
        local = Path(os.environ["LOCALAPPDATA"]) if os.environ.get("LOCALAPPDATA") else None
        candidates.extend(
            [
                ("DuckStation", docs / "DuckStation" / "memcards"),
                ("RetroArch (saves)", home / "RetroArch" / "saves"),
                ("RetroArch (C:)", Path("C:/RetroArch-Win64/saves")),
                ("RetroArch (C: default)", Path("C:/RetroArch/saves")),
                ("ePSXe", Path("C:/ePSXe/memcards")),
                ("Mednafen", home / ".mednafen" / "sav"),
            ]
        )
        if appdata is not None:
            candidates.append(("RetroArch (AppData)", appdata / "RetroArch" / "saves"))
            candidates.append(("DuckStation (AppData)", appdata / "DuckStation" / "memcards"))
        if local is not None:
            candidates.append(("DuckStation (LocalAppData)", local / "DuckStation" / "memcards"))
    else:
        xdg_data = Path(os.environ["XDG_DATA_HOME"]) if os.environ.get("XDG_DATA_HOME") else home / ".local" / "share"
        xdg_cfg = Path(os.environ["XDG_CONFIG_HOME"]) if os.environ.get("XDG_CONFIG_HOME") else home / ".config"
        candidates.extend(
            [
                ("DuckStation", xdg_data / "duckstation" / "memcards"),
                ("DuckStation (Flatpak)", home / ".var/app/org.duckstation.DuckStation/data/duckstation/memcards"),
                ("RetroArch", xdg_cfg / "retroarch" / "saves"),
                ("RetroArch (Flatpak)", home / ".var/app/org.libretro.RetroArch/config/retroarch/saves"),
                ("Mednafen", home / ".mednafen" / "sav"),
            ]
        )
    return candidates


def detect_emulator_memcard_folders(
    extra_candidates: list[tuple[str, Path]] | None = None,
) -> list[EmulatorFolder]:
    """Return existing, deduplicated PS1 emulator memory card directories."""
    seen: set[Path] = set()
    found: list[EmulatorFolder] = []
    source = list(_candidate_folders()) + list(extra_candidates or [])
    for name, path in source:
        try:
            if not path.is_dir():
                continue
            resolved = path.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        found.append(EmulatorFolder(name=name, path=resolved))
    return found
