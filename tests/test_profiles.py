"""Tests for GT1 & GT2 serial region detection and GT2 JSON profile loading."""

from __future__ import annotations

import pytest

from turismo_editor.games.gt1.profiles import detect_gt1_region, is_gt1_serial
from turismo_editor.games.gt2.profiles import (
    detect_region,
    is_gt2_serial,
    load_all_profiles,
    pick_default_profile,
)


@pytest.mark.parametrize(
    ("serial", "region"),
    [
        ("SCUS-94455", "US"),
        ("SCUS-94488", "US"),
        ("SCUS-94588", "US"),
        ("SCES-02380", "EU"),
        ("SCES-12380", "EU"),
        ("SCPS-10116", "JP"),
        ("SCPS-10117", "JP"),
        ("SCPS-45457", "JP"),
        ("SCPS-45458", "JP"),
        ("SCPS-91326", "JP"),
        ("SCPS-91327", "JP"),
        ("SCAJ-01001", "JP"),
        ("SCAJ-01002", "JP"),
        ("SCUS-99999", "Unknown"),
    ],
)
def test_gt2_serial_region_detection(serial: str, region: str) -> None:
    assert detect_region(serial) == region
    assert is_gt2_serial(serial) is (region != "Unknown")


@pytest.mark.parametrize(
    ("serial", "region"),
    [
        ("SCUS-94194", "US"),
        ("SCES-00984", "EU"),
        ("SCPS-10045", "JP"),
        ("SCPS-45149", "JP"),
        ("SCPS-91128", "JP"),
        ("SCPS-91301", "JP"),
        ("SCUS-94488", "Unknown"),
    ],
)
def test_gt1_serial_region_detection(serial: str, region: str) -> None:
    assert detect_gt1_region(serial) == region
    assert is_gt1_serial(serial) is (region != "Unknown")


def test_load_all_gt2_profiles_and_defaults() -> None:
    profiles = load_all_profiles()
    assert {"vanilla_us", "vanilla_eu", "vanilla_jp", "mod_gt2plus", "mod_gt2as"} <= set(
        profiles.keys()
    )
    assert pick_default_profile("SCUS-94488", profiles).id == "vanilla_us"
    assert pick_default_profile("SCES-12380", profiles).id == "vanilla_eu"
    assert pick_default_profile("SCPS-10117", profiles).id == "vanilla_jp"
    assert pick_default_profile("UNKNOWN", profiles).id == "vanilla_us"

    eu = profiles["vanilla_eu"]
    assert len(eu.arcade_tracks) == 21
    assert eu.get_car_display_name("tyt1r") == "tyt1r"
    assert eu.get_event_label(5) == "Event #005"
    eu.cars["tyt1r"] = {"name": "Toyota Test Car"}
    assert eu.get_car_display_name("tyt1r") == "Toyota Test Car [tyt1r]"
