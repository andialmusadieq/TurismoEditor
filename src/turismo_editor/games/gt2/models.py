"""Typed data models for Gran Turismo 2 SaveData (0x7CA0 bytes)."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from enum import IntEnum

from .checksum import SAVE_CRC_RELATIVE_TO_DATA, SAVE_DATA_SIZE
from .encoding import (
    STOCK_WHEEL_HASH,
    decode_fixed_string,
    decode_wheel_hash,
    encode_car_id,
    encode_fixed_string,
    encode_wheel_hash,
    safe_decode_car_id,
)

MAX_GARAGE_CARS = 100
GARAGE_CAR_SIZE = 0xA4  # 164 bytes
EVENT_COUNT = 248
ARCADE_TRACK_COUNT = 21
ARCADE_RECORD_COUNT = 126
ARCADE_RECORD_SIZE = 36
LICENSE_NAMES = ("S", "IA", "IB", "IC", "A", "B")
TESTS_PER_LICENSE = 10
LICENSE_TEST_SIZE = 164
MACHINE_TEST_RECORD_COUNT = 8
PLAYER_NAME_SIZE = 13


class Language(IntEnum):
    JAPANESE = 0
    EN_US = 1
    EN_GB = 2
    FRENCH = 3
    GERMAN = 4
    ITALIAN = 5
    SPANISH = 6


class ArcadeCompletion(IntEnum):
    NONE = 0
    EASY = 1
    NORMAL = 2
    DIFFICULT = 4


class EventResult(IntEnum):
    NONE = 0
    FIRST = 1
    SECOND = 2
    THIRD = 3
    FOURTH = 4
    FIFTH = 5
    SIXTH = 6


class LicenseTestResult(IntEnum):
    NONE = 0
    KIDS_PRIZE = 1
    BRONZE = 2
    SILVER = 3
    GOLD = 4


# Verified from 526/526 retail GT2 garage cars: displayed_weight (+0x94..0x95) packs
# drivetrain in bits 13..15 and weight (kg) in bits 0..12.
GT2_DRIVETRAIN_LABELS: dict[int, str] = {
    0: "FR",
    1: "FF",
    2: "4WD",
    3: "MR",
    4: "RR",
}
GT2_WEIGHT_MASK = 0x1FFF
GT2_DRIVETRAIN_SHIFT = 13


class AspirationType(IntEnum):
    NON_TURBO = 0xC0
    TURBO = 0xC2


class EngineSoundVariant(IntEnum):
    NA_STOCK = 0
    NA_STAGE_1 = 1
    NA_STAGE_2 = 2
    NA_STAGE_3 = 3
    TURBO_STOCK = 4
    TURBO_STAGE_1 = 5
    TURBO_STAGE_2 = 6
    TURBO_STAGE_3 = 7


class TireUpgradeLevel(IntEnum):
    NORMAL = 0
    SPORTS = 1
    HARD = 2
    MEDIUM = 3
    SOFT = 4
    SUPER_SOFT = 5
    SIMULATION = 6
    DIRT = 7


# Ordered list of (field_name, byte_index, bit_position) matching GT2's 7-byte PurchasedParts bitfield.
PURCHASED_PART_BITS: tuple[tuple[str, int, int], ...] = (
    ("asc", 0, 0),
    ("brakes", 0, 1),
    ("brake_controller", 0, 2),
    ("clutch_single", 0, 3),
    ("clutch_twin", 0, 4),
    ("clutch_triple", 0, 5),
    ("computer", 0, 6),
    ("displacement", 0, 7),
    ("unused", 1, 0),
    ("engine_balancing", 1, 1),
    ("flywheel_sports", 1, 2),
    ("flywheel_semi_racing", 1, 3),
    ("flywheel_racing", 1, 4),
    ("gear_close", 1, 5),
    ("gear_super_close", 1, 6),
    ("gear_racing", 1, 7),
    ("intercooler_sports", 2, 0),
    ("intercooler_racing", 2, 1),
    ("lightweight_stage_1", 2, 2),
    ("lightweight_stage_2", 2, 3),
    ("lightweight_stage_3", 2, 4),
    ("lsd_1_way", 2, 5),
    ("lsd_2_way", 2, 6),
    ("lsd_1_5_way", 2, 7),
    ("lsd_racing", 3, 0),
    ("lsd_active_yaw_control", 3, 1),
    ("muffler_sports", 3, 2),
    ("muffler_semi_racing", 3, 3),
    ("muffler_racing", 3, 4),
    ("na_tune_stage_1", 3, 5),
    ("na_tune_stage_2", 3, 6),
    ("na_tune_stage_3", 3, 7),
    ("port_polish", 4, 0),
    ("propshaft", 4, 1),
    ("racing_modify", 4, 2),
    ("suspension_sports", 4, 3),
    ("suspension_semi_racing", 4, 4),
    ("suspension_racing", 4, 5),
    ("tcs", 4, 6),
    ("tires_sports", 4, 7),
    ("tires_racing_hard", 5, 0),
    ("tires_racing_medium", 5, 1),
    ("tires_racing_soft", 5, 2),
    ("tires_racing_super_soft", 5, 3),
    ("tires_simulation", 5, 4),
    ("tires_dirt", 5, 5),
    ("turbine_kit_stage_1", 5, 6),
    ("turbine_kit_stage_2", 5, 7),
    ("turbine_kit_stage_3", 6, 0),
    ("turbine_kit_stage_4", 6, 1),
)

# Equipped part uint16 fields starting at GarageCar offset 0x0C (27 fields = 54 bytes).
EQUIPPED_PART_FIELDS: tuple[str, ...] = (
    "brakes",
    "brake_controller",
    "steer",
    "chassis",
    "engine",
    "drivetrain",
    "gear",
    "suspension",
    "lsd",
    "tires_front",
    "tires_rear",
    "lightweight",
    "racing_modify",
    "port_polish",
    "engine_balancing",
    "displacement",
    "computer",
    "na_tune",
    "turbine_kit",
    "flywheel",
    "clutch",
    "propshaft",
    "muffler",
    "intercooler",
    "asc",
    "tcs",
    "wheels",
)


@dataclass
class PurchasedParts:
    """50-flag purchased parts bitfield plus preserved unused upper bits and padding byte."""

    flags: dict[str, bool] = field(
        default_factory=lambda: {name: False for name, _, _ in PURCHASED_PART_BITS}
    )
    _extra_bits_byte6: int = 0  # bits 2..7 of byte 6
    _padding: int = 0  # byte 7

    @classmethod
    def from_bytes(cls, data: bytes) -> PurchasedParts:
        if len(data) != 8:
            raise ValueError(f"PurchasedParts must be 8 bytes, got {len(data)}")
        flags = {name: bool(data[b_idx] & (1 << bit)) for name, b_idx, bit in PURCHASED_PART_BITS}
        return cls(flags=flags, _extra_bits_byte6=data[6] & 0xFC, _padding=data[7])

    def to_bytes(self) -> bytes:
        buf = bytearray(8)
        for name, b_idx, bit in PURCHASED_PART_BITS:
            if self.flags.get(name, False):
                buf[b_idx] |= 1 << bit
        buf[6] |= self._extra_bits_byte6 & 0xFC
        buf[7] = self._padding & 0xFF
        return bytes(buf)


@dataclass
class GarageCar:
    """Single GT2 garage car entry (0xA4 / 164 bytes)."""

    car_id: str = ""
    colour: int = 0
    wheel_code: str = ""
    equipped_parts: dict[str, int] = field(
        default_factory=lambda: {name: 0 for name in EQUIPPED_PART_FIELDS}
    )
    power_multiplier: int = 0
    gear_reverse: int = 0
    gear_1: int = 0
    gear_2: int = 0
    gear_3: int = 0
    gear_4: int = 0
    gear_5: int = 0
    gear_6: int = 0
    gear_7: int = 0
    final_drive_ratio: int = 0
    gear_auto_setting: int = 0
    torque_split: int = 0
    brake_level_front: int = 0
    brake_level_rear: int = 0
    downforce_front: int = 0
    downforce_rear: int = 0
    turbo_boost_1: int = 0
    turbo_boost_2: int = 0
    camber_front: int = 0
    camber_rear: int = 0
    ride_height_front: int = 0
    ride_height_rear: int = 0
    toe_front: int = 0
    toe_rear: int = 0
    spring_rate_front: int = 0
    spring_rate_rear: int = 0
    spring_frequency_front: int = 0
    spring_frequency_rear: int = 0
    damper_bound_front_1: int = 0
    damper_bound_front_2: int = 0
    damper_rebound_front_1: int = 0
    damper_rebound_front_2: int = 0
    damper_bound_rear_1: int = 0
    damper_bound_rear_2: int = 0
    damper_rebound_rear_1: int = 0
    damper_rebound_rear_2: int = 0
    stabilizer_front: int = 0
    stabilizer_rear: int = 0
    lsd_initial_front: int = 0
    lsd_initial_rear: int = 0
    lsd_accel_front: int = 0
    lsd_accel_rear: int = 0
    lsd_decel_front: int = 0
    lsd_decel_rear: int = 0
    asc_level: int = 0
    tcs_level: int = 0
    engine_sound_id: int = 0
    engine_sound_variant: int = 0
    manufacturer: int = 0
    aspiration: int = AspirationType.NON_TURBO
    gear_auto_setting_last: int = 0
    final_drive_ratio_last: int = 0
    tires_front_upgrade_last: int = 0
    tires_rear_upgrade_last: int = 0
    body_id: str = ""
    car_value: int = 0
    displayed_weight: int = 0
    displayed_torque: int = 0
    displayed_power: int = 0
    has_cvt_behaviour: bool = False
    racing_modified: bool = False
    purchased_parts: PurchasedParts = field(default_factory=PurchasedParts)
    dirtiness: int = 0
    _pad_05: bytes = b"\x00\x00\x00"
    _pad_8a: bytes = b"\x00\x00"

    @property
    def drivetrain_code(self) -> int:
        """Top 3 bits of `displayed_weight` storing GT2 drivetrain layout."""
        return (self.displayed_weight >> GT2_DRIVETRAIN_SHIFT) & 0x07

    @property
    def drivetrain_label(self) -> str:
        """Human-readable drivetrain ('FR', 'FF', '4WD', 'MR', 'RR', or raw hex code)."""
        code = self.drivetrain_code
        return GT2_DRIVETRAIN_LABELS.get(code, f"DT{code}")

    @property
    def weight_kg(self) -> int:
        """Unpacked vehicle weight in kg (low 13 bits of `displayed_weight`)."""
        return self.displayed_weight & GT2_WEIGHT_MASK

    def set_weight_and_drivetrain(self, weight_kg: int, drivetrain_code: int | None = None) -> None:
        """Update packed `displayed_weight` while preserving drivetrain unless overridden."""
        dt = self.drivetrain_code if drivetrain_code is None else (drivetrain_code & 0x07)
        wt = max(0, min(weight_kg, GT2_WEIGHT_MASK))
        self.displayed_weight = (dt << GT2_DRIVETRAIN_SHIFT) | wt

    @classmethod
    def from_bytes(cls, data: bytes) -> GarageCar:
        if len(data) != GARAGE_CAR_SIZE:
            raise ValueError(f"GarageCar must be {GARAGE_CAR_SIZE} bytes, got {len(data)}")

        raw_car_id, colour = struct.unpack_from("<IB", data, 0x00)
        pad_05 = bytes(data[0x05:0x08])
        (wheel_hash,) = struct.unpack_from("<I", data, 0x08)

        part_values = struct.unpack_from("<27H", data, 0x0C)
        equipped_parts = dict(zip(EQUIPPED_PART_FIELDS, part_values, strict=True))

        (power_multiplier,) = struct.unpack_from("<H", data, 0x42)
        gears = struct.unpack_from("<8hH", data, 0x44)
        gear_auto, torque_split = struct.unpack_from("<2b", data, 0x56)
        brk_f, brk_r, df_f, df_r = struct.unpack_from("<4B", data, 0x58)
        turbo1, turbo2 = struct.unpack_from("<IH", data, 0x5C)

        tuning_28 = struct.unpack_from("<28B", data, 0x62)
        eng_sound_id, eng_sound_var, mfr, asp, gear_auto_last = struct.unpack_from("<H4B", data, 0x7E)
        fdr_last, tf_last, tr_last = struct.unpack_from("<3H", data, 0x84)
        pad_8a = bytes(data[0x8A:0x8C])

        raw_body_id, car_value, disp_weight, disp_torque, disp_power_flags = struct.unpack_from(
            "<II3H", data, 0x8C
        )
        purchased = PurchasedParts.from_bytes(bytes(data[0x9A:0xA2]))
        (dirtiness,) = struct.unpack_from("<H", data, 0xA2)

        return cls(
            car_id=safe_decode_car_id(raw_car_id),
            colour=colour,
            wheel_code="" if wheel_hash == STOCK_WHEEL_HASH else decode_wheel_hash(wheel_hash),
            equipped_parts=equipped_parts,
            power_multiplier=power_multiplier,
            gear_reverse=gears[0],
            gear_1=gears[1],
            gear_2=gears[2],
            gear_3=gears[3],
            gear_4=gears[4],
            gear_5=gears[5],
            gear_6=gears[6],
            gear_7=gears[7],
            final_drive_ratio=gears[8],
            gear_auto_setting=gear_auto,
            torque_split=torque_split,
            brake_level_front=brk_f,
            brake_level_rear=brk_r,
            downforce_front=df_f,
            downforce_rear=df_r,
            turbo_boost_1=turbo1,
            turbo_boost_2=turbo2,
            camber_front=tuning_28[0],
            camber_rear=tuning_28[1],
            ride_height_front=tuning_28[2],
            ride_height_rear=tuning_28[3],
            toe_front=tuning_28[4],
            toe_rear=tuning_28[5],
            spring_rate_front=tuning_28[6],
            spring_rate_rear=tuning_28[7],
            spring_frequency_front=tuning_28[8],
            spring_frequency_rear=tuning_28[9],
            damper_bound_front_1=tuning_28[10],
            damper_bound_front_2=tuning_28[11],
            damper_rebound_front_1=tuning_28[12],
            damper_rebound_front_2=tuning_28[13],
            damper_bound_rear_1=tuning_28[14],
            damper_bound_rear_2=tuning_28[15],
            damper_rebound_rear_1=tuning_28[16],
            damper_rebound_rear_2=tuning_28[17],
            stabilizer_front=tuning_28[18],
            stabilizer_rear=tuning_28[19],
            lsd_initial_front=tuning_28[20],
            lsd_initial_rear=tuning_28[21],
            lsd_accel_front=tuning_28[22],
            lsd_accel_rear=tuning_28[23],
            lsd_decel_front=tuning_28[24],
            lsd_decel_rear=tuning_28[25],
            asc_level=tuning_28[26],
            tcs_level=tuning_28[27],
            engine_sound_id=eng_sound_id,
            engine_sound_variant=eng_sound_var,
            manufacturer=mfr,
            aspiration=asp,
            gear_auto_setting_last=gear_auto_last,
            final_drive_ratio_last=fdr_last,
            tires_front_upgrade_last=tf_last,
            tires_rear_upgrade_last=tr_last,
            body_id=safe_decode_car_id(raw_body_id),
            car_value=car_value,
            displayed_weight=disp_weight,
            displayed_torque=disp_torque,
            displayed_power=disp_power_flags & 0x3FFF,
            has_cvt_behaviour=bool(disp_power_flags & 0x4000),
            racing_modified=bool(disp_power_flags & 0x8000),
            purchased_parts=purchased,
            dirtiness=dirtiness,
            _pad_05=pad_05,
            _pad_8a=pad_8a,
        )

    def to_bytes(self) -> bytes:
        buf = bytearray(GARAGE_CAR_SIZE)
        struct.pack_into("<IB", buf, 0x00, encode_car_id(self.car_id), self.colour & 0xFF)
        buf[0x05:0x08] = self._pad_05[:3].ljust(3, b"\x00")
        struct.pack_into("<I", buf, 0x08, encode_wheel_hash(self.wheel_code))

        part_values = [self.equipped_parts.get(name, 0) & 0xFFFF for name in EQUIPPED_PART_FIELDS]
        struct.pack_into("<27H", buf, 0x0C, *part_values)

        struct.pack_into("<H", buf, 0x42, self.power_multiplier & 0xFFFF)
        struct.pack_into(
            "<8hH",
            buf,
            0x44,
            self.gear_reverse,
            self.gear_1,
            self.gear_2,
            self.gear_3,
            self.gear_4,
            self.gear_5,
            self.gear_6,
            self.gear_7,
            self.final_drive_ratio & 0xFFFF,
        )
        struct.pack_into("<2b", buf, 0x56, self.gear_auto_setting, self.torque_split)
        struct.pack_into(
            "<4B",
            buf,
            0x58,
            self.brake_level_front & 0xFF,
            self.brake_level_rear & 0xFF,
            self.downforce_front & 0xFF,
            self.downforce_rear & 0xFF,
        )
        struct.pack_into("<IH", buf, 0x5C, self.turbo_boost_1 & 0xFFFFFFFF, self.turbo_boost_2 & 0xFFFF)
        struct.pack_into(
            "<28B",
            buf,
            0x62,
            self.camber_front & 0xFF,
            self.camber_rear & 0xFF,
            self.ride_height_front & 0xFF,
            self.ride_height_rear & 0xFF,
            self.toe_front & 0xFF,
            self.toe_rear & 0xFF,
            self.spring_rate_front & 0xFF,
            self.spring_rate_rear & 0xFF,
            self.spring_frequency_front & 0xFF,
            self.spring_frequency_rear & 0xFF,
            self.damper_bound_front_1 & 0xFF,
            self.damper_bound_front_2 & 0xFF,
            self.damper_rebound_front_1 & 0xFF,
            self.damper_rebound_front_2 & 0xFF,
            self.damper_bound_rear_1 & 0xFF,
            self.damper_bound_rear_2 & 0xFF,
            self.damper_rebound_rear_1 & 0xFF,
            self.damper_rebound_rear_2 & 0xFF,
            self.stabilizer_front & 0xFF,
            self.stabilizer_rear & 0xFF,
            self.lsd_initial_front & 0xFF,
            self.lsd_initial_rear & 0xFF,
            self.lsd_accel_front & 0xFF,
            self.lsd_accel_rear & 0xFF,
            self.lsd_decel_front & 0xFF,
            self.lsd_decel_rear & 0xFF,
            self.asc_level & 0xFF,
            self.tcs_level & 0xFF,
        )
        struct.pack_into(
            "<H4B",
            buf,
            0x7E,
            self.engine_sound_id & 0xFFFF,
            self.engine_sound_variant & 0xFF,
            self.manufacturer & 0xFF,
            self.aspiration & 0xFF,
            self.gear_auto_setting_last & 0xFF,
        )
        struct.pack_into(
            "<3H",
            buf,
            0x84,
            self.final_drive_ratio_last & 0xFFFF,
            self.tires_front_upgrade_last & 0xFFFF,
            self.tires_rear_upgrade_last & 0xFFFF,
        )
        buf[0x8A:0x8C] = self._pad_8a[:2].ljust(2, b"\x00")

        disp_power_flags = self.displayed_power & 0x3FFF
        if self.has_cvt_behaviour:
            disp_power_flags |= 0x4000
        if self.racing_modified:
            disp_power_flags |= 0x8000
        struct.pack_into(
            "<II3H",
            buf,
            0x8C,
            encode_car_id(self.body_id),
            self.car_value & 0xFFFFFFFF,
            self.displayed_weight & 0xFFFF,
            self.displayed_torque & 0xFFFF,
            disp_power_flags,
        )
        buf[0x9A:0xA2] = self.purchased_parts.to_bytes()
        struct.pack_into("<H", buf, 0xA2, self.dirtiness & 0xFFFF)
        return bytes(buf)


@dataclass
class LicenseTestRecord:
    """Single top-5 record entry inside a license test."""

    total_time: int = 0
    sector_1_time: int = 0
    sector_2_time: int = 0
    sector_3_time: int = 0
    speed: int = 0
    name: str = ""
    _separator: int = 0xFFFF
    _raw_name: bytes = b"\x00" * 12


@dataclass
class LicenseTestData:
    """Single license test entry (164 bytes)."""

    best_result: int = LicenseTestResult.NONE
    records: list[LicenseTestRecord] = field(default_factory=lambda: [LicenseTestRecord() for _ in range(5)])
    _byte_0: int = 0
    _mystery_2_3: bytes = b"\x00\x00"

    @classmethod
    def from_bytes(cls, data: bytes, text_encoding: str = "ascii") -> LicenseTestData:
        if len(data) != LICENSE_TEST_SIZE:
            raise ValueError(f"LicenseTestData must be {LICENSE_TEST_SIZE} bytes, got {len(data)}")
        byte_0, best_result = data[0], data[1]
        mystery = bytes(data[2:4])
        records: list[LicenseTestRecord] = []
        for idx in range(5):
            off = 4 + idx * 20
            total_t, s1, s2, s3, speed, sep = struct.unpack_from("<4i2H", data, off)
            name_off = 4 + 100 + idx * 12
            raw_name = bytes(data[name_off : name_off + 12])
            records.append(
                LicenseTestRecord(
                    total_time=total_t,
                    sector_1_time=s1,
                    sector_2_time=s2,
                    sector_3_time=s3,
                    speed=speed,
                    name=decode_fixed_string(raw_name, encoding=text_encoding),
                    _separator=sep,
                    _raw_name=raw_name,
                )
            )
        return cls(best_result=best_result, records=records, _byte_0=byte_0, _mystery_2_3=mystery)

    def to_bytes(self, text_encoding: str = "ascii") -> bytes:
        buf = bytearray(LICENSE_TEST_SIZE)
        buf[0] = self._byte_0 & 0xFF
        buf[1] = self.best_result & 0xFF
        buf[2:4] = self._mystery_2_3[:2].ljust(2, b"\x00")
        for idx, rec in enumerate(self.records[:5]):
            off = 4 + idx * 20
            struct.pack_into(
                "<4i2H",
                buf,
                off,
                rec.total_time,
                rec.sector_1_time,
                rec.sector_2_time,
                rec.sector_3_time,
                rec.speed & 0xFFFF,
                rec._separator & 0xFFFF,
            )
            name_off = 4 + 100 + idx * 12
            buf[name_off : name_off + 12] = encode_fixed_string(
                rec.name, 12, preserve_tail_from=rec._raw_name, encoding=text_encoding
            )
        return bytes(buf)


@dataclass
class MachineTestRecord:
    """Single Machine Test record (20 bytes) preserving uninitialized trailing name bytes."""

    car_id: str = ""
    value: int = 0  # time (400m/1000m) or speed (Max Speed)
    name: str = ""
    _raw_name: bytes = b"\x00" * 12


@dataclass
class MachineTestRecordList:
    """8-entry Machine Test leaderboard (164 bytes)."""

    record_count: int = 0
    records: list[MachineTestRecord] = field(
        default_factory=lambda: [MachineTestRecord() for _ in range(MACHINE_TEST_RECORD_COUNT)]
    )

    @classmethod
    def from_bytes(cls, data: bytes, text_encoding: str = "ascii") -> MachineTestRecordList:
        expected = 4 + MACHINE_TEST_RECORD_COUNT * 20
        if len(data) != expected:
            raise ValueError(f"MachineTestRecordList must be {expected} bytes, got {len(data)}")
        (count,) = struct.unpack_from("<I", data, 0)
        records: list[MachineTestRecord] = []
        for idx in range(MACHINE_TEST_RECORD_COUNT):
            off = 4 + idx * 20
            raw_car, val = struct.unpack_from("<II", data, off)
            raw_name = bytes(data[off + 8 : off + 20])
            records.append(
                MachineTestRecord(
                    car_id=safe_decode_car_id(raw_car),
                    value=val,
                    name=decode_fixed_string(raw_name, encoding=text_encoding),
                    _raw_name=raw_name,
                )
            )
        return cls(record_count=count, records=records)

    def to_bytes(self, text_encoding: str = "ascii") -> bytes:
        buf = bytearray(4 + MACHINE_TEST_RECORD_COUNT * 20)
        struct.pack_into("<I", buf, 0, self.record_count & 0xFFFFFFFF)
        for idx, rec in enumerate(self.records[:MACHINE_TEST_RECORD_COUNT]):
            off = 4 + idx * 20
            struct.pack_into("<II", buf, off, encode_car_id(rec.car_id), rec.value & 0xFFFFFFFF)
            buf[off + 8 : off + 20] = encode_fixed_string(
                rec.name, 12, preserve_tail_from=rec._raw_name, encoding=text_encoding
            )
        return bytes(buf)


@dataclass
class ArcadeRecord:
    """Single Arcade Mode course record (36 bytes)."""

    total_time: int = 0
    sector_1_time: int = 0
    sector_2_time: int = 0
    sector_3_time: int = 0
    speed: int = 0
    car_id: str = ""
    name: str = ""
    _separator: int = 0xFFFF
    _raw_name: bytes = b"\x00" * 12

    @classmethod
    def from_bytes(cls, data: bytes, text_encoding: str = "ascii") -> ArcadeRecord:
        if len(data) != ARCADE_RECORD_SIZE:
            raise ValueError(f"ArcadeRecord must be {ARCADE_RECORD_SIZE} bytes, got {len(data)}")
        t_tot, s1, s2, s3, speed, sep, raw_car = struct.unpack_from("<4i2HI", data, 0)
        raw_name = bytes(data[24:36])
        return cls(
            total_time=t_tot,
            sector_1_time=s1,
            sector_2_time=s2,
            sector_3_time=s3,
            speed=speed,
            car_id=safe_decode_car_id(raw_car),
            name=decode_fixed_string(raw_name, encoding=text_encoding),
            _separator=sep,
            _raw_name=raw_name,
        )

    def to_bytes(self, text_encoding: str = "ascii") -> bytes:
        buf = bytearray(ARCADE_RECORD_SIZE)
        struct.pack_into(
            "<4i2HI",
            buf,
            0,
            self.total_time,
            self.sector_1_time,
            self.sector_2_time,
            self.sector_3_time,
            self.speed & 0xFFFF,
            self._separator & 0xFFFF,
            encode_car_id(self.car_id),
        )
        buf[24:36] = encode_fixed_string(
            self.name, 12, preserve_tail_from=self._raw_name, encoding=text_encoding
        )
        return bytes(buf)


@dataclass
class ArcadeSettings:
    """Arcade settings at SaveData offset 0x0002 (2 bytes)."""

    damage_enabled: bool = False
    laps: int = 2
    _raw_damage_byte: int = 0


@dataclass
class TwoPlayerSettings:
    """2-Player settings at SaveData offset 0x0004 (5 bytes + 1 pad byte)."""

    tire_damage: int = 0
    damage_enabled: bool = False
    laps: int = 2
    handicap: int = 0
    boost: int = 0
    _raw_damage_byte: int = 0


@dataclass
class GlobalSettings:
    """Global audio/camera/UI settings at SaveData offset 0x00AE (8 bytes + 2 pad bytes)."""

    replay_info: int = 0
    camera_position: int = 0
    chase_view: int = 0
    course_map: bool = True
    view_angle: int = 0
    music_volume: int = 100
    sfx_volume: int = 100
    unknown: bool = False
    _raw_course_map_byte: int = 1
    _raw_unknown_byte: int = 0


@dataclass
class GTModeStats:
    """Career statistics block at SaveData offset 0x00F8 (32 bytes)."""

    day: int = 1
    total_races: int = 0
    total_wins: int = 0
    sum_best_rankings: int = 0
    sum_rankings: int = 0
    total_winnings: int = 0
    _pad_04: bytes = b"\x00\x00\x00\x00"
    _pad_18: bytes = b"\x00\x00\x00\x00"


@dataclass
class SaveData:
    """Complete parsed Gran Turismo 2 SaveData (0x7CA0 / 31,904 bytes).

    Every unknown, padding, and reserved slice is preserved so reading and writing back
    an unmodified save produces byte-for-byte identical output.
    """

    language: int = Language.EN_US
    arcade_results: list[int] = field(default_factory=lambda: [ArcadeCompletion.NONE] * ARCADE_TRACK_COUNT)
    stats: GTModeStats = field(default_factory=GTModeStats)
    event_results: list[int] = field(default_factory=lambda: [EventResult.NONE] * EVENT_COUNT)
    ending_movie_unlocked: bool = False
    arcade_records: list[ArcadeRecord] = field(
        default_factory=lambda: [ArcadeRecord() for _ in range(ARCADE_RECORD_COUNT)]
    )
    licenses: dict[str, list[LicenseTestData]] = field(
        default_factory=lambda: {
            name: [LicenseTestData() for _ in range(TESTS_PER_LICENSE)] for name in LICENSE_NAMES
        }
    )
    machine_test_400m: MachineTestRecordList = field(default_factory=MachineTestRecordList)
    machine_test_1000m: MachineTestRecordList = field(default_factory=MachineTestRecordList)
    machine_test_max_speed: MachineTestRecordList = field(default_factory=MachineTestRecordList)
    cars: list[GarageCar] = field(default_factory=list)
    money: int = 10000
    current_car: int = -1
    player_name: str = ""
    crc32: int = 0

    # Preserved raw regions for exact round-trip fidelity
    _raw_header_0001_00b8: bytes = field(default_factory=lambda: b"\x00" * 0xB7)
    _raw_arcade_pad_00cd: bytes = b"\x00\x00\x00"
    _raw_reserved_00d0: bytes = field(default_factory=lambda: b"\x00" * 0x28)
    _raw_event_pad_0194: bytes = b"\x00\x00\x00\x00"
    _raw_reserved_0198: bytes = field(default_factory=lambda: b"\x00" * 0x7D)
    _raw_ending_movie_byte: int = 0
    _raw_ending_pad_0216: bytes = b"\x00\x00"
    _raw_reserved_13d0: bytes = field(default_factory=lambda: b"\x00" * 0x48)
    _raw_unused_garage_slots: bytes = field(
        default_factory=lambda: b"\x00" * (MAX_GARAGE_CARS * GARAGE_CAR_SIZE)
    )
    _raw_current_car_pad_7c8e: int = 0
    _raw_player_name: bytes = b"\x00" * PLAYER_NAME_SIZE
    _raw_car_count_original: int = 0
    arcade_settings: ArcadeSettings = field(default_factory=lambda: ArcadeSettings())
    two_player_settings: TwoPlayerSettings = field(default_factory=lambda: TwoPlayerSettings())
    global_settings: GlobalSettings = field(default_factory=lambda: GlobalSettings())
    _raw_pad_0001: int = 0
    _raw_pad_0009: int = 0
    _raw_controllers_000a_00ae: bytes = field(default_factory=lambda: b"\x00" * 0xA4)
    _raw_global_pad_00b6: bytes = b"\x00\x00"

    @classmethod
    def from_bytes(cls, data: bytes, text_encoding: str = "ascii") -> SaveData:
        if len(data) != SAVE_DATA_SIZE:
            raise ValueError(f"SaveData must be {SAVE_DATA_SIZE} bytes, got {len(data)}")

        language = data[0x0000]
        raw_header_0001_00b8 = bytes(data[0x0001:0x00B8])
        raw_pad_0001 = data[0x0001]
        arcade_settings = ArcadeSettings(
            damage_enabled=data[0x0002] != 0,
            laps=data[0x0003],
            _raw_damage_byte=data[0x0002],
        )
        two_player_settings = TwoPlayerSettings(
            tire_damage=data[0x0004],
            damage_enabled=data[0x0005] != 0,
            laps=data[0x0006],
            handicap=struct.unpack_from("<b", data, 0x0007)[0],
            boost=data[0x0008],
            _raw_damage_byte=data[0x0005],
        )
        raw_pad_0009 = data[0x0009]
        raw_controllers = bytes(data[0x000A:0x00AE])
        global_settings = GlobalSettings(
            replay_info=data[0x00AE],
            camera_position=data[0x00AF],
            chase_view=data[0x00B0],
            course_map=data[0x00B1] != 0,
            view_angle=data[0x00B2],
            music_volume=data[0x00B3],
            sfx_volume=data[0x00B4],
            unknown=data[0x00B5] != 0,
            _raw_course_map_byte=data[0x00B1],
            _raw_unknown_byte=data[0x00B5],
        )
        raw_global_pad = bytes(data[0x00B6:0x00B8])

        arcade_results = list(data[0x00B8 : 0x00B8 + ARCADE_TRACK_COUNT])
        raw_arcade_pad = bytes(data[0x00CD:0x00D0])
        raw_reserved_00d0 = bytes(data[0x00D0:0x00F8])

        day, races, wins, sum_best, sum_rank, winnings = (
            struct.unpack_from("<I", data, 0x00F8)[0],
            struct.unpack_from("<I", data, 0x0100)[0],
            struct.unpack_from("<I", data, 0x0104)[0],
            struct.unpack_from("<I", data, 0x0108)[0],
            struct.unpack_from("<I", data, 0x010C)[0],
            struct.unpack_from("<I", data, 0x0114)[0],
        )
        stats = GTModeStats(
            day=day,
            total_races=races,
            total_wins=wins,
            sum_best_rankings=sum_best,
            sum_rankings=sum_rank,
            total_winnings=winnings,
            _pad_04=bytes(data[0x00FC:0x0100]),
            _pad_18=bytes(data[0x0110:0x0114]),
        )

        # Correctly unpack all 248 packed 4-bit event nibbles (low nibble = even index, high = odd).
        event_results: list[int] = []
        for byte in data[0x0118 : 0x0118 + EVENT_COUNT // 2]:
            event_results.append(byte & 0x0F)
            event_results.append((byte >> 4) & 0x0F)
        raw_event_pad = bytes(data[0x0194:0x0198])
        raw_reserved_0198 = bytes(data[0x0198:0x0215])

        raw_ending_byte = data[0x0215]
        ending_movie_unlocked = raw_ending_byte != 0
        raw_ending_pad = bytes(data[0x0216:0x0218])

        arcade_records: list[ArcadeRecord] = []
        for idx in range(ARCADE_RECORD_COUNT):
            off = 0x0218 + idx * ARCADE_RECORD_SIZE
            arcade_records.append(
                ArcadeRecord.from_bytes(
                    bytes(data[off : off + ARCADE_RECORD_SIZE]), text_encoding=text_encoding
                )
            )

        raw_reserved_13d0 = bytes(data[0x13D0:0x1418])

        licenses: dict[str, list[LicenseTestData]] = {}
        lic_cursor = 0x1418
        for lic_name in LICENSE_NAMES:
            tests: list[LicenseTestData] = []
            for _ in range(TESTS_PER_LICENSE):
                tests.append(
                    LicenseTestData.from_bytes(
                        bytes(data[lic_cursor : lic_cursor + LICENSE_TEST_SIZE]),
                        text_encoding=text_encoding,
                    )
                )
                lic_cursor += LICENSE_TEST_SIZE
            licenses[lic_name] = tests

        mt_size = 4 + MACHINE_TEST_RECORD_COUNT * 20
        mt_400 = MachineTestRecordList.from_bytes(
            bytes(data[0x3A88 : 0x3A88 + mt_size]), text_encoding=text_encoding
        )
        mt_1000 = MachineTestRecordList.from_bytes(
            bytes(data[0x3A88 + mt_size : 0x3A88 + mt_size * 2]), text_encoding=text_encoding
        )
        mt_max = MachineTestRecordList.from_bytes(
            bytes(data[0x3A88 + mt_size * 2 : 0x3A88 + mt_size * 3]), text_encoding=text_encoding
        )

        (car_count_raw,) = struct.unpack_from("<I", data, 0x3C74)
        car_count = min(car_count_raw, MAX_GARAGE_CARS)
        raw_garage = bytes(data[0x3C78 : 0x3C78 + MAX_GARAGE_CARS * GARAGE_CAR_SIZE])
        cars = [
            GarageCar.from_bytes(raw_garage[i * GARAGE_CAR_SIZE : (i + 1) * GARAGE_CAR_SIZE])
            for i in range(car_count)
        ]

        money, current_car = struct.unpack_from("<Ih", data, 0x7C88)
        raw_current_car_pad = data[0x7C8E]
        raw_player_name = bytes(data[0x7C8F : 0x7C8F + PLAYER_NAME_SIZE])
        player_name = decode_fixed_string(raw_player_name, encoding=text_encoding)
        (crc32_val,) = struct.unpack_from("<I", data, SAVE_CRC_RELATIVE_TO_DATA)

        return cls(
            language=language,
            arcade_results=arcade_results,
            stats=stats,
            event_results=event_results,
            ending_movie_unlocked=ending_movie_unlocked,
            arcade_records=arcade_records,
            licenses=licenses,
            machine_test_400m=mt_400,
            machine_test_1000m=mt_1000,
            machine_test_max_speed=mt_max,
            cars=cars,
            money=money,
            current_car=current_car,
            player_name=player_name,
            crc32=crc32_val,
            _raw_header_0001_00b8=raw_header_0001_00b8,
            _raw_arcade_pad_00cd=raw_arcade_pad,
            _raw_reserved_00d0=raw_reserved_00d0,
            _raw_event_pad_0194=raw_event_pad,
            _raw_reserved_0198=raw_reserved_0198,
            _raw_ending_movie_byte=raw_ending_byte,
            _raw_ending_pad_0216=raw_ending_pad,
            _raw_reserved_13d0=raw_reserved_13d0,
            _raw_unused_garage_slots=raw_garage,
            _raw_current_car_pad_7c8e=raw_current_car_pad,
            _raw_player_name=raw_player_name,
            _raw_car_count_original=car_count_raw,
            arcade_settings=arcade_settings,
            two_player_settings=two_player_settings,
            global_settings=global_settings,
            _raw_pad_0001=raw_pad_0001,
            _raw_pad_0009=raw_pad_0009,
            _raw_controllers_000a_00ae=raw_controllers,
            _raw_global_pad_00b6=raw_global_pad,
        )

    @staticmethod
    def _pack_bool_byte(flag: bool, raw_byte: int) -> int:
        return (raw_byte & 0xFF) if flag == (raw_byte != 0) else (1 if flag else 0)

    def _write_settings_header(self, buf: bytearray) -> None:
        buf[0x0000] = self.language & 0xFF
        buf[0x0001] = self._raw_pad_0001 & 0xFF
        buf[0x0002] = self._pack_bool_byte(
            self.arcade_settings.damage_enabled, self.arcade_settings._raw_damage_byte
        )
        buf[0x0003] = self.arcade_settings.laps & 0xFF
        buf[0x0004] = self.two_player_settings.tire_damage & 0xFF
        buf[0x0005] = self._pack_bool_byte(
            self.two_player_settings.damage_enabled, self.two_player_settings._raw_damage_byte
        )
        buf[0x0006] = self.two_player_settings.laps & 0xFF
        struct.pack_into("<b", buf, 0x0007, max(-128, min(127, self.two_player_settings.handicap)))
        buf[0x0008] = self.two_player_settings.boost & 0xFF
        buf[0x0009] = self._raw_pad_0009 & 0xFF
        buf[0x000A:0x00AE] = self._raw_controllers_000a_00ae[:0xA4].ljust(0xA4, b"\x00")
        buf[0x00AE] = self.global_settings.replay_info & 0xFF
        buf[0x00AF] = self.global_settings.camera_position & 0xFF
        buf[0x00B0] = self.global_settings.chase_view & 0xFF
        buf[0x00B1] = self._pack_bool_byte(
            self.global_settings.course_map, self.global_settings._raw_course_map_byte
        )
        buf[0x00B2] = self.global_settings.view_angle & 0xFF
        buf[0x00B3] = self.global_settings.music_volume & 0xFF
        buf[0x00B4] = self.global_settings.sfx_volume & 0xFF
        buf[0x00B5] = self._pack_bool_byte(
            self.global_settings.unknown, self.global_settings._raw_unknown_byte
        )
        buf[0x00B6:0x00B8] = self._raw_global_pad_00b6[:2].ljust(2, b"\x00")

    def _write_progress_and_records(self, buf: bytearray, text_encoding: str) -> None:
        for idx in range(ARCADE_TRACK_COUNT):
            val = self.arcade_results[idx] if idx < len(self.arcade_results) else 0
            buf[0x00B8 + idx] = val & 0xFF
        buf[0x00CD:0x00D0] = self._raw_arcade_pad_00cd[:3].ljust(3, b"\x00")
        buf[0x00D0:0x00F8] = self._raw_reserved_00d0[:0x28].ljust(0x28, b"\x00")

        struct.pack_into("<I", buf, 0x00F8, self.stats.day & 0xFFFFFFFF)
        buf[0x00FC:0x0100] = self.stats._pad_04[:4].ljust(4, b"\x00")
        struct.pack_into(
            "<4I",
            buf,
            0x0100,
            self.stats.total_races & 0xFFFFFFFF,
            self.stats.total_wins & 0xFFFFFFFF,
            self.stats.sum_best_rankings & 0xFFFFFFFF,
            self.stats.sum_rankings & 0xFFFFFFFF,
        )
        buf[0x0110:0x0114] = self.stats._pad_18[:4].ljust(4, b"\x00")
        struct.pack_into("<I", buf, 0x0114, self.stats.total_winnings & 0xFFFFFFFF)

        for idx in range(0, EVENT_COUNT, 2):
            low = (self.event_results[idx] if idx < len(self.event_results) else 0) & 0x0F
            high = (self.event_results[idx + 1] if idx + 1 < len(self.event_results) else 0) & 0x0F
            buf[0x0118 + idx // 2] = low | (high << 4)
        buf[0x0194:0x0198] = self._raw_event_pad_0194[:4].ljust(4, b"\x00")
        buf[0x0198:0x0215] = self._raw_reserved_0198[:0x7D].ljust(0x7D, b"\x00")
        buf[0x0215] = self._pack_bool_byte(self.ending_movie_unlocked, self._raw_ending_movie_byte)
        buf[0x0216:0x0218] = self._raw_ending_pad_0216[:2].ljust(2, b"\x00")

        for idx in range(ARCADE_RECORD_COUNT):
            rec = self.arcade_records[idx] if idx < len(self.arcade_records) else ArcadeRecord()
            off = 0x0218 + idx * ARCADE_RECORD_SIZE
            buf[off : off + ARCADE_RECORD_SIZE] = rec.to_bytes(text_encoding=text_encoding)

    def _write_licenses_and_machine_tests(self, buf: bytearray, text_encoding: str) -> None:
        buf[0x13D0:0x1418] = self._raw_reserved_13d0[:0x48].ljust(0x48, b"\x00")
        lic_cursor = 0x1418
        for lic_name in LICENSE_NAMES:
            tests = self.licenses.get(lic_name, [])
            for test_idx in range(TESTS_PER_LICENSE):
                test = tests[test_idx] if test_idx < len(tests) else LicenseTestData()
                buf[lic_cursor : lic_cursor + LICENSE_TEST_SIZE] = test.to_bytes(
                    text_encoding=text_encoding
                )
                lic_cursor += LICENSE_TEST_SIZE

        mt_size = 4 + MACHINE_TEST_RECORD_COUNT * 20
        buf[0x3A88 : 0x3A88 + mt_size] = self.machine_test_400m.to_bytes(text_encoding=text_encoding)
        buf[0x3A88 + mt_size : 0x3A88 + mt_size * 2] = self.machine_test_1000m.to_bytes(
            text_encoding=text_encoding
        )
        buf[0x3A88 + mt_size * 2 : 0x3A88 + mt_size * 3] = self.machine_test_max_speed.to_bytes(
            text_encoding=text_encoding
        )

    def to_bytes(self, text_encoding: str = "ascii", clear_unused_garage: bool = False) -> bytes:
        """Serialize SaveData to exactly 0x7CA0 bytes.

        The CRC-32 field is written from `self.crc32`; container writers should recalculate
        the CRC-32 across the full `0x7E9C`-byte slot (including the 0x200 SC header).
        """
        buf = bytearray(SAVE_DATA_SIZE)
        self._write_settings_header(buf)
        self._write_progress_and_records(buf, text_encoding)
        self._write_licenses_and_machine_tests(buf, text_encoding)

        capped_cars = self.cars[:MAX_GARAGE_CARS]
        struct.pack_into("<I", buf, 0x3C74, len(capped_cars))
        garage_area_size = MAX_GARAGE_CARS * GARAGE_CAR_SIZE
        if clear_unused_garage:
            garage_buf = bytearray(garage_area_size)
        else:
            garage_buf = bytearray(
                self._raw_unused_garage_slots[:garage_area_size].ljust(garage_area_size, b"\x00")
            )
            if len(capped_cars) < self._raw_car_count_original:
                for slot in range(len(capped_cars), min(self._raw_car_count_original, MAX_GARAGE_CARS)):
                    start = slot * GARAGE_CAR_SIZE
                    garage_buf[start : start + GARAGE_CAR_SIZE] = b"\x00" * GARAGE_CAR_SIZE

        for idx, car in enumerate(capped_cars):
            start = idx * GARAGE_CAR_SIZE
            garage_buf[start : start + GARAGE_CAR_SIZE] = car.to_bytes()
        buf[0x3C78 : 0x3C78 + garage_area_size] = garage_buf

        struct.pack_into("<Ih", buf, 0x7C88, self.money & 0xFFFFFFFF, self.current_car)
        buf[0x7C8E] = self._raw_current_car_pad_7c8e & 0xFF
        buf[0x7C8F : 0x7C8F + PLAYER_NAME_SIZE] = encode_fixed_string(
            self.player_name,
            PLAYER_NAME_SIZE,
            preserve_tail_from=self._raw_player_name,
            encoding=text_encoding,
        )
        struct.pack_into("<I", buf, SAVE_CRC_RELATIVE_TO_DATA, self.crc32 & 0xFFFFFFFF)
        return bytes(buf)
