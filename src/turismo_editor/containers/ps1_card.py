"""Generic PS1 memory card and save-container I/O with linked-list block chaining.

Game-agnostic: scans ALL PlayStation 1 saves inside MC, GME, MCS, SC, and PSV files
so both Gran Turismo 1 (5-block) and Gran Turismo 2 (4-block) coexist safely alongside
unrelated games on the same memory card.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile

MC_MAGIC = b"MC"
SC_MAGIC = b"SC"
PSV_MAGIC = b"\x00VSP"
GME_MAGIC = b"123-456-STD"

MC_FRAME_SIZE = 0x80  # 128 bytes
MC_BLOCK_SIZE = 0x2000  # 8,192 bytes (64 frames)
MC_BLOCK_COUNT = 16  # Block 0 = FAT directory, Blocks 1..15 = save data
MC_RAW_SIZE = MC_BLOCK_COUNT * MC_BLOCK_SIZE  # 131,072 bytes (128 KB)
SC_HEADER_SIZE = 0x200  # 4 frames x 128 bytes (title header + up to 3 icon frames)

GME_HEADER_SIZE = 3904  # 0xF40
PSV_HEADER_SIZE = 132  # 0x84
MCS_HEADER_SIZE = MC_FRAME_SIZE  # 128 (0x80)

STATE_IN_USE_FIRST = 0x51
STATE_IN_USE_MIDDLE = 0x52
STATE_IN_USE_LAST = 0x53
STATE_FREE = 0xA0
NEXT_BLOCK_END = 0xFFFF

SERIAL_PATTERN = re.compile(r"(SC[A-Z]{2}-\d{5}|SL[A-Z]{2}-\d{5}|PAPX-\d{5})")


class ContainerFormat(str, Enum):
    MC = "MC"
    GME = "GME"
    MCS = "MCS"
    SC = "SC"
    PSV = "PSV"


def compute_mc_frame_xor(frame: bytes | bytearray | memoryview) -> int:
    """Compute the PS1 memory card 128-byte frame XOR checksum over bytes 0x00..0x7E."""
    if len(frame) != MC_FRAME_SIZE:
        raise ValueError(f"PS1 memory card frame must be {MC_FRAME_SIZE} bytes, got {len(frame)}")
    result = 0
    for byte in frame[: MC_FRAME_SIZE - 1]:
        result ^= byte
    return result


def verify_mc_frame_xor(frame: bytes | bytearray | memoryview) -> bool:
    """Return True if byte 0x7F matches the XOR of bytes 0x00..0x7E."""
    return compute_mc_frame_xor(frame) == frame[MC_FRAME_SIZE - 1]


def update_mc_frame_xor(frame: bytearray) -> None:
    """Update byte 0x7F of a mutable 128-byte PS1 memory card frame in place."""
    frame[MC_FRAME_SIZE - 1] = compute_mc_frame_xor(frame)


def extract_serial(text: str) -> str:
    """Extract a PS1 product serial code (e.g. 'SCUS-94488') from a save filename/header."""
    match = SERIAL_PATTERN.search(text.upper())
    return match.group(1) if match else ""


def _decode_mc_filename(dir_frame: bytes | bytearray) -> str:
    raw = bytes(dir_frame[0x0A:0x1F])
    end = raw.find(b"\x00")
    if end >= 0:
        raw = raw[:end]
    return raw.decode("ascii", errors="ignore")


def _follow_block_chain(
    raw: bytes | bytearray, base_offset: int, start_block: int
) -> tuple[list[int], bool]:
    """Follow a PS1 Memory Card FAT linked list starting at `start_block` (1..15)."""
    chain: list[int] = []
    visited: set[int] = set()
    xor_ok = True
    current = start_block

    while True:
        if not (1 <= current < MC_BLOCK_COUNT):
            raise ValueError(f"Invalid memory card block pointer: {current}")
        if current in visited:
            raise ValueError(f"Cyclic block pointer detected at block {current}")
        visited.add(current)
        chain.append(current)

        dir_off = base_offset + current * MC_FRAME_SIZE
        dir_frame = raw[dir_off : dir_off + MC_FRAME_SIZE]
        if not verify_mc_frame_xor(dir_frame):
            xor_ok = False

        (state,) = struct.unpack_from("<I", dir_frame, 0x00)
        (next_ptr,) = struct.unpack_from("<H", dir_frame, 0x08)

        if current != start_block and state not in (STATE_IN_USE_MIDDLE, STATE_IN_USE_LAST):
            raise ValueError(
                f"Corrupted block chain at block {current}: unexpected state 0x{state:08X}"
            )
        if next_ptr == NEXT_BLOCK_END:
            break
        current = next_ptr + 1

    return chain, xor_ok


def build_mcs_directory_frame(filename: str, payload_size: int) -> bytes:
    """Build a valid 128-byte PS1 directory entry frame for a single-save `.mcs` file."""
    frame = bytearray(MC_FRAME_SIZE)
    struct.pack_into("<IIH", frame, 0x00, STATE_IN_USE_FIRST, payload_size, NEXT_BLOCK_END)
    encoded_name = filename.encode("ascii", errors="ignore")[:20]
    frame[0x0A : 0x0A + len(encoded_name)] = encoded_name
    update_mc_frame_xor(frame)
    return bytes(frame)


def atomic_write_bytes(target_path: Path, payload: bytes, create_backup: bool) -> Path | None:
    """Atomically write bytes to `target_path`, optionally creating a `.bak` copy first."""
    backup_path: Path | None = None
    if create_backup and target_path.exists():
        backup_path = target_path.with_name(target_path.name + ".bak")
        shutil.copy2(target_path, backup_path)

    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target_path.parent), prefix=".turismo_", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return backup_path


@dataclass
class PS1SaveEntry:
    """Generic descriptor for any PS1 save entry discovered inside a container."""

    entry_index: int
    serial: str
    filename: str
    block_indices: tuple[int, ...] = ()
    payload_size: int = 0
    dir_xor_valid: bool = True
    _raw_mcs_dir_frame: bytes = b""
    warnings: list[str] = field(default_factory=list)


class PS1Container:
    """Game-agnostic PS1 save container (MC, GME, MCS, SC, PSV)."""

    def __init__(self, path: Path | None, fmt: ContainerFormat, data: bytearray) -> None:
        self.path = path
        self.format = fmt
        self.data = data
        self._mc_base_offset = GME_HEADER_SIZE if fmt == ContainerFormat.GME else 0
        self.entries: list[PS1SaveEntry] = []
        self._scan_entries()

    @property
    def can_resign(self) -> bool:
        """PS3 `.psv` files require Sony ECDSA signatures that cannot be generated locally."""
        return self.format != ContainerFormat.PSV

    @property
    def container_warnings(self) -> tuple[str, ...]:
        warnings: list[str] = []
        if self.format == ContainerFormat.PSV:
            warnings.append(
                "PS3 .psv format cannot be cryptographically re-signed by Turismo Editor. "
                "You must re-sign it externally before importing onto a real PS3."
            )
        return tuple(warnings)

    def _scan_entries(self) -> None:
        self.entries.clear()
        if self.format in (ContainerFormat.MC, ContainerFormat.GME):
            self._scan_memory_card()
        elif self.format == ContainerFormat.MCS:
            dir_frame = bytes(self.data[:MCS_HEADER_SIZE])
            filename = _decode_mc_filename(dir_frame)
            serial = extract_serial(filename) or "Unknown"
            payload_size = len(self.data) - MCS_HEADER_SIZE
            self.entries.append(
                PS1SaveEntry(
                    entry_index=0,
                    serial=serial,
                    filename=filename,
                    payload_size=payload_size,
                    dir_xor_valid=verify_mc_frame_xor(dir_frame),
                    _raw_mcs_dir_frame=dir_frame,
                )
            )
        elif self.format == ContainerFormat.SC:
            self.entries.append(
                PS1SaveEntry(
                    entry_index=0,
                    serial="Unknown",
                    filename="",
                    payload_size=len(self.data),
                    dir_xor_valid=True,
                )
            )
        elif self.format == ContainerFormat.PSV:
            raw_serial_field = bytes(self.data[0x64:0x84]).decode("ascii", errors="ignore")
            serial = extract_serial(raw_serial_field)
            if not serial:
                serial = self.data[102:112].decode("ascii", errors="ignore").strip("\x00") or "Unknown"
            self.entries.append(
                PS1SaveEntry(
                    entry_index=0,
                    serial=serial,
                    filename=raw_serial_field.strip("\x00"),
                    payload_size=len(self.data) - PSV_HEADER_SIZE,
                    dir_xor_valid=True,
                )
            )

    def _scan_memory_card(self) -> None:
        base = self._mc_base_offset
        for block_idx in range(1, MC_BLOCK_COUNT):
            dir_off = base + block_idx * MC_FRAME_SIZE
            dir_frame = self.data[dir_off : dir_off + MC_FRAME_SIZE]
            (state,) = struct.unpack_from("<I", dir_frame, 0x00)
            if state != STATE_IN_USE_FIRST:
                continue

            filename = _decode_mc_filename(dir_frame)
            serial = extract_serial(filename) or "Unknown"
            warnings: list[str] = []
            try:
                chain, xor_ok = _follow_block_chain(self.data, base, block_idx)
            except ValueError as exc:
                self.entries.append(
                    PS1SaveEntry(
                        entry_index=len(self.entries),
                        serial=serial,
                        filename=filename,
                        block_indices=(block_idx,),
                        payload_size=0,
                        dir_xor_valid=False,
                        _raw_mcs_dir_frame=bytes(dir_frame),
                        warnings=[str(exc)],
                    )
                )
                continue

            if not xor_ok:
                warnings.append("One or more PS1 directory frame XOR checksums are invalid.")

            self.entries.append(
                PS1SaveEntry(
                    entry_index=len(self.entries),
                    serial=serial,
                    filename=filename,
                    block_indices=tuple(chain),
                    payload_size=len(chain) * MC_BLOCK_SIZE,
                    dir_xor_valid=xor_ok,
                    _raw_mcs_dir_frame=bytes(dir_frame),
                    warnings=warnings,
                )
            )

    def get_entry(self, entry_index: int) -> PS1SaveEntry:
        if not (0 <= entry_index < len(self.entries)):
            raise IndexError(f"Invalid entry index {entry_index}; available: 0..{len(self.entries) - 1}")
        return self.entries[entry_index]

    def read_entry_payload(self, entry_index: int) -> bytes:
        """Return the assembled raw save bytes for `entry_index` (starting at 'SC')."""
        entry = self.get_entry(entry_index)
        if self.format in (ContainerFormat.MC, ContainerFormat.GME):
            base = self._mc_base_offset
            out = bytearray()
            for blk in entry.block_indices:
                off = base + blk * MC_BLOCK_SIZE
                out.extend(self.data[off : off + MC_BLOCK_SIZE])
            return bytes(out)
        if self.format == ContainerFormat.MCS:
            return bytes(self.data[MCS_HEADER_SIZE:])
        if self.format == ContainerFormat.PSV:
            return bytes(self.data[PSV_HEADER_SIZE:])
        return bytes(self.data)

    def write_entry_payload(self, entry_index: int, payload: bytes) -> None:
        """Write modified save bytes back to the exact chained blocks/region of `entry_index`."""
        entry = self.get_entry(entry_index)
        if self.format in (ContainerFormat.MC, ContainerFormat.GME):
            expected_max = len(entry.block_indices) * MC_BLOCK_SIZE
            if len(payload) > expected_max:
                raise ValueError(
                    f"Payload ({len(payload)} B) exceeds allocated chain capacity ({expected_max} B)"
                )
            base = self._mc_base_offset
            for idx, blk in enumerate(entry.block_indices):
                chunk_start = idx * MC_BLOCK_SIZE
                chunk = payload[chunk_start : chunk_start + MC_BLOCK_SIZE]
                dest_off = base + blk * MC_BLOCK_SIZE
                self.data[dest_off : dest_off + len(chunk)] = chunk
        elif self.format == ContainerFormat.MCS:
            end_off = MCS_HEADER_SIZE + len(payload)
            self.data[MCS_HEADER_SIZE:end_off] = payload
        elif self.format == ContainerFormat.PSV:
            end_off = PSV_HEADER_SIZE + len(payload)
            self.data[PSV_HEADER_SIZE:end_off] = payload
        else:
            self.data[: len(payload)] = payload

    def save_to_path(self, target_path: Path | None = None, create_backup: bool = True) -> Path | None:
        """Atomically write the container buffer to disk, returning the backup path if created."""
        dest = target_path or self.path
        if dest is None:
            raise ValueError("No output path specified for saving container")
        backup = atomic_write_bytes(dest, bytes(self.data), create_backup=create_backup)
        self.path = dest
        return backup

    def free_block_indices(self) -> list[int]:
        """Return 1-based data block indices currently marked free on an MC/GME memory card."""
        if self.format not in (ContainerFormat.MC, ContainerFormat.GME):
            return []
        base = self._mc_base_offset
        free: list[int] = []
        for blk in range(1, MC_BLOCK_COUNT):
            dir_off = base + blk * MC_FRAME_SIZE
            (state,) = struct.unpack_from("<I", self.data, dir_off)
            if state >= STATE_FREE:
                free.append(blk)
        return free

    def to_raw_mc_bytes(self) -> bytes:
        """Extract the raw 128 KB PS1 memory card image from an MC or GME container."""
        if self.format == ContainerFormat.MC:
            return bytes(self.data[:MC_RAW_SIZE])
        if self.format == ContainerFormat.GME:
            return bytes(self.data[GME_HEADER_SIZE : GME_HEADER_SIZE + MC_RAW_SIZE])
        raise ValueError(f"Cannot convert single-save {self.format.value} container to full memory card")

    def export_converted_card(self, output_path: Path, target_format: ContainerFormat) -> None:
        """Convert an MC/GME memory card to raw MC (`.mcr`/`.mcd`/`.srm`/`.mc`) or DexDrive `.gme`."""
        raw_mc = self.to_raw_mc_bytes()
        if target_format == ContainerFormat.MC:
            out = raw_mc
        elif target_format == ContainerFormat.GME:
            header = bytearray(GME_HEADER_SIZE)
            header[: len(GME_MAGIC)] = GME_MAGIC
            out = bytes(header) + raw_mc
        else:
            raise ValueError(f"Unsupported card conversion target: {target_format.value}")
        atomic_write_bytes(output_path, out, create_backup=False)

    def delete_entry(self, entry_index: int) -> None:
        """Free all blocks allocated to `entry_index` on an MC/GME memory card."""
        if self.format not in (ContainerFormat.MC, ContainerFormat.GME):
            raise ValueError("Deleting entries is only supported on MC/GME memory cards")
        entry = self.get_entry(entry_index)
        base = self._mc_base_offset
        for blk in entry.block_indices:
            dir_off = base + blk * MC_FRAME_SIZE
            frame = bytearray(MC_FRAME_SIZE)
            struct.pack_into("<IIH", frame, 0x00, STATE_FREE, 0, NEXT_BLOCK_END)
            update_mc_frame_xor(frame)
            self.data[dir_off : dir_off + MC_FRAME_SIZE] = frame
        self._scan_entries()

    def import_payload_as_entry(
        self, payload: bytes, filename: str, prefer_contiguous: bool = True
    ) -> tuple[int, ...]:
        """Allocate free blocks on an MC/GME card and write a PS1 save payload + FAT chain."""
        if self.format not in (ContainerFormat.MC, ContainerFormat.GME):
            raise ValueError("Importing into a memory card requires an MC/GME container")
        needed = (len(payload) + MC_BLOCK_SIZE - 1) // MC_BLOCK_SIZE
        free = self.free_block_indices()
        if len(free) < needed:
            raise ValueError(f"Not enough free blocks: need {needed}, only {len(free)} available")

        chosen = _pick_allocation_blocks(free, needed, prefer_contiguous)
        rem = len(payload) % MC_BLOCK_SIZE
        padded = payload + (b"\xFF" * (MC_BLOCK_SIZE - rem) if rem else b"")

        base = self._mc_base_offset
        encoded_name = filename.encode("ascii", errors="ignore")[:20]
        for idx, blk in enumerate(chosen):
            state, next_ptr = _block_state_and_next(idx, chosen)
            dir_frame = _build_entry_dir_frame(
                state,
                len(padded) if idx == 0 else 0,
                next_ptr,
                encoded_name if idx == 0 else None,
            )
            dir_off = base + blk * MC_FRAME_SIZE
            self.data[dir_off : dir_off + MC_FRAME_SIZE] = dir_frame
            blk_off = base + blk * MC_BLOCK_SIZE
            self.data[blk_off : blk_off + MC_BLOCK_SIZE] = padded[
                idx * MC_BLOCK_SIZE : (idx + 1) * MC_BLOCK_SIZE
            ]

        self._scan_entries()
        return tuple(chosen)

    def copy_entry_to(self, dest: PS1Container, entry_index: int) -> tuple[int, ...]:
        """Copy a save entry from this container into free blocks of `dest`."""
        entry = self.get_entry(entry_index)
        payload = self.read_entry_payload(entry_index)
        filename = entry.filename or (f"BA{entry.serial}GT" if entry.serial else "BASCUS-94488GT2")
        return dest.import_payload_as_entry(payload, filename)

    def export_entry_mcs(
        self,
        output_path: Path,
        entry_index: int,
        payload_override: bytes | None = None,
        fallback_filename: str = "BASCUS-94488GT2",
    ) -> None:
        """Export any PS1 save entry as a standalone `.mcs` backup file."""
        entry = self.get_entry(entry_index)
        payload = payload_override if payload_override is not None else self.read_entry_payload(entry_index)
        if not payload:
            raise ValueError("Cannot export empty save entry")

        # Align payload to full 8 KB blocks
        rem = len(payload) % MC_BLOCK_SIZE
        if rem:
            payload = payload + b"\xFF" * (MC_BLOCK_SIZE - rem)

        if entry._raw_mcs_dir_frame and len(entry._raw_mcs_dir_frame) == MCS_HEADER_SIZE:
            dir_frame = bytearray(entry._raw_mcs_dir_frame)
            struct.pack_into("<IIH", dir_frame, 0x00, STATE_IN_USE_FIRST, len(payload), NEXT_BLOCK_END)
            update_mc_frame_xor(dir_frame)
            header = bytes(dir_frame)
        else:
            header = build_mcs_directory_frame(entry.filename or fallback_filename, len(payload))

        atomic_write_bytes(output_path, header + payload, create_backup=False)


def _pick_allocation_blocks(free: list[int], needed: int, prefer_contiguous: bool) -> list[int]:
    if prefer_contiguous:
        for start in range(0, len(free) - needed + 1):
            window = free[start : start + needed]
            if window[-1] - window[0] == needed - 1:
                return window
    return free[:needed]


def _build_entry_dir_frame(state: int, size_bytes: int, next_ptr: int, encoded_name: bytes | None) -> bytes:
    dir_frame = bytearray(MC_FRAME_SIZE)
    struct.pack_into("<IIH", dir_frame, 0x00, state, size_bytes, next_ptr)
    if encoded_name is not None:
        dir_frame[0x0A : 0x0A + len(encoded_name)] = encoded_name
    update_mc_frame_xor(dir_frame)
    return bytes(dir_frame)


def _block_state_and_next(idx: int, chosen: list[int]) -> tuple[int, int]:
    if idx == 0:
        state = STATE_IN_USE_FIRST
    elif idx == len(chosen) - 1:
        state = STATE_IN_USE_LAST
    else:
        state = STATE_IN_USE_MIDDLE
    next_ptr = NEXT_BLOCK_END if idx == len(chosen) - 1 else chosen[idx + 1] - 1
    return state, next_ptr


def _is_gme_container(data: bytes | bytearray) -> bool:
    if len(data) < GME_HEADER_SIZE + MC_RAW_SIZE:
        return False
    if data.startswith(GME_MAGIC):
        return True
    return (
        len(data) == GME_HEADER_SIZE + MC_RAW_SIZE
        and bytes(data[GME_HEADER_SIZE : GME_HEADER_SIZE + 2]) == MC_MAGIC
    )


def _is_mcs_container(data: bytes | bytearray) -> bool:
    return (
        len(data) >= MCS_HEADER_SIZE + SC_HEADER_SIZE
        and bytes(data[MCS_HEADER_SIZE : MCS_HEADER_SIZE + 2]) == SC_MAGIC
        and struct.unpack_from("<I", data, 0x00)[0] == STATE_IN_USE_FIRST
    )


def detect_container_format(data: bytes | bytearray) -> ContainerFormat:
    """Detect PS1 save container format strictly from magic bytes and minimum length."""
    if len(data) >= PSV_HEADER_SIZE + SC_HEADER_SIZE and data.startswith(PSV_MAGIC):
        return ContainerFormat.PSV
    if _is_gme_container(data):
        return ContainerFormat.GME
    if len(data) >= MC_RAW_SIZE and data.startswith(MC_MAGIC):
        return ContainerFormat.MC
    if _is_mcs_container(data):
        return ContainerFormat.MCS
    if len(data) >= SC_HEADER_SIZE and data.startswith(SC_MAGIC):
        return ContainerFormat.SC
    raise ValueError("Unsupported or unrecognized PlayStation 1 save file format")


def create_blank_memory_card(path: Path | None = None) -> PS1Container:
    """Create a properly formatted empty 128 KB PS1 memory card image."""
    raw = bytearray(MC_RAW_SIZE)
    hdr = bytearray(MC_FRAME_SIZE)
    hdr[0:2] = MC_MAGIC
    update_mc_frame_xor(hdr)
    raw[0:MC_FRAME_SIZE] = hdr
    for blk in range(1, MC_BLOCK_COUNT):
        frame = bytearray(MC_FRAME_SIZE)
        struct.pack_into("<IIH", frame, 0x00, STATE_FREE, 0, NEXT_BLOCK_END)
        update_mc_frame_xor(frame)
        off = blk * MC_FRAME_SIZE
        raw[off : off + MC_FRAME_SIZE] = frame
    return PS1Container(path=path, fmt=ContainerFormat.MC, data=raw)


def open_ps1_container(path: str | Path) -> PS1Container:
    """Read and parse any PS1 memory card or single-save container file."""
    file_path = Path(path)
    raw = bytearray(file_path.read_bytes())
    fmt = detect_container_format(raw)
    return PS1Container(path=file_path, fmt=fmt, data=raw)
