"""Encoding and decoding helpers for GT2 identifiers and fixed-length strings."""

from __future__ import annotations

CAR_ID_CHARSET = "-0123456789abcdefghijklmnopqrstuvwxyz"
WHEEL_MANUFACTURERS = ("bb", "br", "du", "en", "fa", "oz", "ra", "sp", "yo")
WHEEL_LUGS = ("-", "4", "5", "6")
STOCK_WHEEL_HASH = 0x100


def decode_car_id(car_id: int) -> str:
    """Decode a 30-bit GT2 car identifier (5 x 6-bit chars) into its 5-character code."""
    chars: list[str] = []
    for shift in range(5):
        idx = (car_id >> (shift * 6)) & 0x3F
        if idx >= len(CAR_ID_CHARSET):
            raise ValueError(f"Invalid car ID character index {idx} in 0x{car_id:08X}")
        chars.append(CAR_ID_CHARSET[idx])
    return "".join(reversed(chars))


def safe_decode_car_id(car_id: int) -> str:
    """Decode a GT2 car ID, falling back to hex representation if corrupted or out of range."""
    if car_id == 0:
        return ""
    try:
        return decode_car_id(car_id)
    except ValueError:
        return f"0x{car_id:08X}"


def encode_car_id(code: str) -> int:
    """Encode a 5-character GT2 car code (or empty / 0xHEX fallback) into a uint32."""
    cleaned = code.strip()
    if not cleaned:
        return 0
    if cleaned.lower().startswith("0x"):
        value = int(cleaned, 16)
        if not 0 <= value <= 0xFFFFFFFF:
            raise ValueError(f"Car ID hex value out of range: {code}")
        return value
    if len(cleaned) != 5:
        raise ValueError(f"Car code must be 5 characters long, got {code!r}")
    result = 0
    for ch in cleaned.lower():
        idx = CAR_ID_CHARSET.find(ch)
        if idx < 0:
            raise ValueError(f"Invalid character {ch!r} in car code {code!r}")
        result = (result << 6) | idx
    return result & 0xFFFFFFFF


def decode_wheel_hash(wheel_hash: int) -> str:
    """Decode a GT2 wheel filename hash into '{mfr}{num:03d}-{lugs}{color}', or '' for stock."""
    if wheel_hash in (0, STOCK_WHEEL_HASH):
        return ""
    mfr_idx = (wheel_hash >> 24) // 0x10
    wheel_num = (wheel_hash >> 16) & 0xFF
    lug_idx = ((wheel_hash >> 8) & 0xFF) // 0x20
    colour_byte = wheel_hash & 0xFF
    if mfr_idx >= len(WHEEL_MANUFACTURERS) or lug_idx >= len(WHEEL_LUGS) or not (32 <= colour_byte <= 126):
        return f"0x{wheel_hash:08X}"
    return f"{WHEEL_MANUFACTURERS[mfr_idx]}{wheel_num:03d}-{WHEEL_LUGS[lug_idx]}{chr(colour_byte)}"


def encode_wheel_hash(text: str) -> int:
    """Encode a GT2 wheel filename (or empty for stock / 0xHEX fallback) into a uint32."""
    cleaned = text.strip()
    if not cleaned:
        return STOCK_WHEEL_HASH
    if cleaned.lower().startswith("0x"):
        value = int(cleaned, 16)
        if not 0 <= value <= 0xFFFFFFFF:
            raise ValueError(f"Wheel hash hex value out of range: {text}")
        return value
    if len(cleaned) != 8 or cleaned[5] != "-":
        raise ValueError(f"Wheel code must match 'mmNNN-lc' (8 chars), got {text!r}")
    mfr = cleaned[:2].lower()
    if mfr not in WHEEL_MANUFACTURERS:
        raise ValueError(f"Unknown wheel manufacturer {mfr!r}")
    wheel_num = int(cleaned[2:5])
    if not 0 <= wheel_num <= 255:
        raise ValueError(f"Wheel number must be 0..255, got {wheel_num}")
    lug = cleaned[6]
    if lug not in WHEEL_LUGS:
        raise ValueError(f"Unknown wheel lug count {lug!r}")
    colour = ord(cleaned[7])
    mfr_part = (WHEEL_MANUFACTURERS.index(mfr) * 0x10) << 24
    num_part = wheel_num << 16
    lug_part = (WHEEL_LUGS.index(lug) * 0x20) << 8
    return (mfr_part + num_part + lug_part + colour + 0x200) & 0xFFFFFFFF


def compute_track_hash(track_name: str) -> int:
    """Compute GT2's 32-bit rolling rotate-left-6 hash for an internal track name."""
    value = 0
    for byte in track_name.encode("ascii"):
        value = ((value << 6) | (value >> 26)) & 0xFFFFFFFF
        value = (value + byte) & 0xFFFFFFFF
    return value


def decode_fixed_string(raw: bytes, encoding: str = "ascii") -> str:
    """Decode a null-terminated byte buffer, falling back gracefully on non-ASCII bytes."""
    end = raw.find(b"\x00")
    payload = raw if end < 0 else raw[:end]
    try:
        return payload.decode(encoding)
    except UnicodeDecodeError:
        try:
            return payload.decode("shift_jis")
        except UnicodeDecodeError:
            return payload.decode("latin-1")


def encode_fixed_string(
    text: str,
    length: int,
    preserve_tail_from: bytes | None = None,
    encoding: str = "ascii",
) -> bytes:
    """Encode a string into a fixed-size null-terminated buffer, optionally preserving trailing bytes.

    If `preserve_tail_from` is supplied and the decoded text is unchanged, the exact original
    buffer is returned so uninitialized trailing memory bytes stay intact during round-trips.
    """
    if (
        preserve_tail_from is not None
        and len(preserve_tail_from) == length
        and decode_fixed_string(preserve_tail_from, encoding=encoding) == text
    ):
        return bytes(preserve_tail_from)

    try:
        encoded = text.encode(encoding)
    except UnicodeEncodeError:
        try:
            encoded = text.encode("shift_jis")
        except UnicodeEncodeError:
            encoded = text.encode("latin-1", errors="replace")

    max_content = max(0, length - 1)
    encoded = encoded[:max_content]
    if preserve_tail_from is not None and len(preserve_tail_from) == length:
        buf = bytearray(preserve_tail_from)
        buf[: len(encoded)] = encoded
        buf[len(encoded)] = 0
        return bytes(buf)

    return encoded + b"\x00" * (length - len(encoded))
