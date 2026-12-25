"""Multi-game PS1 container tests: GT1 + GT2 coexistence, chaining, GME, MCS, SC, PSV, backups."""

from __future__ import annotations

from pathlib import Path
import struct

import pytest

from turismo_editor.containers import (
    MC_BLOCK_SIZE,
    MC_FRAME_SIZE,
    MC_RAW_SIZE,
    ContainerFormat,
    build_mcs_directory_frame,
    open_ps1_container,
    update_mc_frame_xor,
    verify_mc_frame_xor,
)
from turismo_editor.containers.ps1_card import (
    GME_HEADER_SIZE,
    GME_MAGIC,
    MCS_HEADER_SIZE,
    NEXT_BLOCK_END,
    PSV_HEADER_SIZE,
    PSV_MAGIC,
    SC_HEADER_SIZE,
    STATE_IN_USE_FIRST,
    STATE_IN_USE_LAST,
    STATE_IN_USE_MIDDLE,
)
from turismo_editor.games.base import GameId
from turismo_editor.games.gt1.checksum import (
    GT1_EDC_RELATIVE_TO_SC,
    compute_gt1_edc,
)
from turismo_editor.games.gt1.profiles import GT1_EXPECTED_SLOT_SIZE
from turismo_editor.games.gt2.checksum import (
    SAVE_CRC_RELATIVE_TO_SC,
    SAVE_SLOT_SIZE,
    compute_gt2_crc32,
)
from turismo_editor.games.gt2.models import Language
from turismo_editor.games.registry import GameRegistry


def _build_valid_gt2_slot(money: int = 50000, player: bytes = b"RACER") -> bytes:
    slot = bytearray(SAVE_SLOT_SIZE)
    slot[0:2] = b"SC"
    slot[2] = 0x13
    slot[3] = 0x04
    slot[SC_HEADER_SIZE] = Language.EN_US
    struct.pack_into("<I", slot, SC_HEADER_SIZE + 0x7C88, money)
    slot[SC_HEADER_SIZE + 0x7C8F : SC_HEADER_SIZE + 0x7C8F + len(player)] = player
    slot[SAVE_CRC_RELATIVE_TO_SC + 4 :] = b"\xFF" * (SAVE_SLOT_SIZE - (SAVE_CRC_RELATIVE_TO_SC + 4))
    struct.pack_into("<I", slot, SAVE_CRC_RELATIVE_TO_SC, compute_gt2_crc32(slot))
    return bytes(slot)


def _build_gt1_slot(credits: int = 10000) -> bytes:
    slot = bytearray(GT1_EXPECTED_SLOT_SIZE)
    slot[0:2] = b"SC"
    slot[2] = 0x11
    slot[3] = 0x05
    struct.pack_into("<i", slot, SC_HEADER_SIZE + 0x04, credits)
    struct.pack_into("<h", slot, SC_HEADER_SIZE + 0x18, -1)
    edc = compute_gt1_edc(slot[SC_HEADER_SIZE:GT1_EDC_RELATIVE_TO_SC])
    struct.pack_into("<I", slot, GT1_EDC_RELATIVE_TO_SC, edc)
    return bytes(slot)


def _write_dir_entry(
    mc: bytearray, block_idx: int, state: int, size: int, next_block_1based: int | None, filename: str
) -> None:
    frame = bytearray(MC_FRAME_SIZE)
    next_ptr = NEXT_BLOCK_END if next_block_1based is None else next_block_1based - 1
    struct.pack_into("<IIH", frame, 0x00, state, size, next_ptr)
    raw_name = filename.encode("ascii")[:20]
    frame[0x0A : 0x0A + len(raw_name)] = raw_name
    update_mc_frame_xor(frame)
    off = block_idx * MC_FRAME_SIZE
    mc[off : off + MC_FRAME_SIZE] = frame


