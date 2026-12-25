"""Human-readable diff between two Gran Turismo 1 SaveData states."""

from __future__ import annotations

from turismo_editor.games.gt1.models import (
    GT1_LICENSE_CLASSES,
    GT1_TESTS_PER_LICENSE,
    GT1SaveData,
)


def _diff_gt1_career(before: GT1SaveData, after: GT1SaveData) -> list[str]:
    changes: list[str] = []
    for attr, label in (
        ("credits", "Credits (stored)"),
        ("game_day", "Day"),
        ("elapsed_seconds", "Elapsed Seconds"),
        ("current_car", "Current Car Index"),
    ):
        old_v, new_v = getattr(before, attr), getattr(after, attr)
        if old_v != new_v:
            if attr == "current_car":
                changes.append(f"{label}: {old_v} -> {new_v}")
            else:
                changes.append(f"{label}: {old_v:,} -> {new_v:,}")
    return changes


def _diff_gt1_licenses(before: GT1SaveData, after: GT1SaveData) -> list[str]:
    changes: list[str] = []
    for cls_name in GT1_LICENSE_CLASSES:
        b_list = before.licenses.get(cls_name, [])
        a_list = after.licenses.get(cls_name, [])
        for i in range(GT1_TESTS_PER_LICENSE):
            old_v = b_list[i] if i < len(b_list) else 0
            new_v = a_list[i] if i < len(a_list) else 0
            if old_v != new_v:
                changes.append(f"License {cls_name}-{i + 1}: {old_v} -> {new_v}")
    if len(changes) <= 12:
        return changes
    return changes[:12] + [f"... and {len(changes) - 12} more license changes"]


def _diff_gt1_garage(before: GT1SaveData, after: GT1SaveData) -> list[str]:
    changes: list[str] = []
    if len(before.cars) != len(after.cars):
        changes.append(f"Garage Count: {len(before.cars)} -> {len(after.cars)}")
    car_diffs: list[str] = []
    for i in range(min(len(before.cars), len(after.cars))):
        b_car, a_car = before.cars[i], after.cars[i]
        b_price = before.car_prices[i] if i < len(before.car_prices) else 0
        a_price = after.car_prices[i] if i < len(after.car_prices) else 0
        if b_car.to_bytes() != a_car.to_bytes() or b_price != a_price:
            if b_car.car_id != a_car.car_id:
                car_diffs.append(f"Garage #{i:02d} Car ID: {b_car.car_id} -> {a_car.car_id}")
            elif b_price != a_price:
                car_diffs.append(f"Garage #{i:02d} (ID {a_car.car_id}) Price: {b_price:,} -> {a_price:,}")
            else:
                car_diffs.append(f"Garage #{i:02d} (ID {a_car.car_id}): modified")
    if len(car_diffs) > 10:
        car_diffs = car_diffs[:10] + [f"... and {len(car_diffs) - 10} more garage car changes"]
    return changes + car_diffs


def diff_gt1_save_data(before: GT1SaveData, after: GT1SaveData) -> list[str]:
    """Return a concise list of human-readable changes between `before` and `after`."""
    return (
        _diff_gt1_career(before, after)
        + _diff_gt1_licenses(before, after)
        + _diff_gt1_garage(before, after)
    )
