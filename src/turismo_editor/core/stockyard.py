"""Unlimited external car library ('Stockyard') backed by SQLite + shareable JSON build cards."""

from __future__ import annotations

import base64
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from turismo_editor.containers.ps1_card import atomic_write_bytes
from turismo_editor.core.settings import get_app_data_dir
from turismo_editor.games.gt2.models import GARAGE_CAR_SIZE, GarageCar

DEFAULT_STOCKYARD_PATH = get_app_data_dir() / "stockyard.db"
SCHEMA_VERSION = 1


@dataclass(frozen=True)
class StockyardEntry:
    """One stored car inside the external Stockyard database."""

    id: int
    game: str
    car_id: str
    body_id: str
    label: str
    displayed_power: int
    displayed_weight: int
    car_value: int
    tags: str
    notes: str
    raw_bytes: bytes
    added_at: str


class StockyardDB:
    """Lightweight stdlib SQLite store lifting GT2's 100-car garage limit."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DEFAULT_STOCKYARD_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            current_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if current_version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Stockyard database schema version {current_version} is newer "
                    f"than supported version {SCHEMA_VERSION}."
                )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS stockyard_cars (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game TEXT NOT NULL,
                    car_id TEXT NOT NULL,
                    body_id TEXT NOT NULL,
                    label TEXT NOT NULL,
                    displayed_power INTEGER NOT NULL,
                    displayed_weight INTEGER NOT NULL,
                    car_value INTEGER NOT NULL,
                    tags TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    raw_bytes BLOB NOT NULL,
                    added_at TEXT NOT NULL
                )
                """
            )
            if current_version < SCHEMA_VERSION:
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()

    def schema_version(self) -> int:
        with closing(self._connect()) as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])

    def backup_db(self, dest_path: Path) -> Path:
        """Write an atomic snapshot of the SQLite database to dest_path."""
        target = dest_path.resolve()
        if target == self.db_path.resolve():
            raise ValueError("Backup destination must differ from the active database path.")
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".stockyard_bak_", suffix=".db", dir=str(target.parent))
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            with closing(self._connect()) as src, closing(sqlite3.connect(str(tmp_path))) as dst:
                src.backup(dst)
            os.replace(tmp_path, target)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return target

    def add_gt2_car(
        self, car: GarageCar, label: str = "", tags: str = "", notes: str = ""
    ) -> int:
        raw = car.to_bytes()
        display_label = label.strip() or car.car_id or "Unnamed Car"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                """
                INSERT INTO stockyard_cars
                    (game, car_id, body_id, label, displayed_power, displayed_weight,
                     car_value, tags, notes, raw_bytes, added_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "GT2",
                    car.car_id,
                    car.body_id,
                    display_label,
                    int(car.displayed_power),
                    int(car.displayed_weight),
                    int(car.car_value),
                    tags.strip(),
                    notes.strip(),
                    raw,
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def list_cars(self, game: str = "GT2", query: str = "") -> list[StockyardEntry]:
        needle = f"%{query.strip().lower()}%"
        with closing(self._connect()) as conn:
            if query.strip():
                rows = conn.execute(
                    """
                    SELECT id, game, car_id, body_id, label, displayed_power, displayed_weight,
                           car_value, tags, notes, raw_bytes, added_at
                    FROM stockyard_cars
                    WHERE game = ?
                      AND (LOWER(label) LIKE ? OR LOWER(car_id) LIKE ?
                           OR LOWER(tags) LIKE ? OR LOWER(notes) LIKE ?)
                    ORDER BY id DESC
                    """,
                    (game, needle, needle, needle, needle),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, game, car_id, body_id, label, displayed_power, displayed_weight,
                           car_value, tags, notes, raw_bytes, added_at
                    FROM stockyard_cars
                    WHERE game = ?
                    ORDER BY id DESC
                    """,
                    (game,),
                ).fetchall()
        return [
            StockyardEntry(
                id=r[0],
                game=r[1],
                car_id=r[2],
                body_id=r[3],
                label=r[4],
                displayed_power=r[5],
                displayed_weight=r[6],
                car_value=r[7],
                tags=r[8],
                notes=r[9],
                raw_bytes=bytes(r[10]),
                added_at=r[11],
            )
            for r in rows
        ]

    def get_car(self, entry_id: int) -> StockyardEntry | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                """
                SELECT id, game, car_id, body_id, label, displayed_power, displayed_weight,
                       car_value, tags, notes, raw_bytes, added_at
                FROM stockyard_cars WHERE id = ?
                """,
                (entry_id,),
            ).fetchone()
        if row is None:
            return None
        return StockyardEntry(
            id=row[0],
            game=row[1],
            car_id=row[2],
            body_id=row[3],
            label=row[4],
            displayed_power=row[5],
            displayed_weight=row[6],
            car_value=row[7],
            tags=row[8],
            notes=row[9],
            raw_bytes=bytes(row[10]),
            added_at=row[11],
        )

    def delete_car(self, entry_id: int) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM stockyard_cars WHERE id = ?", (entry_id,))
            conn.commit()


def export_car_build_card_json(
    car: GarageCar,
    output_path: Path,
    label: str = "",
    tags: str = "",
    notes: str = "",
) -> None:
    """Export a shareable human-readable `.json` car build card (with lossless raw base64)."""
    raw = car.to_bytes()
    doc = {
        "format": "turismo_editor_gt2_car_card",
        "version": 1,
        "label": label or car.car_id,
        "tags": tags,
        "notes": notes,
        "summary": {
            "car_id": car.car_id,
            "body_id": car.body_id,
            "colour": car.colour,
            "wheel_code": car.wheel_code,
            "displayed_power": car.displayed_power,
            "displayed_torque": car.displayed_torque,
            "displayed_weight": car.displayed_weight,
            "car_value": car.car_value,
            "racing_modified": car.racing_modified,
            "has_cvt_behaviour": car.has_cvt_behaviour,
        },
        "raw_base64": base64.b64encode(raw).decode("ascii"),
    }
    atomic_write_bytes(output_path, json.dumps(doc, indent=2).encode("utf-8"), create_backup=False)


def import_car_build_card_json(input_path: Path) -> tuple[GarageCar, str, str, str]:
    """Load a `.json` build card back into `(GarageCar, label, tags, notes)`."""
    doc = json.loads(input_path.read_text(encoding="utf-8"))
    if doc.get("format") != "turismo_editor_gt2_car_card":
        raise ValueError("Not a valid Turismo Editor GT2 car build card JSON file.")
    raw = base64.b64decode(doc["raw_base64"])
    if len(raw) != GARAGE_CAR_SIZE:
        raise ValueError(f"Expected {GARAGE_CAR_SIZE} car bytes, got {len(raw)}.")
    return (
        GarageCar.from_bytes(raw),
        str(doc.get("label", "")),
        str(doc.get("tags", "")),
        str(doc.get("notes", "")),
    )
