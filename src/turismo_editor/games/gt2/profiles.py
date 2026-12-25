"""Serial registry, region detection, and JSON profile loading for GT2 versions and mods."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import sys

from turismo_editor.containers.ps1_card import atomic_write_bytes

SERIAL_TO_REGION: dict[str, str] = {
    # North America (NTSC-U)
    "SCUS-94455": "US",
    "SCUS-94488": "US",
    "SCUS-94588": "US",
    # Europe / Australia (PAL)
    "SCES-02380": "EU",
    "SCES-12380": "EU",
    # Japan & Asia (NTSC-J)
    "SCPS-10116": "JP",
    "SCPS-10117": "JP",
    "SCPS-45457": "JP",
    "SCPS-45458": "JP",
    "SCPS-91326": "JP",
    "SCPS-91327": "JP",
    "SCAJ-01001": "JP",
    "SCAJ-01002": "JP",
}

REGION_DEFAULT_PROFILE: dict[str, str] = {
    "US": "vanilla_us",
    "EU": "vanilla_eu",
    "JP": "vanilla_jp",
}

def _default_profiles_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "turismo_editor" / "data" / "profiles" / "gt2"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent.parent / "data" / "profiles" / "gt2"


PROFILES_DIR = _default_profiles_dir()


def get_user_profiles_dir(game: str = "gt2") -> Path:
    """Return the writable per-user (or portable) directory for extracted/custom profiles."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / "portable.flag").exists():
            return exe_dir / "data" / "profiles" / game
    elif (Path.cwd() / "portable.flag").exists():
        return Path.cwd() / "data" / "profiles" / game
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "TurismoEditor" / "profiles" / game
    return Path.home() / ".config" / "turismo_editor" / "profiles" / game


@dataclass
class SaveProfile:
    """Version/region/mod metadata and optional human-readable lookup tables."""

    id: str
    display_name: str
    region: str
    text_encoding: str = "ascii"
    is_mod: bool = False
    inherits: str = ""
    notes: str = ""
    arcade_tracks: list[str] = field(default_factory=list)
    license_labels: dict[str, list[str]] = field(default_factory=dict)
    cars: dict[str, dict[str, str]] = field(default_factory=dict)
    events: dict[str, dict[str, str]] = field(default_factory=dict)
    car_part_masks: dict[str, list[str]] = field(default_factory=dict)

    def get_allowed_parts(self, car_code: str) -> set[str] | None:
        """Return verified compatible part flags for a car code, or None if unavailable."""
        mask = self.car_part_masks.get(car_code)
        if mask is None:
            return None
        return set(mask)

    def get_car_display_name(self, car_code: str) -> str:
        """Return 'Name (code)' if mapped in this profile, otherwise the raw code."""
        if not car_code:
            return "(Empty)"
        entry = self.cars.get(car_code)
        if entry and entry.get("name"):
            return f"{entry['name']} [{car_code}]"
        return car_code

    def get_event_label(self, index: int) -> str:
        """Return mapped event label if available, otherwise 'Event #NNN'."""
        entry = self.events.get(str(index))
        if entry and entry.get("name"):
            cat = entry.get("category")
            return f"{cat} - {entry['name']}" if cat else entry["name"]
        return f"Event #{index:03d}"

    def get_arcade_track_name(self, index: int) -> str:
        if 0 <= index < len(self.arcade_tracks):
            return self.arcade_tracks[index]
        return f"Track #{index:02d}"

    def get_license_test_label(self, license_name: str, test_index: int) -> str:
        labels = self.license_labels.get(license_name, [])
        if 0 <= test_index < len(labels):
            return labels[test_index]
        return f"{license_name}-{test_index + 1}"


def detect_region(serial: str) -> str:
    """Map a PS1 product serial code to 'US', 'EU', 'JP', or 'Unknown'."""
    return SERIAL_TO_REGION.get(serial.strip().upper(), "Unknown")


def is_gt2_serial(serial: str) -> bool:
    """Return True if the serial matches a known Gran Turismo 2 disc release."""
    return serial.strip().upper() in SERIAL_TO_REGION


