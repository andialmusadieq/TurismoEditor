"""Guided Hybrid Studio core logic for Gran Turismo 2 (safe swaps + sanity checks)."""

from __future__ import annotations

import copy
from dataclasses import dataclass

from turismo_editor.games.gt2.encoding import encode_car_id, encode_wheel_hash
from turismo_editor.games.gt2.models import GarageCar
from turismo_editor.games.gt2.profiles import SaveProfile


@dataclass(frozen=True)
class HybridSwapOptions:
    """Select which subsystems to transplant from a donor car into the target car."""

    body_and_rm: bool = False
    engine: bool = False
    drivetrain_and_gears: bool = False
    chassis_and_suspension: bool = False
    brakes_and_aero: bool = False
    turbo_boost: bool = False
    power_multiplier: bool = False
    wheels: bool = False
    displayed_stats: bool = False
    purchased_parts: bool = False


@dataclass(frozen=True)
class HybridDiagnostic:
    """Safety validation note for a GT2 hybrid car configuration."""

    severity: str  # "ok" | "warning" | "error"
    message: str


HYBRID_PRESETS: dict[str, HybridSwapOptions] = {
    "engine_swap": HybridSwapOptions(engine=True, turbo_boost=True, power_multiplier=True, displayed_stats=True),
    "drivetrain_swap": HybridSwapOptions(drivetrain_and_gears=True),
    "body_swap": HybridSwapOptions(body_and_rm=True),
    "handling_pack": HybridSwapOptions(chassis_and_suspension=True, brakes_and_aero=True),
    "wheel_swap": HybridSwapOptions(wheels=True),
    "full_parts": HybridSwapOptions(purchased_parts=True),
}


_ENGINE_PARTS: tuple[str, ...] = (
    "engine", "port_polish", "engine_balancing", "displacement", "computer",
    "na_tune", "turbine_kit", "muffler", "intercooler",
)
_DRIVETRAIN_PARTS: tuple[str, ...] = ("drivetrain", "gear", "lsd", "flywheel", "clutch", "propshaft")
_DRIVETRAIN_ATTRS: tuple[str, ...] = (
    "gear_reverse", "gear_1", "gear_2", "gear_3", "gear_4", "gear_5", "gear_6", "gear_7",
    "final_drive_ratio", "gear_auto_setting", "torque_split",
    "lsd_initial_front", "lsd_initial_rear", "lsd_accel_front", "lsd_accel_rear",
    "lsd_decel_front", "lsd_decel_rear", "has_cvt_behaviour",
)
_CHASSIS_PARTS: tuple[str, ...] = ("chassis", "suspension", "steer", "lightweight")
_CHASSIS_ATTRS: tuple[str, ...] = (
    "camber_front", "camber_rear", "ride_height_front", "ride_height_rear",
    "toe_front", "toe_rear", "spring_rate_front", "spring_rate_rear",
    "spring_frequency_front", "spring_frequency_rear",
    "damper_bound_front_1", "damper_bound_front_2", "damper_rebound_front_1", "damper_rebound_front_2",
    "damper_bound_rear_1", "damper_bound_rear_2", "damper_rebound_rear_1", "damper_rebound_rear_2",
    "stabilizer_front", "stabilizer_rear",
)
_BRAKE_PARTS: tuple[str, ...] = ("brakes", "brake_controller")
_BRAKE_ATTRS: tuple[str, ...] = ("brake_level_front", "brake_level_rear", "downforce_front", "downforce_rear")
_MAX_DISPLAYED_HP = 0x3FFF
_EXTREME_POWER_MULT = 15000


def _copy_equipped_and_attrs(
    dst: GarageCar,
    src: GarageCar,
    part_keys: tuple[str, ...],
    attrs: tuple[str, ...] = (),
) -> None:
    for key in part_keys:
        dst.equipped_parts[key] = src.equipped_parts.get(key, 0)
    for attr in attrs:
        setattr(dst, attr, getattr(src, attr))


def _swap_body(out: GarageCar, donor: GarageCar) -> str:
    out.body_id = donor.body_id
    out.racing_modified = donor.racing_modified
    _copy_equipped_and_attrs(out, donor, ("racing_modify",))
    return f"Body/RM -> {donor.body_id} (RM={donor.racing_modified})"


def _swap_engine(out: GarageCar, donor: GarageCar) -> str:
    _copy_equipped_and_attrs(out, donor, _ENGINE_PARTS, ("engine_sound_id", "engine_sound_variant", "aspiration"))
    return f"Engine & Sound -> donor {donor.car_id}"


def _swap_drivetrain(out: GarageCar, donor: GarageCar) -> str:
    _copy_equipped_and_attrs(out, donor, _DRIVETRAIN_PARTS, _DRIVETRAIN_ATTRS)
    return f"Drivetrain & Gears -> donor {donor.car_id}"


