"""Tests for GT2 profiles, inheritance, profile extractor, and Hybrid Studio."""

from __future__ import annotations

from pathlib import Path
import struct

from turismo_editor.core.profile_extractor import (
    import_cars_into_profile,
    import_events_into_profile,
    inspect_ps1_disc_image,
    save_user_profile,
    scaffold_profile_from_disc,
)
from turismo_editor.games.gt2.encoding import encode_car_id
from turismo_editor.games.gt2.hybrid import (
    HYBRID_PRESETS,
    apply_hybrid_transplant,
    validate_hybrid_car,
)
from turismo_editor.games.gt2.models import GarageCar
from turismo_editor.games.gt2.profiles import SaveProfile, load_all_profiles


def _build_synthetic_iso9660(volume_id: str, files: list[str], sector_size: int = 2048, data_off: int = 0) -> bytes:
    """Build a minimal valid ISO-9660 image with a PVD at sector 16 and root dir at sector 18."""
    total_sectors = 20
    buf = bytearray(total_sectors * sector_size)

    def write_sector(idx: int, payload: bytes) -> None:
        start = idx * sector_size + data_off
        buf[start : start + len(payload)] = payload

    # Root directory at sector 18
    root_dir = bytearray(2048)
    pos = 0
    for name in (".", "..", *files):
        id_bytes = b"\x00" if name == "." else (b"\x01" if name == ".." else f"{name};1".encode("ascii"))
        rec_len = 33 + len(id_bytes) + (1 if len(id_bytes) % 2 == 0 else 0)
        root_dir[pos] = rec_len
        struct.pack_into("<II", root_dir, pos + 2, 18, 18)
        struct.pack_into("<II", root_dir, pos + 10, 2048, 2048)
        root_dir[pos + 25] = 0x02 if name in (".", "..") else 0x00
        root_dir[pos + 32] = len(id_bytes)
        root_dir[pos + 33 : pos + 33 + len(id_bytes)] = id_bytes
        pos += rec_len
    write_sector(18, bytes(root_dir))

    # PVD at sector 16
    pvd = bytearray(2048)
    pvd[0] = 1
    pvd[1:6] = b"CD001"
    pvd[6] = 1
    pvd[40:72] = volume_id.encode("ascii").ljust(32, b" ")
    root_rec = bytearray(34)
    root_rec[0] = 34
    struct.pack_into("<II", root_rec, 2, 18, 18)
    struct.pack_into("<II", root_rec, 10, 2048, 2048)
    root_rec[25] = 0x02
    root_rec[32] = 1
    pvd[156 : 156 + 34] = root_rec
    write_sector(16, bytes(pvd))
    return bytes(buf)


def test_bundled_gt2_profiles_have_verified_cars_and_inheritance() -> None:
    profiles = load_all_profiles(include_user_dir=False)
    for pid in ("vanilla_us", "vanilla_eu", "vanilla_jp", "mod_gt2plus", "mod_gt2as"):
        assert pid in profiles
        assert len(profiles[pid].cars) >= 1200
    assert "Escudo" in profiles["vanilla_us"].get_car_display_name("x2esr")
    assert "GT-ONE" in profiles["vanilla_us"].get_car_display_name("t2g9r")


