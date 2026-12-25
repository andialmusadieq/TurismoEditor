"""Disc/ISO-9660 inspector and CSV/TSV/pipe/JSON profile extractor for GT1/GT2 mods."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import struct
from typing import BinaryIO

from turismo_editor.containers.ps1_card import extract_serial
from turismo_editor.games.gt1.profiles import detect_gt1_region
from turismo_editor.games.gt2.encoding import encode_car_id, safe_decode_car_id
from turismo_editor.games.gt2.profiles import SaveProfile, detect_region, save_profile_to_file

_HEX8_RE = re.compile(r"^[0-9A-Fa-f]{8}$")
_ISO_PVD_SECTOR = 16
_SECTOR_MODES: tuple[tuple[int, int], ...] = (
    (2048, 0),  # Standard ISO-9660
    (2352, 24),  # PS1 Raw MODE2/2352 Form 1 (12B sync + 4B header + 8B subheader)
    (2352, 16),  # MODE1/2352
)


@dataclass(frozen=True)
class DiscInspection:
    """Metadata extracted from a user-supplied PS1 disc image (.iso / .bin / .cue)."""

    path: Path
    sector_size: int
    volume_id: str
    serial: str
    region: str
    root_files: tuple[str, ...]
    has_gt2_vol: bool
    has_gt1_car_dat: bool
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ImportSummary:
    """Counts returned after importing car or event mappings into a profile."""

    cars_added: int = 0
    events_added: int = 0
    skipped_invalid: int = 0


def _resolve_disc_data_path(path: Path) -> Path:
    """Follow a .cue sheet to its referenced primary .bin/.iso data track if needed."""
    if path.suffix.lower() != ".cue":
        return path
    cue_text = path.read_text(encoding="utf-8", errors="ignore")
    match = re.search(r'FILE\s+"([^"]+)"', cue_text, flags=re.IGNORECASE)
    if match:
        base_dir = path.parent.resolve()
        candidate = (base_dir / match.group(1)).resolve()
        if not candidate.is_relative_to(base_dir):
            raise ValueError(f"Unsafe track path outside cue folder: {match.group(1)}")
        if candidate.is_file():
            return candidate
    raise ValueError(f"Could not locate referenced track binary inside {path.name}")


def _read_iso_sector(handle: BinaryIO, sector_index: int, sector_size: int, data_offset: int) -> bytes:
    handle.seek(sector_index * sector_size + data_offset)
    return handle.read(2048)


def _detect_iso_geometry(handle: BinaryIO) -> tuple[int, int, bytes]:
    for sector_size, data_offset in _SECTOR_MODES:
        sec = _read_iso_sector(handle, _ISO_PVD_SECTOR, sector_size, data_offset)
        if len(sec) == 2048 and sec[0] == 1 and sec[1:6] == b"CD001":
            return sector_size, data_offset, sec
    raise ValueError("Unsupported disc image: ISO-9660 'CD001' volume descriptor not found.")


def _list_root_directory(handle: BinaryIO, pvd: bytes, sector_size: int, data_offset: int) -> list[str]:
    root_rec = pvd[156 : 156 + 34]
    (lba,) = struct.unpack_from("<I", root_rec, 2)
    (dir_size,) = struct.unpack_from("<I", root_rec, 10)
    sectors_needed = max(1, (dir_size + 2047) // 2048)
    raw = bytearray()
    for s in range(sectors_needed):
        raw.extend(_read_iso_sector(handle, lba + s, sector_size, data_offset))

    names: list[str] = []
    pos = 0
    limit = min(len(raw), dir_size)
    while pos < limit:
        rec_len = raw[pos]
        if rec_len == 0:
            next_sector = ((pos // 2048) + 1) * 2048
            if next_sector >= limit:
                break
            pos = next_sector
            continue
        name_len = raw[pos + 32]
        name_bytes = bytes(raw[pos + 33 : pos + 33 + name_len])
        if name_bytes not in (b"\x00", b"\x01"):
            name = name_bytes.decode("ascii", errors="ignore").split(";")[0]
            if name:
                names.append(name)
        pos += rec_len
    return names


def _extract_disc_serial(root_files: list[str], volume_id: str) -> str:
    for fname in root_files:
        # Boot executables look like SCUS_944.88 -> normalize to SCUS-94488
        m = re.fullmatch(r"(SC[A-Z]{2}|SL[A-Z]{2})_(\d{3})\.(\d{2})", fname.upper())
        if m:
            return f"{m.group(1)}-{m.group(2)}{m.group(3)}"
    return extract_serial(volume_id)


def _build_disc_notes(has_gt2_vol: bool, has_gt1_car: bool) -> list[str]:
    notes: list[str] = []
    if has_gt2_vol:
        notes.append("Found GT2.VOL archive in disc root.")
    if has_gt1_car:
        notes.append("Found GT1 CAR.DAT / CARINF.DAT database reference.")
    return notes or ["No GT2.VOL or GT1 CAR.DAT found at root; verify this is a GT1/GT2 disc image."]


def inspect_ps1_disc_image(disc_path: str | Path) -> DiscInspection:
    """Inspect a legal PS1 disc image (.iso, .bin, or .cue) using pure-Python ISO-9660 parsing."""
    target = _resolve_disc_data_path(Path(disc_path))
    with target.open("rb") as handle:
        sector_size, data_offset, pvd = _detect_iso_geometry(handle)
        volume_id = pvd[40:72].decode("ascii", errors="ignore").strip()
        root_files = _list_root_directory(handle, pvd, sector_size, data_offset)

    serial = _extract_disc_serial(root_files, volume_id)
    upper_files = {f.upper() for f in root_files}
    has_gt2_vol = "GT2.VOL" in upper_files
    has_gt1_car = "CAR.DAT" in upper_files or "CARINF.DAT" in upper_files
    region = detect_region(serial) if serial else "Unknown"
    if region == "Unknown" and serial:
        region = detect_gt1_region(serial)
    return DiscInspection(
        path=target,
        sector_size=sector_size,
        volume_id=volume_id,
        serial=serial or "Unknown",
        region=region,
        root_files=tuple(root_files),
        has_gt2_vol=has_gt2_vol,
        has_gt1_car_dat=has_gt1_car,
        notes=_build_disc_notes(has_gt2_vol, has_gt1_car),
    )


def scaffold_profile_from_disc(
    disc_path: str | Path,
    profile_id: str,
    display_name: str,
    inherits: str = "vanilla_us",
) -> tuple[DiscInspection, SaveProfile]:
    """Create a starter mod SaveProfile pre-filled with inspected PS1 disc metadata."""
    info = inspect_ps1_disc_image(disc_path)
    region = info.region if info.region != "Unknown" else "US"
    text_enc = "shift_jis" if region == "JP" else "ascii"
    profile = SaveProfile(
        id=profile_id.strip(),
        display_name=display_name.strip(),
        region=region,
        text_encoding=text_enc,
        is_mod=True,
        inherits=inherits,
        notes=(
            f"Scaffolded from disc '{info.volume_id}' ({info.serial}, sector={info.sector_size}B). "
            "Import custom mod car/event CSV or JSON files to override inherited vanilla labels."
        ),
    )
    return info, profile


def _normalize_gt2_car_code(raw_code: str) -> str | None:
    token = raw_code.lstrip("*+ ").strip()
    if not token:
        return None
    if _HEX8_RE.fullmatch(token):
        decoded = safe_decode_car_id(int(token, 16))
        return decoded if decoded and not decoded.startswith("0x") else None
    try:
        encode_car_id(token)
        return token
    except ValueError:
        return None


def _detect_delimiter(header_line: str) -> str:
    if "\t" in header_line:
        return "\t"
    return ";" if header_line.count(";") > header_line.count(",") else ","


def _read_delimited_rows(raw_text: str, skip_triple_dash: bool = False) -> list[list[str]]:
    prefixes = ("#", "---") if skip_triple_dash else ("#",)
    lines = [ln for ln in raw_text.splitlines() if ln.strip() and not ln.strip().startswith(prefixes)]
    if not lines:
        return []
    return list(csv.reader(lines, delimiter=_detect_delimiter(lines[0])))


def _parse_json_mapping(raw_text: str, root_key: str) -> dict:
    obj = json.loads(raw_text)
    mapping = obj.get(root_key, obj) if isinstance(obj, dict) else {}
    if not isinstance(mapping, dict):
        raise ValueError(f"JSON {root_key} mapping must be an object or contain a '{root_key}' object.")
    return mapping


def _import_cars_from_pipe(profile: SaveProfile, lines: list[str]) -> ImportSummary:
    added = skipped = 0
    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        hx_idx = next((i for i, p in enumerate(parts) if _HEX8_RE.fullmatch(p)), -1)
        if hx_idx >= 0 and hx_idx + 1 < len(parts):
            code, name = _normalize_gt2_car_code(parts[hx_idx]), parts[hx_idx + 1]
        elif len(parts) >= 2:
            code, name = _normalize_gt2_car_code(parts[0]), parts[1]
        else:
            code, name = None, ""
        if code and name and name.lower() not in ("delete", "none"):
            profile.cars[code] = {"name": name}
            added += 1
        else:
            skipped += 1
    return ImportSummary(cars_added=added, skipped_invalid=skipped)


def _find_header_col(header_low: list[str], aliases: tuple[str, ...]) -> int:
    return next((i for i, h in enumerate(header_low) if h in aliases), -1)


def _resolve_car_columns(first_row: list[str]) -> tuple[int, int, bool]:
    header_low = [c.strip().lower() for c in first_row]
    code_col = _find_header_col(header_low, ("code", "car_id", "carid", "id", "hash"))
    name_col = _find_header_col(header_low, ("name", "car_name", "model", "title", "us"))
    if code_col >= 0 and name_col >= 0:
        return code_col, name_col, True
    return 0, 1, False


def _import_cars_from_rows(profile: SaveProfile, rows: list[list[str]]) -> ImportSummary:
    if not rows:
        return ImportSummary()
    code_col, name_col, has_header = _resolve_car_columns(rows[0])
    data_rows = rows[1:] if has_header else rows
    added = skipped = 0
    for row in data_rows:
        if max(code_col, name_col) >= len(row):
            skipped += 1
            continue
        code = _normalize_gt2_car_code(row[code_col])
        name = row[name_col].strip()
        if code and name and name.lower() not in ("delete", "none"):
            profile.cars[code] = {"name": name}
            added += 1
        else:
            skipped += 1
    return ImportSummary(cars_added=added, skipped_invalid=skipped)


def _store_event_entry(profile: SaveProfile, raw_idx: str, name: str, cat: str) -> bool:
    try:
        idx = int(raw_idx.strip())
    except ValueError:
        return False
    clean_name = name.strip()
    if not (0 <= idx < 248) or not clean_name:
        return False
    entry = {"name": clean_name}
    if cat.strip():
        entry["category"] = cat.strip()
    profile.events[str(idx)] = entry
    return True


def import_cars_into_profile(profile: SaveProfile, source_path: str | Path) -> ImportSummary:
    """Import GT2 car code->name mappings from JSON, CSV/TSV, or pipe-delimited text."""
    path = Path(source_path)
    raw_text = path.read_text(encoding="utf-8-sig")

    if path.suffix.lower() == ".json":
        added = skipped = 0
        for raw_key, val in _parse_json_mapping(raw_text, "cars").items():
            code = _normalize_gt2_car_code(str(raw_key))
            name = str(val.get("name", "") if isinstance(val, dict) else val).strip()
            if code and name:
                profile.cars[code] = {"name": name}
                added += 1
            else:
                skipped += 1
        return ImportSummary(cars_added=added, skipped_invalid=skipped)

    lines = [ln for ln in raw_text.splitlines() if ln.strip() and not ln.strip().startswith(("#", "---"))]
    if not lines:
        return ImportSummary()
    if "|" in lines[0]:
        return _import_cars_from_pipe(profile, lines)
    return _import_cars_from_rows(profile, _read_delimited_rows(raw_text, skip_triple_dash=True))


def _import_events_from_json(profile: SaveProfile, raw_text: str) -> ImportSummary:
    added = skipped = 0
    for raw_key, val in _parse_json_mapping(raw_text, "events").items():
        name = str(val.get("name", "") if isinstance(val, dict) else val)
        cat = str(val.get("category", "")) if isinstance(val, dict) else ""
        if _store_event_entry(profile, str(raw_key), name, cat):
            added += 1
        else:
            skipped += 1
    return ImportSummary(events_added=added, skipped_invalid=skipped)


def _resolve_event_columns(first_row: list[str]) -> tuple[int, int, int, bool]:
    header_low = [c.strip().lower() for c in first_row]
    idx_col = _find_header_col(header_low, ("index", "event_id", "id", "idx"))
    name_col = _find_header_col(header_low, ("name", "event_name", "event", "title"))
    cat_col = _find_header_col(header_low, ("category", "series", "group"))
    if idx_col >= 0 and name_col >= 0:
        return idx_col, name_col, cat_col, True
    return 0, 1, (2 if len(first_row) >= 3 else -1), False


def _import_events_from_rows(profile: SaveProfile, rows: list[list[str]]) -> ImportSummary:
    if not rows:
        return ImportSummary()
    idx_col, name_col, cat_col, has_header = _resolve_event_columns(rows[0])
    data_rows = rows[1:] if has_header else rows
    added = skipped = 0
    for row in data_rows:
        if max(idx_col, name_col) >= len(row):
            skipped += 1
            continue
        cat = row[cat_col] if (0 <= cat_col < len(row)) else ""
        if _store_event_entry(profile, row[idx_col], row[name_col], cat):
            added += 1
        else:
            skipped += 1
    return ImportSummary(events_added=added, skipped_invalid=skipped)


def import_events_into_profile(profile: SaveProfile, source_path: str | Path) -> ImportSummary:
    """Import GT2 event index->name/category mappings (0..247) from JSON or CSV/TSV."""
    path = Path(source_path)
    raw_text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        return _import_events_from_json(profile, raw_text)
    return _import_events_from_rows(profile, _read_delimited_rows(raw_text))


def save_user_profile(profile: SaveProfile, output_dir: Path) -> Path:
    """Persist a custom/extracted profile as `<profile.id>.json` inside `output_dir`."""
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", profile.id.strip()).strip("_") or "custom_profile"
    return save_profile_to_file(profile, output_dir / f"{safe_name}.json")
