"""Time-Machine versioned backup manager with atomic writes, stats, and pruning."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import shutil

from turismo_editor.containers.ps1_card import atomic_write_bytes

BACKUP_DIR_NAME = ".turismo_backups"
DEFAULT_MAX_BACKUPS = 20


@dataclass(frozen=True)
class BackupSnapshot:
    """Metadata for a single timestamped backup snapshot."""

    backup_path: Path
    created_at: datetime
    size_bytes: int

    @property
    def display_label(self) -> str:
        stamp = self.created_at.strftime("%Y-%m-%d %H:%M:%S")
        return f"{stamp}  ({self.size_bytes:,} bytes)  —  {self.backup_path.name}"


def backup_folder_for(save_path: Path) -> Path:
    """Return the dedicated snapshot directory alongside `save_path`."""
    safe_name = save_path.name.replace(" ", "_")
    return save_path.parent / BACKUP_DIR_NAME / safe_name


def prune_snapshots(save_path: Path, max_backups: int = DEFAULT_MAX_BACKUPS) -> int:
    """Remove intermediate snapshots beyond `max_backups`, keeping baseline + newest ones."""
    folder = backup_folder_for(save_path)
    if not folder.is_dir() or max_backups < 2:
        return 0
    snapshots = sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.name)
    if len(snapshots) <= max_backups:
        return 0
    baseline = snapshots[0]
    removable = snapshots[1 : len(snapshots) - (max_backups - 1)]
    removed = 0
    for old in removable:
        if old != baseline and old.is_file():
            old.unlink()
            removed += 1
    return removed


def backup_folder_stats(save_path: Path) -> tuple[int, int]:
    """Return `(snapshot_count, total_bytes)` for `save_path`'s backup folder."""
    folder = backup_folder_for(save_path)
    if not folder.is_dir():
        return 0, 0
    files = [p for p in folder.iterdir() if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def create_snapshot(
    save_path: Path,
    max_backups: int = DEFAULT_MAX_BACKUPS,
    now: datetime | None = None,
) -> Path | None:
    """Atomically create a timestamped snapshot of `save_path` and prune old excess ones.

    The very first snapshot is always retained as the pristine baseline copy when pruning.
    """
    if not save_path.exists():
        return None
    folder = backup_folder_for(save_path)
    folder.mkdir(parents=True, exist_ok=True)
    ts = (now or datetime.now(timezone.utc)).strftime("%Y%m%d_%H%M%S_%f")
    dest = folder / f"{ts}{save_path.suffix}"
    atomic_write_bytes(dest, save_path.read_bytes(), create_backup=False)
    prune_snapshots(save_path, max_backups=max_backups)
    return dest


def list_snapshots(save_path: Path) -> list[BackupSnapshot]:
    """Return available snapshots for `save_path`, newest first."""
    folder = backup_folder_for(save_path)
    if not folder.is_dir():
        return []
    items: list[BackupSnapshot] = []
    for p in folder.iterdir():
        if not p.is_file():
            continue
        stat = p.stat()
        created = datetime.fromtimestamp(stat.st_mtime)
        items.append(BackupSnapshot(backup_path=p, created_at=created, size_bytes=stat.st_size))
    items.sort(key=lambda s: s.backup_path.name, reverse=True)
    return items


def restore_snapshot(snapshot_path: Path, target_path: Path) -> Path | None:
    """Restore `snapshot_path` onto `target_path`, taking a safety snapshot first."""
    safety = create_snapshot(target_path) if target_path.exists() else None
    shutil.copy2(snapshot_path, target_path)
    return safety