def load_profile_from_file(path: Path) -> SaveProfile:
    """Load a single JSON profile definition from disk."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return SaveProfile(
        id=raw["id"],
        display_name=raw["display_name"],
        region=raw.get("region", "Unknown"),
        text_encoding=raw.get("text_encoding", "ascii"),
        is_mod=bool(raw.get("is_mod", False)),
        inherits=str(raw.get("inherits", "")),
        notes=raw.get("notes", ""),
        arcade_tracks=list(raw.get("arcade_tracks", [])),
        license_labels={k: list(v) for k, v in raw.get("license_labels", {}).items()},
        cars=dict(raw.get("cars", {})),
        events=dict(raw.get("events", {})),
        car_part_masks={k: list(v) for k, v in raw.get("car_part_masks", {}).items()},
    )


def save_profile_to_file(profile: SaveProfile, path: Path) -> Path:
    """Write a SaveProfile as formatted UTF-8 JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "id": profile.id,
        "display_name": profile.display_name,
        "region": profile.region,
        "text_encoding": profile.text_encoding,
        "is_mod": profile.is_mod,
        "inherits": profile.inherits,
        "notes": profile.notes,
        "arcade_tracks": profile.arcade_tracks,
        "license_labels": profile.license_labels,
        "cars": {k: profile.cars[k] for k in sorted(profile.cars)},
        "events": {k: profile.events[k] for k in sorted(profile.events, key=lambda x: int(x) if x.isdigit() else 9999)},
        "car_part_masks": {k: sorted(v) for k, v in sorted(profile.car_part_masks.items())},
    }
    atomic_write_bytes(
        path,
        (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        create_backup=False,
    )
    return path


def _merge_parent_profile(prof: SaveProfile, parent: SaveProfile) -> None:
    """Merge inherited mappings from `parent` without overriding child entries."""
    merged_cars = dict(parent.cars)
    merged_cars.update(prof.cars)
    prof.cars = merged_cars
    merged_events = dict(parent.events)
    merged_events.update(prof.events)
    prof.events = merged_events
    merged_masks = {k: list(v) for k, v in parent.car_part_masks.items()}
    merged_masks.update(prof.car_part_masks)
    prof.car_part_masks = merged_masks
    if not prof.arcade_tracks:
        prof.arcade_tracks = list(parent.arcade_tracks)
    if not prof.license_labels:
        prof.license_labels = {k: list(v) for k, v in parent.license_labels.items()}


def _resolve_profile_inheritance(profiles: dict[str, SaveProfile]) -> None:
    """Fill missing cars/events/tracks from parent profiles referenced by `inherits`."""
    resolved: set[str] = set()

    def resolve_one(pid: str, stack: set[str]) -> None:
        if pid in resolved or pid in stack:
            return
        prof = profiles.get(pid)
        if prof is None:
            return
        parent_id = prof.inherits
        if parent_id and parent_id in profiles:
            resolve_one(parent_id, stack | {pid})
            _merge_parent_profile(prof, profiles[parent_id])
        resolved.add(pid)

    for pid in list(profiles):
        resolve_one(pid, set())


def load_all_profiles(
    directory: Path | None = None,
    include_user_dir: bool = True,
) -> dict[str, SaveProfile]:
    """Load bundled (and optionally per-user) GT2 JSON profiles and resolve inheritance."""
    dirs: list[Path] = [directory or PROFILES_DIR]
    if directory is None and include_user_dir:
        user_dir = get_user_profiles_dir("gt2")
        if user_dir.is_dir():
            dirs.append(user_dir)

    profiles: dict[str, SaveProfile] = {}
    for target in dirs:
        if not target.is_dir():
            continue
        for json_path in sorted(target.glob("*.json")):
            profile = load_profile_from_file(json_path)
            profiles[profile.id] = profile
    _resolve_profile_inheritance(profiles)
    return profiles


def pick_default_profile(serial: str, profiles: dict[str, SaveProfile]) -> SaveProfile | None:
    """Choose the best default profile for a detected PS1 serial."""
    region = detect_region(serial)
    default_id = REGION_DEFAULT_PROFILE.get(region)
    if default_id and default_id in profiles:
        return profiles[default_id]
    if "vanilla_us" in profiles:
        return profiles["vanilla_us"]
    return next(iter(profiles.values()), None)