def _write_chained_slot(mc: bytearray, chain: tuple[int, ...], slot_bytes: bytes, filename: str) -> None:
    for i, blk in enumerate(chain):
        state = (
            STATE_IN_USE_FIRST
            if i == 0
            else STATE_IN_USE_LAST
            if i == len(chain) - 1
            else STATE_IN_USE_MIDDLE
        )
        next_blk = None if i == len(chain) - 1 else chain[i + 1]
        _write_dir_entry(mc, blk, state, len(slot_bytes) if i == 0 else 0, next_blk, filename if i == 0 else "")
        chunk = slot_bytes[i * MC_BLOCK_SIZE : (i + 1) * MC_BLOCK_SIZE]
        mc[blk * MC_BLOCK_SIZE : (blk + 1) * MC_BLOCK_SIZE] = chunk


def _make_blank_mc() -> bytearray:
    mc = bytearray(MC_RAW_SIZE)
    hdr = bytearray(MC_FRAME_SIZE)
    hdr[0:2] = b"MC"
    update_mc_frame_xor(hdr)
    mc[0:MC_FRAME_SIZE] = hdr
    return mc


def test_combined_gt1_and_fragmented_gt2_on_same_card(tmp_path: Path) -> None:
    mc = _make_blank_mc()
    # Unrelated save on block 1
    _write_dir_entry(mc, 1, STATE_IN_USE_FIRST, MC_BLOCK_SIZE, None, "BASCUS-99999OTHER")
    mc[MC_BLOCK_SIZE : MC_BLOCK_SIZE * 2] = b"\x42" * MC_BLOCK_SIZE

    gt2_chain = (3, 7, 2, 11)
    gt1_chain = (4, 5, 6, 8, 9)
    _write_chained_slot(mc, gt2_chain, _build_valid_gt2_slot(), "BASCUS-94488GT2")
    _write_chained_slot(mc, gt1_chain, _build_gt1_slot(), "BASCUS-94194GT1")

    mc_path = tmp_path / "mixed.mcr"
    mc_path.write_bytes(mc)

    container = open_ps1_container(mc_path)
    assert len(container.entries) == 3  # unrelated + GT2 + GT1

    registry = GameRegistry()
    detected = registry.scan_container(container)
    assert len(detected) == 2

    gt2_det = next(d for d in detected if d.game_id == GameId.GT2)
    gt1_det = next(d for d in detected if d.game_id == GameId.GT1)

    assert gt2_det.editable is True
    assert gt2_det.region == "US"
    assert gt2_det.entry.block_indices == gt2_chain
    assert gt2_det.checksum_valid is True

    assert gt1_det.editable is True
    assert gt1_det.region == "US"
    assert gt1_det.entry.block_indices == gt1_chain
    assert gt1_det.entry.payload_size == GT1_EXPECTED_SLOT_SIZE
    assert gt1_det.checksum_valid is True
    gt1_handler = registry.get_handler(GameId.GT1)
    gt1_orig = container.read_entry_payload(gt1_det.entry.entry_index)
    gt1_save = gt1_handler.parse(gt1_det, gt1_orig)
    assert gt1_handler.build(gt1_det, gt1_orig, gt1_save) == gt1_orig

    # Edit GT2 and verify GT1 + unrelated block remain untouched
    gt2_handler = registry.get_handler(GameId.GT2)
    orig_payload = container.read_entry_payload(gt2_det.entry.entry_index)
    save = gt2_handler.parse(gt2_det, orig_payload)
    assert gt2_handler.build(gt2_det, orig_payload, save) == orig_payload

    save.money = 1234567
    updated = gt2_handler.build(gt2_det, orig_payload, save)
    container.write_entry_payload(gt2_det.entry.entry_index, updated)
    backup = container.save_to_path(create_backup=True)
    assert backup is not None and backup.read_bytes() == mc

    reopened = open_ps1_container(mc_path)
    assert reopened.data[MC_BLOCK_SIZE : MC_BLOCK_SIZE * 2] == b"\x42" * MC_BLOCK_SIZE
    for blk in gt2_chain + gt1_chain:
        dir_off = blk * MC_FRAME_SIZE
        assert verify_mc_frame_xor(reopened.data[dir_off : dir_off + MC_FRAME_SIZE])
    re_gt2 = next(d for d in registry.scan_container(reopened) if d.game_id == GameId.GT2)
    assert re_gt2.checksum_valid is True
    assert gt2_handler.parse(re_gt2, reopened.read_entry_payload(re_gt2.entry.entry_index)).money == 1234567


