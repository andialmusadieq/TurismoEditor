"""Typed data models for Gran Turismo 1 (PS1) save data (0x6BA8 bytes)."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from enum import IntEnum

from .checksum import GT1_EDC_RELATIVE_TO_DATA, GT1_SAVE_DATA_SIZE

GT1_MAX_GARAGE_CARS = 100
GT1_GARAGE_CAR_SIZE = 0x60  # 96 bytes
GT1_MAX_CREDITS = 2_000_000_000  # Stored in hundreds of yen (Cr in US/EU, x100 in JP)
GT1_LICENSE_CLASSES = ("B", "A", "IA")
GT1_TESTS_PER_LICENSE = 8

GT1_PART_FIELDS: tuple[str, ...] = (
    "engine_balance",
    "brakes",
    "brake_controller",
    "clutch",
    "compression",
    "rom_tuning",
    "displacement_increase",
    "flywheel",
    "transmission",
    "intercooler",
    "weight_reduction",
    "muffler",
    "na_tuning",
    "port_polish",
    "drive_shaft",
    "racing_modification",
    "front_stabilizer",
    "rear_stabilizer",
    "suspension",
    "tires",
    "turbine",
)

# Byte offsets within the 0x6BA8-byte GT1 save payload (after 0x200 SC header)
_OFF_ELAPSED = 0x0000
_OFF_CREDITS = 0x0004
_OFF_DAY = 0x0008
_OFF_PAD_0C = 0x000C
_OFF_CURRENT_CAR = 0x0018
_OFF_CAR_COUNT = 0x001A
_OFF_CAR_PRICES = 0x001C
_OFF_CARS = 0x01AC
_OFF_OWNED_PARTS = 0x272C
_OFF_LICENSE_RANKS = 0x2B54
_OFF_RECORDS_TAIL = 0x2B6C
_OFF_OPTIONS = 0x6B18

_CAR_PRICES_SIZE = GT1_MAX_GARAGE_CARS * 4  # 0x190
_CARS_ARRAY_SIZE = GT1_MAX_GARAGE_CARS * GT1_GARAGE_CAR_SIZE  # 0x2580
_OWNED_PARTS_SIZE = _OFF_LICENSE_RANKS - _OFF_OWNED_PARTS  # 0x428
_LICENSE_RANKS_SIZE = len(GT1_LICENSE_CLASSES) * GT1_TESTS_PER_LICENSE  # 0x18
_RECORDS_TAIL_SIZE = _OFF_OPTIONS - _OFF_RECORDS_TAIL  # 0x3FAC
_OPTIONS_SIZE = GT1_EDC_RELATIVE_TO_DATA - _OFF_OPTIONS  # 0x8C


class GT1LicenseResult(IntEnum):
    NONE = 0
    BRONZE = 1
    SILVER = 2
    GOLD = 3


@dataclass
class GT1Damper:
    """Front or rear 4-byte damper tuning block."""

    f1_bump: int = 0
    f1_rev: int = 0
    f2_bump: int = 0
    f2_rev: int = 0


@dataclass
class GT1GarageCar:
    """Single Gran Turismo 1 garage car entry (0x60 / 96 bytes).

    On the memory card, `code`'s low 12 bits store `(car_id + 1)` (1-based database index),
    and the upper 4 bits store the paint color index (`0..15`).
    """

    car_id: int = -1  # 0-based DB index (-1 when raw low-12 bits are 0)
    color: int = 0
    adjustment: int = 0
    parts: dict[str, int] = field(
        default_factory=lambda: {name: 0 for name in GT1_PART_FIELDS}
    )
    gear_ratios: list[int] = field(default_factory=lambda: [0] * 8)
    gear_count: int = 0
    wastegate: int = 0
    brake_f: int = 0
    downforce_f: int = 0
    stabilizer_f: int = 0
    camber_f: int = 0
    ride_height_f: int = 0
    spring_f: int = 0
    damper_f: GT1Damper = field(default_factory=GT1Damper)
    brake_f_level: int = 0
    stabilizer_f_level: int = 0
    damper_f_level: int = 0
    brake_r: int = 0
    downforce_r: int = 0
    stabilizer_r: int = 0
    camber_r: int = 0
    ride_height_r: int = 0
    spring_r: int = 0
    damper_r: GT1Damper = field(default_factory=GT1Damper)
    brake_r_level: int = 0
    stabilizer_r_level: int = 0
    damper_r_level: int = 0
    dirt: int = 0
    special_model: int = 0
    _pad_5c: bytes = b"\x00\x00\x00"

    @classmethod
    def from_bytes(cls, data: bytes) -> GT1GarageCar:
        if len(data) != GT1_GARAGE_CAR_SIZE:
            raise ValueError(f"GT1GarageCar must be {GT1_GARAGE_CAR_SIZE} bytes, got {len(data)}")

        raw_code, adjustment = struct.unpack_from("<Hh", data, 0x00)
        raw_index = raw_code & 0x0FFF
        color = (raw_code >> 12) & 0x0F
        car_id = raw_index - 1 if raw_index > 0 else -1

        part_vals = struct.unpack_from(f"<{len(GT1_PART_FIELDS)}H", data, 0x04)
        parts = dict(zip(GT1_PART_FIELDS, part_vals, strict=True))
        gear_ratios = list(struct.unpack_from("<8H", data, 0x2E))

        gear_count, wastegate = struct.unpack_from("<2B", data, 0x3E)
        f_vals = struct.unpack_from("<13B", data, 0x40)
        r_vals = struct.unpack_from("<13B", data, 0x4D)
        (dirt,) = struct.unpack_from("<H", data, 0x5A)
        pad_5c = bytes(data[0x5C:0x5F])
        special_model = data[0x5F]

        return cls(
            car_id=car_id,
            color=color,
            adjustment=adjustment,
            parts=parts,
            gear_ratios=gear_ratios,
            gear_count=gear_count,
            wastegate=wastegate,
            brake_f=f_vals[0],
            downforce_f=f_vals[1],
            stabilizer_f=f_vals[2],
            camber_f=f_vals[3],
            ride_height_f=f_vals[4],
            spring_f=f_vals[5],
            damper_f=GT1Damper(*f_vals[6:10]),
            brake_f_level=f_vals[10],
            stabilizer_f_level=f_vals[11],
            damper_f_level=f_vals[12],
            brake_r=r_vals[0],
            downforce_r=r_vals[1],
            stabilizer_r=r_vals[2],
            camber_r=r_vals[3],
            ride_height_r=r_vals[4],
            spring_r=r_vals[5],
            damper_r=GT1Damper(*r_vals[6:10]),
            brake_r_level=r_vals[10],
            stabilizer_r_level=r_vals[11],
            damper_r_level=r_vals[12],
            dirt=dirt,
            special_model=special_model,
            _pad_5c=pad_5c,
        )

    def to_bytes(self) -> bytes:
        buf = bytearray(GT1_GARAGE_CAR_SIZE)
        stored_index = 0 if self.car_id < 0 else (self.car_id + 1) & 0x0FFF
        raw_code = ((self.color & 0x0F) << 12) | stored_index
        struct.pack_into("<Hh", buf, 0x00, raw_code, self.adjustment)

        part_vals = [self.parts.get(name, 0) & 0xFFFF for name in GT1_PART_FIELDS]
        struct.pack_into(f"<{len(GT1_PART_FIELDS)}H", buf, 0x04, *part_vals)

        gears = (self.gear_ratios[:8] + [0] * 8)[:8]
        struct.pack_into("<8H", buf, 0x2E, *(g & 0xFFFF for g in gears))
        struct.pack_into("<2B", buf, 0x3E, self.gear_count & 0xFF, self.wastegate & 0xFF)
        struct.pack_into(
            "<13B",
            buf,
            0x40,
            self.brake_f & 0xFF,
            self.downforce_f & 0xFF,
            self.stabilizer_f & 0xFF,
            self.camber_f & 0xFF,
            self.ride_height_f & 0xFF,
            self.spring_f & 0xFF,
            self.damper_f.f1_bump & 0xFF,
            self.damper_f.f1_rev & 0xFF,
            self.damper_f.f2_bump & 0xFF,
            self.damper_f.f2_rev & 0xFF,
            self.brake_f_level & 0xFF,
            self.stabilizer_f_level & 0xFF,
            self.damper_f_level & 0xFF,
        )
        struct.pack_into(
            "<13B",
            buf,
            0x4D,
            self.brake_r & 0xFF,
            self.downforce_r & 0xFF,
            self.stabilizer_r & 0xFF,
            self.camber_r & 0xFF,
            self.ride_height_r & 0xFF,
            self.spring_r & 0xFF,
            self.damper_r.f1_bump & 0xFF,
            self.damper_r.f1_rev & 0xFF,
            self.damper_r.f2_bump & 0xFF,
            self.damper_r.f2_rev & 0xFF,
            self.brake_r_level & 0xFF,
            self.stabilizer_r_level & 0xFF,
            self.damper_r_level & 0xFF,
        )
        struct.pack_into("<H", buf, 0x5A, self.dirt & 0xFFFF)
        buf[0x5C:0x5F] = self._pad_5c[:3].ljust(3, b"\x00")
        buf[0x5F] = self.special_model & 0xFF
        return bytes(buf)


@dataclass
class GT1SaveData:
    """Complete parsed Gran Turismo 1 SaveData (0x6BA8 / 27,560 bytes).

    Preserves every record table, owned-parts block, unused garage slot, padding byte,
    and options block verbatim for exact byte-for-byte round-trip fidelity.
    """

    elapsed_seconds: int = 0
    credits: int = 10000
    game_day: int = 1
    current_car: int = -1
    cars: list[GT1GarageCar] = field(default_factory=list)
    car_prices: list[int] = field(default_factory=list)
    licenses: dict[str, list[int]] = field(
        default_factory=lambda: {
            cls_name: [int(GT1LicenseResult.NONE)] * GT1_TESTS_PER_LICENSE
            for cls_name in GT1_LICENSE_CLASSES
        }
    )
    edc32: int = 0

    # Preserved raw regions for exact byte-for-byte round-trip fidelity
    _raw_pad_0c: bytes = b"\x00" * 12
    _raw_car_prices_full: bytes = field(default_factory=lambda: b"\x00" * _CAR_PRICES_SIZE)
    _raw_cars_full: bytes = field(default_factory=lambda: b"\x00" * _CARS_ARRAY_SIZE)
    _raw_owned_parts: bytes = field(default_factory=lambda: b"\x00" * _OWNED_PARTS_SIZE)
    _raw_records_tail: bytes = field(default_factory=lambda: b"\x00" * _RECORDS_TAIL_SIZE)
    _raw_options: bytes = field(default_factory=lambda: b"\x00" * _OPTIONS_SIZE)
    _raw_car_count_original: int = 0

    @classmethod
    def from_bytes(cls, data: bytes) -> GT1SaveData:
        if len(data) != GT1_SAVE_DATA_SIZE:
            raise ValueError(f"GT1SaveData must be {GT1_SAVE_DATA_SIZE} bytes, got {len(data)}")

        elapsed, credits, game_day = struct.unpack_from("<3i", data, _OFF_ELAPSED)
        raw_pad_0c = bytes(data[_OFF_PAD_0C : _OFF_PAD_0C + 12])
        current_car, raw_car_count = struct.unpack_from("<2h", data, _OFF_CURRENT_CAR)

        raw_prices = bytes(data[_OFF_CAR_PRICES : _OFF_CAR_PRICES + _CAR_PRICES_SIZE])
        raw_cars = bytes(data[_OFF_CARS : _OFF_CARS + _CARS_ARRAY_SIZE])
        clamped_count = max(0, min(raw_car_count, GT1_MAX_GARAGE_CARS))

        all_prices = struct.unpack_from(f"<{GT1_MAX_GARAGE_CARS}i", raw_prices, 0)
        car_prices = list(all_prices[:clamped_count])
        cars = [
            GT1GarageCar.from_bytes(
                raw_cars[i * GT1_GARAGE_CAR_SIZE : (i + 1) * GT1_GARAGE_CAR_SIZE]
            )
            for i in range(clamped_count)
        ]

        raw_owned_parts = bytes(data[_OFF_OWNED_PARTS : _OFF_OWNED_PARTS + _OWNED_PARTS_SIZE])
        raw_lic = data[_OFF_LICENSE_RANKS : _OFF_LICENSE_RANKS + _LICENSE_RANKS_SIZE]
        licenses: dict[str, list[int]] = {}
        for idx, cls_name in enumerate(GT1_LICENSE_CLASSES):
            start = idx * GT1_TESTS_PER_LICENSE
            licenses[cls_name] = list(raw_lic[start : start + GT1_TESTS_PER_LICENSE])

        raw_records_tail = bytes(data[_OFF_RECORDS_TAIL : _OFF_RECORDS_TAIL + _RECORDS_TAIL_SIZE])
        raw_options = bytes(data[_OFF_OPTIONS : _OFF_OPTIONS + _OPTIONS_SIZE])
        (edc32,) = struct.unpack_from("<I", data, GT1_EDC_RELATIVE_TO_DATA)

        return cls(
            elapsed_seconds=elapsed,
            credits=credits,
            game_day=game_day,
            current_car=current_car,
            cars=cars,
            car_prices=car_prices,
            licenses=licenses,
            edc32=edc32,
            _raw_pad_0c=raw_pad_0c,
            _raw_car_prices_full=raw_prices,
            _raw_cars_full=raw_cars,
            _raw_owned_parts=raw_owned_parts,
            _raw_records_tail=raw_records_tail,
            _raw_options=raw_options,
            _raw_car_count_original=raw_car_count,
        )

    def to_bytes(self, clear_unused_garage: bool = False) -> bytes:
        """Serialize GT1SaveData to exactly 0x6BA8 bytes.

        Writes `self.edc32` at `+0x6BA4`; handlers should recompute EDC across `[0, 0x6BA4)`.
        """
        buf = bytearray(GT1_SAVE_DATA_SIZE)
        struct.pack_into("<3i", buf, _OFF_ELAPSED, self.elapsed_seconds, self.credits, self.game_day)
        buf[_OFF_PAD_0C : _OFF_PAD_0C + 12] = self._raw_pad_0c[:12].ljust(12, b"\x00")

        capped_cars = self.cars[:GT1_MAX_GARAGE_CARS]
        struct.pack_into("<2h", buf, _OFF_CURRENT_CAR, self.current_car, len(capped_cars))

        if clear_unused_garage:
            prices_buf = bytearray(_CAR_PRICES_SIZE)
            cars_buf = bytearray(_CARS_ARRAY_SIZE)
        else:
            prices_buf = bytearray(self._raw_car_prices_full[:_CAR_PRICES_SIZE].ljust(_CAR_PRICES_SIZE, b"\x00"))
            cars_buf = bytearray(self._raw_cars_full[:_CARS_ARRAY_SIZE].ljust(_CARS_ARRAY_SIZE, b"\x00"))
            if len(capped_cars) < self._raw_car_count_original:
                for slot in range(len(capped_cars), min(self._raw_car_count_original, GT1_MAX_GARAGE_CARS)):
                    struct.pack_into("<i", prices_buf, slot * 4, 0)
                    st = slot * GT1_GARAGE_CAR_SIZE
                    cars_buf[st : st + GT1_GARAGE_CAR_SIZE] = b"\x00" * GT1_GARAGE_CAR_SIZE

        for idx, car in enumerate(capped_cars):
            price = self.car_prices[idx] if idx < len(self.car_prices) else 0
            struct.pack_into("<i", prices_buf, idx * 4, price)
            st = idx * GT1_GARAGE_CAR_SIZE
            cars_buf[st : st + GT1_GARAGE_CAR_SIZE] = car.to_bytes()

        buf[_OFF_CAR_PRICES : _OFF_CAR_PRICES + _CAR_PRICES_SIZE] = prices_buf
        buf[_OFF_CARS : _OFF_CARS + _CARS_ARRAY_SIZE] = cars_buf
        buf[_OFF_OWNED_PARTS : _OFF_OWNED_PARTS + _OWNED_PARTS_SIZE] = (
            self._raw_owned_parts[:_OWNED_PARTS_SIZE].ljust(_OWNED_PARTS_SIZE, b"\x00")
        )

        for idx, cls_name in enumerate(GT1_LICENSE_CLASSES):
            results = self.licenses.get(cls_name, [])
            base = _OFF_LICENSE_RANKS + idx * GT1_TESTS_PER_LICENSE
            for t_idx in range(GT1_TESTS_PER_LICENSE):
                val = results[t_idx] if t_idx < len(results) else 0
                buf[base + t_idx] = val & 0xFF

        buf[_OFF_RECORDS_TAIL : _OFF_RECORDS_TAIL + _RECORDS_TAIL_SIZE] = (
            self._raw_records_tail[:_RECORDS_TAIL_SIZE].ljust(_RECORDS_TAIL_SIZE, b"\x00")
        )
        buf[_OFF_OPTIONS : _OFF_OPTIONS + _OPTIONS_SIZE] = (
            self._raw_options[:_OPTIONS_SIZE].ljust(_OPTIONS_SIZE, b"\x00")
        )
        struct.pack_into("<I", buf, GT1_EDC_RELATIVE_TO_DATA, self.edc32 & 0xFFFFFFFF)
        return bytes(buf)
