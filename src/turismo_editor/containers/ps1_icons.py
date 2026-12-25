"""PlayStation 1 save header (Shift-JIS title) and 16x16 4-bpp icon frame decoder."""

from __future__ import annotations

from dataclasses import dataclass
import struct

from turismo_editor.containers.ps1_card import SC_HEADER_SIZE, SC_MAGIC

ICON_WIDTH = 16
ICON_HEIGHT = 16


@dataclass(frozen=True)
class PS1SaveHeader:
    """Decoded 0x200-byte 'SC' header present at the start of every PS1 save slot."""

    icon_frame_count: int
    block_count: int
    title: str
    icon_frames_rgba: tuple[bytes, ...]  # Each element is 16*16*4 = 1,024 RGBA bytes


def _bgr555_to_rgba(color: int) -> tuple[int, int, int, int]:
    """Convert a PS1 15-bit BGR555 palette entry into 8-bit RGBA."""
    r = ((color >> 0) & 0x1F) * 255 // 31
    g = ((color >> 5) & 0x1F) * 255 // 31
    b = ((color >> 10) & 0x1F) * 255 // 31
    # PS1 treats raw 0x0000 as transparent black when STP bit is 0 in icon rendering.
    a = 0 if color == 0 else 255
    return r, g, b, a


def _decode_icon_frame(frame_data: bytes, palette: list[tuple[int, int, int, int]]) -> bytes:
    """Decode one 128-byte 16x16 4-bpp PS1 icon frame into 1,024 bytes of RGBA pixels."""
    rgba = bytearray(ICON_WIDTH * ICON_HEIGHT * 4)
    out = 0
    for byte in frame_data:
        low_idx = byte & 0x0F
        high_idx = (byte >> 4) & 0x0F
        rgba[out : out + 4] = palette[low_idx]
        rgba[out + 4 : out + 8] = palette[high_idx]
        out += 8
    return bytes(rgba)


def decode_sc_header(payload: bytes | bytearray) -> PS1SaveHeader | None:
    """Decode the 'SC' title and animated icon frames from a PS1 save payload."""
    if len(payload) < SC_HEADER_SIZE or bytes(payload[:2]) != SC_MAGIC:
        return None

    icon_flag = payload[0x02]
    block_count = payload[0x03]
    if icon_flag == 0x11:
        frame_count = 1
    elif icon_flag == 0x12:
        frame_count = 2
    elif icon_flag == 0x13:
        frame_count = 3
    else:
        frame_count = 1

    raw_title = bytes(payload[0x04:0x44])
    null_pos = raw_title.find(b"\x00")
    if null_pos >= 0:
        raw_title = raw_title[:null_pos]
    try:
        title = raw_title.decode("shift_jis").strip()
    except UnicodeDecodeError:
        title = raw_title.decode("latin-1", errors="replace").strip()

    clut_entries = struct.unpack_from("<16H", payload, 0x60)
    palette = [_bgr555_to_rgba(entry) for entry in clut_entries]

    frames: list[bytes] = []
    for idx in range(frame_count):
        off = 0x80 + idx * 0x80
        frames.append(_decode_icon_frame(bytes(payload[off : off + 0x80]), palette))

    return PS1SaveHeader(
        icon_frame_count=frame_count,
        block_count=block_count,
        title=title,
        icon_frames_rgba=tuple(frames),
    )
