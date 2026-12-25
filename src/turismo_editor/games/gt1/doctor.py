"""GT1 Save Doctor: EDC-32 integrity, garage bounds, credit cap, and safe auto-fixes."""

from __future__ import annotations

from turismo_editor.games.base import DetectedSave
from turismo_editor.games.gt1.models import (
    GT1_MAX_CREDITS,
    GT1_MAX_GARAGE_CARS,
    GT1SaveData,
)
from turismo_editor.games.gt2.doctor import HealthIssue, Severity


def _check_gt1_checksum(detected: DetectedSave | None) -> list[HealthIssue]:
    if detected is None:
        return []
    issues: list[HealthIssue] = []
    if detected.checksum_valid is False:
        issues.append(
            HealthIssue(
                code="EDC32_MISMATCH",
                severity=Severity.ERROR,
                title="EDC-32 Checksum Mismatch",
                detail=(
                    f"Stored 0x{(detected.stored_crc32 or 0):08X}, "
                    f"expected 0x{(detected.computed_crc32 or 0):08X}. "
                    "Gran Turismo 1 will reject this save until recalculated."
                ),
                fixable=True,
            )
        )
    else:
        issues.append(
            HealthIssue(
                code="EDC32_OK",
                severity=Severity.OK,
                title="EDC-32 Checksum Valid",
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


def _check_gt1_garage(save: GT1SaveData) -> list[HealthIssue]:
    issues: list[HealthIssue] = []
    if save._raw_car_count_original < 0 or save._raw_car_count_original > GT1_MAX_GARAGE_CARS:
        issues.append(
            HealthIssue(
                code="CAR_COUNT_INVALID",
                severity=Severity.ERROR,
                title=f"Garage Car Count Out of Bounds ({save._raw_car_count_original})",
                detail=f"GT1 supports 0..{GT1_MAX_GARAGE_CARS} cars; clamped to {len(save.cars)}.",
                fixable=True,
            )
        )
    if not save.cars and save.current_car != -1:
        issues.append(
            HealthIssue(
                code="CURRENT_CAR_INVALID",
                severity=Severity.WARNING,
                title=f"Invalid Current Car Index ({save.current_car})",
                detail="Garage is empty, so Current Car should be -1.",
                fixable=True,
            )
        )
    elif save.cars and not (-1 <= save.current_car < len(save.cars)):
        issues.append(
            HealthIssue(
                code="CURRENT_CAR_INVALID",
                severity=Severity.WARNING,
                title=f"Current Car Index Out of Range ({save.current_car})",
                detail=f"Valid range is -1 (none) or 0..{len(save.cars) - 1}.",
                fixable=True,
            )
        )
    return issues


def _check_gt1_credits(save: GT1SaveData, detected: DetectedSave | None) -> list[HealthIssue]:
    issues: list[HealthIssue] = []
    if save.credits < 0 or save.credits > GT1_MAX_CREDITS:
        issues.append(
            HealthIssue(
                code="CREDITS_OUT_OF_RANGE",
                severity=Severity.WARNING,
                title=f"Credits Outside Retail Cap ({save.credits:,})",
                detail=f"GT1 clamps stored credits to 0..{GT1_MAX_CREDITS:,}.",
                fixable=True,
            )
        )
    else:
        issues.append(
            HealthIssue(
                code="CREDITS_OK",
                severity=Severity.OK,
                title="Credits Within Bounds",
                detail=f"Stored value {save.credits:,} is within retail limits.",
            )
        )
    if detected is not None and detected.region == "JP":
        issues.append(
            HealthIssue(
                code="JP_YEN_SCALE_INFO",
                severity=Severity.INFO,
                title="NTSC-J Yen Scale Note",
                detail=(
                    f"GT1 stores credits in hundreds of Yen; stored {save.credits:,} displays "
                    f"as ¥{save.credits * 100:,} in the Japanese release."
                ),
            )
        )
    return issues


def diagnose_gt1_save(save: GT1SaveData, detected: DetectedSave | None = None) -> list[HealthIssue]:
    """Run integrity and sanity diagnostics on a Gran Turismo 1 save."""
    return (
        _check_gt1_checksum(detected)
        + _check_gt1_garage(save)
        + _check_gt1_credits(save, detected)
    )


def auto_fix_gt1_save(save: GT1SaveData) -> list[str]:
    """Apply safe, non-destructive repairs to a GT1 save."""
    actions: list[str] = []

    if save._raw_car_count_original < 0 or save._raw_car_count_original > GT1_MAX_GARAGE_CARS:
        save._raw_car_count_original = len(save.cars)
        actions.append(f"Clamped car count to {len(save.cars)}.")

    if not save.cars and save.current_car != -1:
        save.current_car = -1
        actions.append("Reset Current Car Index to -1 (empty garage).")
    elif save.cars and not (-1 <= save.current_car < len(save.cars)):
        save.current_car = 0
        actions.append("Reset Current Car Index to 0.")

    if save.credits < 0:
        save.credits = 0
        actions.append("Clamped negative credits to 0.")
    elif save.credits > GT1_MAX_CREDITS:
        save.credits = GT1_MAX_CREDITS
        actions.append(f"Clamped credits to {GT1_MAX_CREDITS:,}.")

    return actions
