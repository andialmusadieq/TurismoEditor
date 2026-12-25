"""Human-readable diff between two GT2 SaveData states."""

from __future__ import annotations

from turismo_editor.games.gt2.models import EVENT_COUNT, GarageCar, SaveData
from turismo_editor.games.gt2.profiles import SaveProfile

_CAREER_STAT_FIELDS: tuple[tuple[str, str], ...] = (
    ("day", "Day"),
    ("total_races", "Total Races"),
    ("total_wins", "Total Wins"),
    ("sum_best_rankings", "Sum Best Rankings"),
    ("sum_rankings", "Sum Actual Rankings"),
    ("total_winnings", "Total Winnings"),
)

_GLOBAL_SETTING_FIELDS: tuple[str, ...] = (
    "replay_info",
    "camera_position",
    "chase_view",
    "course_map",
    "view_angle",
    "music_volume",
    "sfx_volume",
)


def _diff_career(before: SaveData, after: SaveData) -> list[str]:
    changes: list[str] = []
    if before.language != after.language:
        changes.append(f"Language: {int(before.language)} -> {int(after.language)}")
    if before.player_name != after.player_name:
        changes.append(f"Player Name: {before.player_name!r} -> {after.player_name!r}")
    if before.money != after.money:
        changes.append(f"Credits: {before.money:,} -> {after.money:,}")
    if before.current_car != after.current_car:
        changes.append(f"Current Car Index: {before.current_car} -> {after.current_car}")
    if before.ending_movie_unlocked != after.ending_movie_unlocked:
        changes.append(
            f"Ending Movie: {before.ending_movie_unlocked} -> {after.ending_movie_unlocked}"
        )
    for attr, label in _CAREER_STAT_FIELDS:
        old_v, new_v = getattr(before.stats, attr), getattr(after.stats, attr)
        if old_v != new_v:
            changes.append(f"{label}: {old_v:,} -> {new_v:,}")
    return changes


def _diff_object_attrs(label: str, before_obj: object, after_obj: object, attrs: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for attr in attrs:
        old_v, new_v = getattr(before_obj, attr), getattr(after_obj, attr)
        if old_v != new_v:
            out.append(f"{label}.{attr}: {old_v} -> {new_v}")
    return out


def _diff_settings(before: SaveData, after: SaveData) -> list[str]:
    changes: list[str] = []
    changes.extend(_diff_object_attrs("Arcade Settings", before.arcade_settings, after.arcade_settings, ("damage_enabled", "laps")))
    changes.extend(
        _diff_object_attrs(
            "2P Settings",
            before.two_player_settings,
            after.two_player_settings,
            ("tire_damage", "damage_enabled", "laps", "handicap", "boost"),
        )
    )
    changes.extend(_diff_object_attrs("Global Settings", before.global_settings, after.global_settings, _GLOBAL_SETTING_FIELDS))
    return changes


def _cap_list(items: list[str], limit: int, overflow_label: str) -> list[str]:
    if len(items) <= limit:
        return items
    return items[:limit] + [f"... and {len(items) - limit} more {overflow_label}"]


def _diff_licenses(before: SaveData, after: SaveData) -> list[str]:
    changes: list[str] = []
    for lic_name in ("B", "A", "IC", "IB", "IA", "S"):
        b_tests = before.licenses.get(lic_name, [])
        a_tests = after.licenses.get(lic_name, [])
        for i in range(min(len(b_tests), len(a_tests))):
            old_v, new_v = int(b_tests[i].best_result), int(a_tests[i].best_result)
            if old_v != new_v:
                changes.append(f"License {lic_name}-{i + 1}: {old_v} -> {new_v}")
    return _cap_list(changes, 12, "license changes")


def _diff_events_and_arcade(before: SaveData, after: SaveData, profile: SaveProfile | None) -> list[str]:
    ev_changes: list[str] = []
    for i in range(EVENT_COUNT):
        old_v = before.event_results[i] if i < len(before.event_results) else 0
        new_v = after.event_results[i] if i < len(after.event_results) else 0
        if old_v != new_v:
            label = profile.get_event_label(i) if profile else f"Event #{i:03d}"
            ev_changes.append(f"{label}: {old_v} -> {new_v}")

    arc_changes: list[str] = []
    for i in range(min(len(before.arcade_results), len(after.arcade_results))):
        if before.arcade_results[i] != after.arcade_results[i]:
            tname = profile.get_arcade_track_name(i) if profile else f"Track #{i:02d}"
            arc_changes.append(f"Arcade {tname}: {before.arcade_results[i]} -> {after.arcade_results[i]}")

    return _cap_list(ev_changes, 12, "event changes") + _cap_list(arc_changes, 8, "arcade track changes")


def _describe_car_diff(idx: int, before_car: GarageCar, after_car: GarageCar) -> str:
    if before_car.car_id != after_car.car_id:
        return f"Garage #{idx:02d} Car ID: {before_car.car_id} -> {after_car.car_id}"
    if before_car.displayed_power != after_car.displayed_power:
        return f"Garage #{idx:02d} ({after_car.car_id}) HP: {before_car.displayed_power} -> {after_car.displayed_power}"
    if before_car.weight_kg != after_car.weight_kg or before_car.drivetrain_code != after_car.drivetrain_code:
        return (
            f"Garage #{idx:02d} ({after_car.car_id}): "
            f"{before_car.drivetrain_label} {before_car.weight_kg}kg -> "
            f"{after_car.drivetrain_label} {after_car.weight_kg}kg"
        )
    return f"Garage #{idx:02d} ({after_car.car_id}): modified"


def _diff_garage(before: SaveData, after: SaveData) -> list[str]:
    changes: list[str] = []
    if len(before.cars) != len(after.cars):
        changes.append(f"Garage Count: {len(before.cars)} -> {len(after.cars)}")
    car_changes: list[str] = []
    for i in range(min(len(before.cars), len(after.cars))):
        if before.cars[i].to_bytes() != after.cars[i].to_bytes():
            car_changes.append(_describe_car_diff(i, before.cars[i], after.cars[i]))
    return changes + _cap_list(car_changes, 10, "garage car changes")


def _diff_machine_tests(before: SaveData, after: SaveData) -> list[str]:
    changes: list[str] = []
    for attr, label in (
        ("machine_test_400m", "400m"),
        ("machine_test_1000m", "1000m"),
        ("machine_test_max_speed", "Max Speed"),
    ):
        old_v = getattr(before, attr).record_count
        new_v = getattr(after, attr).record_count
        if old_v != new_v:
            changes.append(f"Machine Test ({label}) record count: {old_v} -> {new_v}")
    return changes


def diff_save_data(
    before: SaveData, after: SaveData, profile: SaveProfile | None = None
) -> list[str]:
    """Return a concise list of human-readable changes between `before` and `after`."""
    return (
        _diff_career(before, after)
        + _diff_settings(before, after)
        + _diff_licenses(before, after)
        + _diff_events_and_arcade(before, after, profile)
        + _diff_garage(before, after)
        + _diff_machine_tests(before, after)
    )