def _swap_chassis(out: GarageCar, donor: GarageCar) -> str:
    _copy_equipped_and_attrs(out, donor, _CHASSIS_PARTS, _CHASSIS_ATTRS)
    return f"Chassis & Suspension -> donor {donor.car_id}"


def _swap_brakes(out: GarageCar, donor: GarageCar) -> str:
    _copy_equipped_and_attrs(out, donor, _BRAKE_PARTS, _BRAKE_ATTRS)
    return f"Brakes & Aero -> donor {donor.car_id}"


def _swap_turbo(out: GarageCar, donor: GarageCar) -> str:
    _copy_equipped_and_attrs(out, donor, (), ("turbo_boost_1", "turbo_boost_2"))
    return "Turbo Boost parameters copied"


def _swap_power_mult(out: GarageCar, donor: GarageCar) -> str:
    out.power_multiplier = donor.power_multiplier
    return f"Power Multiplier -> {donor.power_multiplier}"


def _swap_wheels(out: GarageCar, donor: GarageCar) -> str:
    _copy_equipped_and_attrs(out, donor, ("wheels",), ("wheel_code",))
    return f"Wheels -> {donor.wheel_code or '(stock)'}"


def _swap_stats(out: GarageCar, donor: GarageCar) -> str:
    out.displayed_power = min(donor.displayed_power, _MAX_DISPLAYED_HP)
    out.displayed_torque = donor.displayed_torque
    out.displayed_weight = donor.displayed_weight
    return (
        f"Displayed HP/Torque/Weight -> {out.displayed_power}/{out.displayed_torque}/"
        f"{out.drivetrain_label} {out.weight_kg} kg"
    )


def _swap_parts(out: GarageCar, donor: GarageCar) -> str:
    out.purchased_parts = copy.deepcopy(donor.purchased_parts)
    return "Purchased parts bitfield copied"


_SWAP_DISPATCH = (
    ("body_and_rm", _swap_body),
    ("engine", _swap_engine),
    ("drivetrain_and_gears", _swap_drivetrain),
    ("chassis_and_suspension", _swap_chassis),
    ("brakes_and_aero", _swap_brakes),
    ("turbo_boost", _swap_turbo),
    ("power_multiplier", _swap_power_mult),
    ("wheels", _swap_wheels),
    ("displayed_stats", _swap_stats),
    ("purchased_parts", _swap_parts),
)


def apply_hybrid_transplant(
    target: GarageCar, donor: GarageCar, opts: HybridSwapOptions
) -> tuple[GarageCar, list[str]]:
    """Create a deep-copied hybrid GT2 car by transplanting selected donor subsystems."""
    out = copy.deepcopy(target)
    applied = [fn(out, donor) for flag, fn in _SWAP_DISPATCH if getattr(opts, flag)]
    return out, applied


def _validate_id_field(label: str, code: str, profile: SaveProfile | None) -> list[HybridDiagnostic]:
    if not code or code.startswith("0x"):
        return [
            HybridDiagnostic("error", f"{label} '{code or '(empty)'}' is invalid or a ghost ID (risk of 'No Name' bug).")
        ]
    try:
        encode_car_id(code)
    except ValueError as exc:
        return [HybridDiagnostic("error", f"{label} '{code}' cannot be encoded: {exc}")]
    if profile is not None and profile.cars and code not in profile.cars:
        return [
            HybridDiagnostic("warning", f"{label} '{code}' is not in active profile '{profile.display_name}'.")
        ]
    return []


def _validate_hybrid_limits(car: GarageCar) -> list[HybridDiagnostic]:
    diags: list[HybridDiagnostic] = []
    if car.wheel_code:
        try:
            encode_wheel_hash(car.wheel_code)
        except ValueError as exc:
            diags.append(HybridDiagnostic("error", f"Wheel code '{car.wheel_code}' invalid: {exc}"))
    if car.displayed_power > _MAX_DISPLAYED_HP:
        diags.append(HybridDiagnostic("error", f"Displayed HP ({car.displayed_power}) exceeds 14-bit cap (16,383)."))
    if car.power_multiplier > _EXTREME_POWER_MULT:
        diags.append(
            HybridDiagnostic("warning", f"Power multiplier ({car.power_multiplier}) is extreme; car may become undrivable.")
        )
    if car.weight_kg == 0:
        diags.append(HybridDiagnostic("warning", "Displayed weight is 0 kg; verify donor stats or set a sensible weight."))
    return diags


def validate_hybrid_car(car: GarageCar, profile: SaveProfile | None = None) -> list[HybridDiagnostic]:
    """Validate a GT2 hybrid configuration against common crash / ghost-car pitfalls."""
    diags = _validate_id_field("Car ID", car.car_id, profile)
    diags.extend(_validate_id_field("Body ID", car.body_id, profile))
    diags.extend(_validate_hybrid_limits(car))
    return diags or [HybridDiagnostic("ok", "Configuration looks clean and safe for GT2.")]
