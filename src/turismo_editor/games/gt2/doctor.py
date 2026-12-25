"""GT2 Save Doctor: health checks, Garage Bug risk detection, and safe auto-fixes."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from turismo_editor.games.base import DetectedSave
from turismo_editor.games.gt2.models import MAX_GARAGE_CARS, SaveData


class Severity(str, Enum):
    OK = "ok"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class HealthIssue:
    """One diagnostic finding returned by Save Doctor."""

    code: str
    severity: Severity
    title: str
    detail: str
    fixable: bool = False


def _check_checksum_and_dir(detected: DetectedSave | None) -> list[HealthIssue]:
    if detected is None:
        return []
    issues: list[HealthIssue] = []
    if detected.checksum_valid is False:
        issues.append(
            HealthIssue(
                code="CRC32_MISMATCH",
                severity=Severity.ERROR,
                title="CRC-32 Checksum Mismatch",
                detail=(
                    f"Stored 0x{(detected.stored_crc32 or 0):08X}, "
                    f"expected 0x{(detected.computed_crc32 or 0):08X}. "
                    "GT2 will reject this save until recalculated."
                ),
                fixable=True,
            )
        )
    else:
        issues.append(
            HealthIssue(
                code="CRC32_OK",
                severity=Severity.OK,
                title="CRC-32 Valid",
                detail=f"Checksum 0x{(detected.stored_crc32 or 0):08X} matches payload.",
            )
        )

    if not detected.entry.dir_xor_valid:
        issues.append(
            HealthIssue(
                code="MC_XOR_INVALID",
                severity=Severity.ERROR,
                title="PS1 Directory Frame XOR Invalid",
                detail="One or more Block 0 FAT frames have invalid XOR checksums.",
            )
        )
    return issues


def _check_current_car_index(save: SaveData) -> list[HealthIssue]:
    # GT2 legitimately stores current_car == -1 even when cars exist.
    if not save.cars and save.current_car != -1:
        return [
            HealthIssue(
                code="CURRENT_CAR_INVALID",
                severity=Severity.WARNING,
                title=f"Invalid Current Car Index ({save.current_car})",
                detail="Garage is empty, so Current Car should be -1.",
                fixable=True,
            )
        ]
    if save.cars and not (-1 <= save.current_car < len(save.cars)):
        return [
            HealthIssue(
                code="CURRENT_CAR_INVALID",
                severity=Severity.WARNING,
                title=f"Current Car Index Out of Range ({save.current_car})",
                detail=f"Valid range for current garage is -1 (none) or 0..{len(save.cars) - 1}.",
                fixable=True,
            )
        ]
    return []


def _check_garage_integrity(save: SaveData) -> list[HealthIssue]:
    issues: list[HealthIssue] = []
    if save._raw_car_count_original > MAX_GARAGE_CARS:
        issues.append(
            HealthIssue(
                code="CAR_COUNT_OVERFLOW",
                severity=Severity.ERROR,
                title=f"CarCount Overflow ({save._raw_car_count_original})",
                detail=f"GT2 supports at most {MAX_GARAGE_CARS} cars; clamped to {len(save.cars)}.",
                fixable=True,
            )
        )
    issues.extend(_check_current_car_index(save))

    corrupt_slots = [
        idx
        for idx, car in enumerate(save.cars)
        if not car.car_id or car.car_id.startswith("0x") or car.body_id.startswith("0x")
    ]
    if corrupt_slots:
        slots_str = ", ".join(f"#{i:02d}" for i in corrupt_slots[:12])
        issues.append(
            HealthIssue(
                code="CORRUPT_CAR_SLOT",
                severity=Severity.ERROR,
                title=f"Suspicious / Ghost Car Slot(s): {len(corrupt_slots)}",
                detail=(
                    f"Slots {slots_str} have empty or non-standard Car/Body IDs "
                    "(common symptom of the v1.0/v1.1 Garage Bug or bad hybrid edits)."
                ),
            )
        )
    else:
        issues.append(
            HealthIssue(
                code="GARAGE_IDS_OK",
                severity=Severity.OK,
                title="Garage Car IDs Healthy",
                detail=f"All {len(save.cars)} garage car IDs decoded cleanly.",
            )
        )
    return issues


def _check_machine_tests(save: SaveData, detected: DetectedSave | None) -> list[HealthIssue]:
    issues: list[HealthIssue] = []
    mt_entries = (
        ("400m", save.machine_test_400m),
        ("1000m", save.machine_test_1000m),
        ("Max Speed", save.machine_test_max_speed),
    )
    mt_corrupt = [f"{label} (0x{lst.record_count:08X})" for label, lst in mt_entries if lst.record_count > 100]
    if mt_corrupt:
        issues.append(
            HealthIssue(
                code="MACHINE_TEST_COUNT_CORRUPT",
                severity=Severity.WARNING,
                title="Abnormal Machine Test Record Count",
                detail=(
                    f"Unexpected large record count in {', '.join(mt_corrupt)}. "
                    "Some authentic GT2 saves contain leftover PS1 RAM bytes here; "
                    "Turismo Editor preserves them untouched unless you reset them manually."
                ),
            )
        )

    mt_risk = [label for label, lst in mt_entries if 8 <= lst.record_count <= 100]
    if mt_risk:
        is_non_us = detected is not None and detected.region in ("EU", "JP")
        issues.append(
            HealthIssue(
                code="MACHINE_TEST_BUG_RISK",
                severity=Severity.INFO if is_non_us else Severity.WARNING,
                title=(
                    "Machine Test Full (Info — Non-US Save)"
                    if is_non_us
                    else "Machine Test Full (v1.0/v1.1 Garage Bug Risk)"
                ),
                detail=(
                    f"Leaderboards at 8+ entries ({', '.join(mt_risk)}). "
                    + (
                        "EU/PAL and JP discs are unaffected by the US v1.0/v1.1 Garage Bug, "
                        "so resetting is optional."
                        if is_non_us
                        else "On NTSC-U v1.0/v1.1 discs, saving right after heavy Test Course "
                        "sessions can wipe your garage. Auto-Fix can safely reset record counts to 0."
                    )
                ),
                fixable=not is_non_us,
            )
        )
    return issues


def _check_region_notes(detected: DetectedSave | None) -> list[HealthIssue]:
    if detected is not None and detected.region == "US":
        return [
            HealthIssue(
                code="US_COMPLETION_INFO",
                severity=Severity.INFO,
                title="NTSC-U Version Note",
                detail=(
                    "US v1.0 saves cap visual completion at 98.20% because a few events were "
                    "bugged on that disc. Loading the same save on v1.2 (Greatest Hits) allows 100%."
                ),
            )
        ]
    return []


def diagnose_gt2_save(save: SaveData, detected: DetectedSave | None = None) -> list[HealthIssue]:
    """Run all integrity and GT2-specific safety diagnostics on a save."""
    return (
        _check_checksum_and_dir(detected)
        + _check_garage_integrity(save)
        + _check_machine_tests(save, detected)
        + _check_region_notes(detected)
    )


def auto_fix_gt2_save(save: SaveData) -> list[str]:
    """Apply safe, non-destructive repairs and return human-readable actions taken."""
    actions: list[str] = []

    if save._raw_car_count_original > MAX_GARAGE_CARS:
        save._raw_car_count_original = len(save.cars)
        actions.append(f"Clamped CarCount to {len(save.cars)}.")

    if not save.cars and save.current_car != -1:
        save.current_car = -1
        actions.append("Reset Current Car Index to -1 (empty garage).")
    elif save.cars and not (-1 <= save.current_car < len(save.cars)):
        save.current_car = 0
        actions.append("Reset Current Car Index to 0.")

    for label, lst in (
        ("400m", save.machine_test_400m),
        ("1000m", save.machine_test_1000m),
        ("Max Speed", save.machine_test_max_speed),
    ):
        if 8 <= lst.record_count <= 100:
            lst.record_count = 0
            actions.append(f"Reset Machine Test ({label}) record count to 0 (prevents v1.0 bug).")

    return actions
