"""Tests for GT1 EDC, AppSettings, theme contrast, Qt ampersand escaping, and part groups."""

from __future__ import annotations

import random
import re
from pathlib import Path

from turismo_editor.core.settings import AppSettings, load_settings, save_settings
from turismo_editor.games.gt1.checksum import compute_gt1_edc
from turismo_editor.games.gt2.models import PURCHASED_PART_BITS
from turismo_editor.ui.garage_tab import _ADVANCED_PART_KEYS, PURCHASED_PART_GROUPS
from turismo_editor.ui.theme import GT2_DARK, GT2_LIGHT, build_stylesheet


def _reference_bit_by_bit_edc(data: bytes) -> int:
    s = 0xAAAA
    crc = 0x3770
    for b in data:
        s = (s + b) & 0xFFFF
        s = (s ^ (b << 8)) & 0xFFFF
        cur = b
        for _ in range(8):
            crc <<= 1
            if crc & 0x10000:
                crc ^= 0x11021
            crc |= (cur >> 7) & 1
            cur = (cur << 1) & 0xFF
    return (crc & 0xFFFF) | ((s & 0xFFFF) << 16)


def _contrast_ratio(fg: str, bg: str) -> float:
    def lum(hx: str) -> float:
        hx = hx.lstrip("#")
        vals = [int(hx[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
        vals = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    hi, lo = sorted((lum(fg), lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_gt1_table_edc_matches_reference_bitwise() -> None:
    rng = random.Random(2026)
    samples = [
        b"",
        b"\x00" * 64,
        b"\xFF" * 64,
        bytes(range(256)),
        rng.randbytes(4096),
    ]
    for buf in samples:
        assert compute_gt1_edc(buf) == _reference_bit_by_bit_edc(buf)


def test_app_settings_persistence_and_recent_dedupe(tmp_path: Path) -> None:
    cfg = tmp_path / "settings.json"
    f1 = tmp_path / "a.mcr"
    f2 = tmp_path / "b.gme"
    f1.write_bytes(b"1")
    f2.write_bytes(b"2")

    s = AppSettings(theme="light", auto_backup=False)
    s.add_recent_file(f1)
    s.add_recent_file(f2)
    s.add_recent_file(f1)
    save_settings(s, cfg)

    loaded = load_settings(cfg)
    assert loaded.theme == "light"
    assert loaded.auto_backup is False
    assert [p.name for p in loaded.existing_recent_files()] == ["a.mcr", "b.gme"]


def test_gt2_pause_menu_stylesheets_and_wcag_aa_contrast() -> None:
    dark = build_stylesheet(GT2_DARK)
    light = build_stylesheet(GT2_LIGHT)
    assert "#D41628" in dark and "#101216" in dark and "#777EA4" in dark
    assert "#C41425" in light and "#F2F3F6" in light and "#454E73" in light
    assert "#E11D48" not in dark and "#E11D48" not in light

    for palette in (GT2_DARK, GT2_LIGHT):
        pairs = [
            ("text_primary/bg_root", palette.text_primary, palette.bg_root),
            ("text_primary/bg_surface", palette.text_primary, palette.bg_surface),
            ("text_secondary/bg_surface", palette.text_secondary, palette.bg_surface),
            ("text_muted/bg_root", palette.text_muted, palette.bg_root),
            ("text_muted/bg_surface", palette.text_muted, palette.bg_surface),
            ("text_muted/bg_sidebar", palette.text_muted, palette.bg_sidebar),
            ("accent_blue/bg_sidebar", palette.accent_blue, palette.bg_sidebar),
            ("amber/bg_surface", palette.amber, palette.bg_surface),
            ("amber/bg_sidebar", palette.amber, palette.bg_sidebar),
            ("white/accent", "#FFFFFF", palette.accent),
            ("pill_ok", palette.pill_ok_fg, palette.pill_ok_bg),
            ("pill_warn", palette.pill_warn_fg, palette.pill_warn_bg),
            ("pill_error", palette.pill_error_fg, palette.pill_error_bg),
            ("pill_info", palette.pill_info_fg, palette.pill_info_bg),
            ("medal_gold", palette.medal_gold_fg, palette.medal_gold_bg),
            ("medal_silver", palette.medal_silver_fg, palette.medal_silver_bg),
            ("medal_bronze", palette.medal_bronze_fg, palette.medal_bronze_bg),
            ("medal_kids", palette.medal_kids_fg, palette.medal_kids_bg),
            ("event_none", palette.event_none_fg, palette.event_none_bg),
        ]
        for label, fg, bg in pairs:
            ratio = _contrast_ratio(fg, bg)
            assert ratio >= 4.5, f"{palette.display_name} {label} failed WCAG AA: {ratio:.2f}:1"


def test_ui_language_and_qt_ampersand_escaping() -> None:
    lic_src = Path("src/turismo_editor/ui/licenses_tab.py").read_text(encoding="utf-8")
    assert "#CBD5E1" not in lic_src

    for rel in (
        "src/turismo_editor/ui/gt1_editor.py",
        "src/turismo_editor/ui/hybrid_studio_dialog.py",
    ):
        txt = Path(rel).read_text(encoding="utf-8")
        for match in re.findall(r'(?:QGroupBox|QCheckBox|addTab)\((?:[^"]*)"([^"]+)"', txt):
            assert not re.search(r"(?<!&)&(?!&)", match), f"Unescaped '&' in {rel}: {match}"

    main_src = Path("src/turismo_editor/ui/main_window.py").read_text(encoding="utf-8")
    assert "Re-signed" in main_src and "Cannot Be Resigned" not in main_src
    assert "\n        assert " not in main_src and "\n            assert " not in main_src


def test_version_alignment_pep440_and_display() -> None:
    import turismo_editor

    pyproject = Path("pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "0.1.0a1"' in pyproject
    assert turismo_editor.__version__ == "0.1.0-alpha"


def test_purchased_part_groups_cover_all_50_bits_once() -> None:
    expected = [name for name, _, _ in PURCHASED_PART_BITS]
    grouped: list[str] = []
    for _, keys in PURCHASED_PART_GROUPS:
        grouped.extend(keys)
    all_assigned = grouped + list(_ADVANCED_PART_KEYS)
    assert len(all_assigned) == len(set(all_assigned)), "Duplicate part key in Tune Shop groups"
    assert set(all_assigned) == set(expected), (
        f"Missing: {set(expected) - set(all_assigned)}, Extra: {set(all_assigned) - set(expected)}"
    )
    assert "unused" not in grouped and "unused" in _ADVANCED_PART_KEYS


def test_theme_emblem_and_icon_caches() -> None:
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from turismo_editor.ui.theme import (
        _draw_app_emblem_cached,
        _render_icon_pixmap,
        draw_app_emblem,
        make_icon,
    )

    _ = QApplication.instance() or QApplication([])
    _draw_app_emblem_cached.cache_clear()
    _render_icon_pixmap.cache_clear()

    draw_app_emblem(32, dpr=2.0)
    draw_app_emblem(32, dpr=2.0)
    emblem_info = _draw_app_emblem_cached.cache_info()
    assert emblem_info.hits == 1 and emblem_info.misses == 1

    make_icon("garage", "#F7F8FA", 18)
    make_icon("garage", "#F7F8FA", 18)
    icon_info = _render_icon_pixmap.cache_info()
    assert icon_info.hits >= 2 and icon_info.misses >= 1