def test_profile_extractor_csv_pipe_json_and_user_persistence(tmp_path: Path) -> None:
    prof = SaveProfile(id="test_mod", display_name="Test Mod", region="US", is_mod=True, inherits="vanilla_us")

    # Pipe-delimited format (like gt2-cars-ids.txt)
    hx = f"{encode_car_id('x2esr'):08X}"
    pipe_file = tmp_path / "cars.txt"
    pipe_file.write_text(f" * | x2esr | {hx} | Custom Escudo\nINVALID | BAD\n", encoding="utf-8")
    res_cars = import_cars_into_profile(prof, pipe_file)
    assert res_cars.cars_added == 1 and res_cars.skipped_invalid == 1
    assert prof.cars["x2esr"]["name"] == "Custom Escudo"

    # CSV events
    ev_file = tmp_path / "events.csv"
    ev_file.write_text(
        "index,category,name\n0,Sunday Cup,Tahiti Road\n999,Bad,Out of Range\n",
        encoding="utf-8",
    )
    res_ev = import_events_into_profile(prof, ev_file)
    assert res_ev.events_added == 1 and res_ev.skipped_invalid == 1
    assert prof.get_event_label(0) == "Sunday Cup - Tahiti Road"

    # JSON flat car dict
    jfile = tmp_path / "extra.json"
    jfile.write_text('{"k2z2n": "Tommykaira ZZII Mod", "bad!!": "skip"}', encoding="utf-8")
    res_j = import_cars_into_profile(prof, jfile)
    assert res_j.cars_added == 1 and res_j.skipped_invalid == 1
    assert prof.cars["k2z2n"]["name"] == "Tommykaira ZZII Mod"

    # Persist and reload from directory
    out_dir = tmp_path / "profiles"
    save_user_profile(prof, out_dir)
    loaded = load_all_profiles(directory=out_dir, include_user_dir=False)
    assert "test_mod" in loaded
    assert loaded["test_mod"].cars["x2esr"]["name"] == "Custom Escudo"


def test_iso9660_disc_inspector_standard_and_raw_mode2(tmp_path: Path) -> None:
    iso_path = tmp_path / "gt2_us.iso"
    iso_path.write_bytes(_build_synthetic_iso9660("GRAN_TURISMO_2", ["SYSTEM.CNF", "SCUS_944.88", "GT2.VOL"]))
    info = inspect_ps1_disc_image(iso_path)
    assert info.sector_size == 2048
    assert info.serial == "SCUS-94488"
    assert info.region == "US"
    assert info.has_gt2_vol is True and info.has_gt1_car_dat is False

    # Raw MODE2/2352 .bin referenced by .cue
    bin_path = tmp_path / "gt1_jp.bin"
    bin_path.write_bytes(
        _build_synthetic_iso9660("GRAN_TURISMO", ["SCPS_100.45", "CAR.DAT"], sector_size=2352, data_off=24)
    )
    cue_path = tmp_path / "gt1_jp.cue"
    cue_path.write_text('FILE "gt1_jp.bin" BINARY\n  TRACK 01 MODE2/2352\n', encoding="utf-8")
    info_cue, scaffold = scaffold_profile_from_disc(cue_path, "gt1_jp_mod", "GT1 JP Mod")
    assert info_cue.sector_size == 2352
    assert info_cue.serial == "SCPS-10045"
    assert info_cue.has_gt1_car_dat is True
    assert scaffold.id == "gt1_jp_mod" and scaffold.text_encoding == "shift_jis"


def test_guided_hybrid_studio_transplant_and_validation() -> None:
    profiles = load_all_profiles(include_user_dir=False)
    prof = profiles["vanilla_us"]

    target = GarageCar(car_id="k2z2n", body_id="k2z2n", displayed_power=540, displayed_weight=1000, power_multiplier=1000)
    donor = GarageCar(
        car_id="x2esr",
        body_id="x2esr",
        wheel_code="bb001-5s",
        displayed_power=981,
        displayed_weight=800,
        power_multiplier=1200,
        turbo_boost_1=12345,
        engine_sound_id=77,
        racing_modified=True,
    )
    donor.equipped_parts["engine"] = 999
    donor.equipped_parts["turbine_kit"] = 42

    hybrid, log = apply_hybrid_transplant(target, donor, HYBRID_PRESETS["engine_swap"])
    assert hybrid.car_id == "k2z2n"  # target identity preserved
    assert hybrid.equipped_parts["engine"] == 999
    assert hybrid.engine_sound_id == 77
    assert hybrid.turbo_boost_1 == 12345
    assert hybrid.power_multiplier == 1200
    assert hybrid.displayed_power == 981
    assert any("Engine" in line for line in log)

    diags_ok = validate_hybrid_car(hybrid, prof)
    assert all(d.severity == "ok" for d in diags_ok)

    # Corrupt ghost car / extreme multiplier / zero weight caught cleanly
    bad = GarageCar(car_id="0xFFFFFFFF", body_id="x2esr", displayed_power=20000, displayed_weight=0, power_multiplier=30000)
    diags_bad = validate_hybrid_car(bad, prof)
    severities = {d.severity for d in diags_bad}
    assert "error" in severities and "warning" in severities