def test_gme_mcs_sc_and_psv_containers(tmp_path: Path) -> None:
    # GME (PAL GT2)
    mc = _make_blank_mc()
    _write_chained_slot(mc, (1, 2, 3, 4), _build_valid_gt2_slot(), "BESCES-12380GT2")
    gme_hdr = bytearray(GME_HEADER_SIZE)
    gme_hdr[: len(GME_MAGIC)] = GME_MAGIC
    gme_path = tmp_path / "pal.gme"
    gme_path.write_bytes(gme_hdr + mc)

    registry = GameRegistry()
    gme_c = open_ps1_container(gme_path)
    assert gme_c.format == ContainerFormat.GME
    gme_det = registry.scan_container(gme_c)[0]
    assert gme_det.game_id == GameId.GT2 and gme_det.region == "EU"

    # Export MCS and re-open
    mcs_path = tmp_path / "exported.mcs"
    gme_c.export_entry_mcs(mcs_path, gme_det.entry.entry_index)
    mcs_c = open_ps1_container(mcs_path)
    assert mcs_c.format == ContainerFormat.MCS
    mcs_det = registry.scan_container(mcs_c)[0]
    assert mcs_det.entry.serial == "SCES-12380" and mcs_det.checksum_valid is True

    # Direct raw SC
    sc_path = tmp_path / "raw.sc"
    sc_path.write_bytes(_build_valid_gt2_slot(money=77777))
    sc_c = open_ps1_container(sc_path)
    assert sc_c.format == ContainerFormat.SC
    sc_det = registry.scan_container(sc_c)[0]
    assert sc_det.game_id == GameId.GT2 and sc_det.checksum_valid is True

    # Direct PSV (non-resignable)
    psv_hdr = bytearray(PSV_HEADER_SIZE)
    psv_hdr[: len(PSV_MAGIC)] = PSV_MAGIC
    psv_hdr[100:112] = b"BASCUS-94488"
    psv_path = tmp_path / "ps3.psv"
    psv_path.write_bytes(psv_hdr + _build_valid_gt2_slot(money=88888))
    psv_c = open_ps1_container(psv_path)
    assert psv_c.format == ContainerFormat.PSV and psv_c.can_resign is False
    assert any("re-sign" in w.lower() for w in psv_c.container_warnings)
    psv_det = registry.scan_container(psv_c)[0]
    assert psv_det.entry.serial == "SCUS-94488" and psv_det.checksum_valid is True

    # Direct MCS write round-trip
    direct_mcs = tmp_path / "single.mcs"
    direct_mcs.write_bytes(build_mcs_directory_frame("BASCUS-94488GT2", SAVE_SLOT_SIZE) + _build_valid_gt2_slot(money=9000))
    dc = open_ps1_container(direct_mcs)
    det = registry.scan_container(dc)[0]
    h = registry.get_handler(GameId.GT2)
    orig = dc.read_entry_payload(0)
    s = h.parse(det, orig)
    s.money = 44444
    dc.write_entry_payload(0, h.build(det, orig, s))
    dc.save_to_path(create_backup=False)
    assert len(direct_mcs.read_bytes()) == MCS_HEADER_SIZE + SAVE_SLOT_SIZE
    assert h.parse(registry.scan_container(open_ps1_container(direct_mcs))[0], open_ps1_container(direct_mcs).read_entry_payload(0)).money == 44444
