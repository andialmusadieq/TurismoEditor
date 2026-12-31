"""Modern Overview & Career dashboard tab with KPI StatCards and slim completion bars."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.core.i18n import tr
from turismo_editor.games.base import DetectedSave
from turismo_editor.games.gt2.models import (
    ARCADE_TRACK_COUNT,
    EVENT_COUNT,
    MAX_GARAGE_CARS,
    Language,
    LicenseTestResult,
    SaveData,
)
from turismo_editor.ui.widgets import StatCard

LANGUAGE_OPTIONS: list[tuple[str, int]] = [
    ("Japanese (JA)", Language.JAPANESE),
    ("English (US)", Language.EN_US),
    ("English (UK)", Language.EN_GB),
    ("French (FR)", Language.FRENCH),
    ("German (DE)", Language.GERMAN),
    ("Italian (IT)", Language.ITALIAN),
    ("Spanish (ES)", Language.SPANISH),
]


def _u32_spin() -> QSpinBox:
    spin = QSpinBox()
    spin.setRange(0, 2_147_483_647)
    spin.setGroupSeparatorShown(True)
    return spin


class CareerTab(QWidget):
    """GT2 Overview KPI dashboard + career, credits, player name, and stats editor."""

    def __init__(self, on_dirty: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_dirty = on_dirty
        self._loading = False
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        host.setObjectName("scrollHost")
        root = QVBoxLayout(host)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(12)

        # KPI Stat Cards row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.card_credits = StatCard("Credits", "-", "GT2 wallet balance", "accent")
        self.card_day = StatCard("In-Game Day", "-", "Simulation calendar", "blue")
        self.card_garage = StatCard("Garage", "-", "of 100 max slots", "amber")
        self.card_golds = StatCard("License Golds", "-", "of 60 tests", "gold")
        self.card_winrate = StatCard("Win Rate", "-", "Races won / entered", "orange")
        for c in (self.card_credits, self.card_day, self.card_garage, self.card_golds, self.card_winrate):
            kpi_row.addWidget(c, 1)
        root.addLayout(kpi_row)

        # Slim completion progress card
        self._dash_group = QGroupBox("Completion Progress")
        dash_group = self._dash_group
        dash_form = QFormLayout(dash_group)
        dash_form.setVerticalSpacing(8)
        self.events_bar = QProgressBar()
        self.events_bar.setRange(0, EVENT_COUNT)
        self.events_bar.setFormat("%v / %m events won (1st)")
        self.licenses_bar = QProgressBar()
        self.licenses_bar.setRange(0, 60)
        self.licenses_bar.setFormat("%v / %m passed")
        self.arcade_bar = QProgressBar()
        self.arcade_bar.setRange(0, ARCADE_TRACK_COUNT)
        self.arcade_bar.setFormat("%v / %m cleared")
        self.garage_bar = QProgressBar()
        self.garage_bar.setRange(0, MAX_GARAGE_CARS)
        self.garage_bar.setFormat("%v / %m cars")
        dash_form.addRow("GT Events:", self.events_bar)
        dash_form.addRow("Licenses:", self.licenses_bar)
        dash_form.addRow("Arcade Tracks:", self.arcade_bar)
        dash_form.addRow("Garage Slots:", self.garage_bar)
        root.addWidget(dash_group)

        columns = QHBoxLayout()
        columns.setSpacing(12)

        # General profile
        self._profile_group = QGroupBox("Player && Economy")
        profile_group = self._profile_group
        profile_form = QFormLayout(profile_group)
        self.language_combo = QComboBox()
        for label, value in LANGUAGE_OPTIONS:
            self.language_combo.addItem(label, int(value))
        self.player_name_edit = QLineEdit()
        self.player_name_edit.setMaxLength(12)
        self.money_spin = _u32_spin()
        max_money_btn = QPushButton("9.99M")
        max_money_btn.clicked.connect(lambda: self.money_spin.setValue(9_999_999))
        money_row = QHBoxLayout()
        money_row.addWidget(self.money_spin, 1)
        money_row.addWidget(max_money_btn)

        self.current_car_spin = QSpinBox()
        self.current_car_spin.setRange(-1, 99)
        self.ending_movie_check = QCheckBox("Ending Movie Unlocked")

        profile_form.addRow("Language:", self.language_combo)
        profile_form.addRow("Player Name:", self.player_name_edit)
        profile_form.addRow("Credits (Cr):", money_row)
        profile_form.addRow("Current Car Idx:", self.current_car_spin)
        profile_form.addRow("", self.ending_movie_check)
        columns.addWidget(profile_group, 1)

        # Career stats
        self._stats_group = QGroupBox("Career Statistics")
        stats_group = self._stats_group
        stats_form = QFormLayout(stats_group)
        self.day_spin = _u32_spin()
        self.races_spin = _u32_spin()
        self.wins_spin = _u32_spin()
        self.sum_best_spin = _u32_spin()
        self.sum_rank_spin = _u32_spin()
        self.winnings_spin = _u32_spin()

        stats_form.addRow("In-Game Day:", self.day_spin)
        stats_form.addRow("Total Races:", self.races_spin)
        stats_form.addRow("Total Wins:", self.wins_spin)
        stats_form.addRow("Sum Best Ranks:", self.sum_best_spin)
        stats_form.addRow("Sum Actual Ranks:", self.sum_rank_spin)
        stats_form.addRow("Total Winnings:", self.winnings_spin)
        columns.addWidget(stats_group, 1)
        root.addLayout(columns)

        # Compact slot metadata footer card
        self._meta_group = QGroupBox("Save Slot Technical Info")
        meta_group = self._meta_group
        meta_row = QHBoxLayout(meta_group)
        self.meta_format_label = QLabel("-")
        self.meta_serial_label = QLabel("-")
        self.meta_blocks_label = QLabel("-")
        self.meta_crc_label = QLabel("-")
        for title, lbl in (
            ("Container:", self.meta_format_label),
            ("Serial:", self.meta_serial_label),
            ("Blocks:", self.meta_blocks_label),
            ("CRC-32:", self.meta_crc_label),
        ):
            t_lbl = QLabel(title)
            t_lbl.setObjectName("mutedLabel")
            lbl.setObjectName("monoValue")
            meta_row.addWidget(t_lbl)
            meta_row.addWidget(lbl)
            meta_row.addSpacing(16)
        meta_row.addStretch(1)
        root.addWidget(meta_group)
        root.addStretch(1)

        scroll.setWidget(host)
        outer.addWidget(scroll)

        # Connect dirty signals
        self.language_combo.currentIndexChanged.connect(self._emit_dirty)
        self.player_name_edit.textChanged.connect(self._emit_dirty)
        self.ending_movie_check.toggled.connect(self._emit_dirty)
        for spin in (
            self.money_spin,
            self.current_car_spin,
            self.day_spin,
            self.races_spin,
            self.wins_spin,
            self.sum_best_spin,
            self.sum_rank_spin,
            self.winnings_spin,
        ):
            spin.valueChanged.connect(self._on_stat_spin_changed)

    def _emit_dirty(self) -> None:
        if not self._loading:
            self._on_dirty()

    def set_theme(self, theme: str) -> None:
        for card in (self.card_credits, self.card_day, self.card_garage, self.card_golds, self.card_winrate):
            card.set_theme(theme)

    def set_language(self, lang: str) -> None:
        self._dash_group.setTitle(tr("grp_completion", lang))
        self._profile_group.setTitle(tr("grp_player_econ", lang))
        self._stats_group.setTitle(tr("grp_career_stats", lang))
        self._meta_group.setTitle(tr("grp_slot_info", lang))

    def _on_stat_spin_changed(self) -> None:
        if not self._loading:
            self.card_credits.set_value(f"{self.money_spin.value():,}")
            self.card_day.set_value(f"{self.day_spin.value():,}")
            races = self.races_spin.value()
            wins = self.wins_spin.value()
            pct = f"{(100.0 * wins / races):.1f}%" if races > 0 else "—"
            self.card_winrate.set_value(pct, f"{wins:,} / {races:,} races")
            self._on_dirty()

    def refresh_dashboard(self, save: SaveData) -> None:
        events_won = sum(1 for r in save.event_results[:EVENT_COUNT] if r == 1)
        lic_passed = sum(
            1
            for tests in save.licenses.values()
            for t in tests
            if int(t.best_result) >= int(LicenseTestResult.BRONZE)
        )
        lic_gold = sum(
            1
            for tests in save.licenses.values()
            for t in tests
            if int(t.best_result) == int(LicenseTestResult.GOLD)
        )
        arcade_cleared = sum(1 for r in save.arcade_results[:ARCADE_TRACK_COUNT] if r > 0)

        self.events_bar.setValue(events_won)
        self.licenses_bar.setValue(lic_passed)
        self.arcade_bar.setValue(arcade_cleared)
        self.garage_bar.setValue(len(save.cars))

        self.card_credits.set_value(f"{save.money:,}")
        self.card_day.set_value(f"{save.stats.day:,}")
        self.card_garage.set_value(f"{len(save.cars)} / {MAX_GARAGE_CARS}")
        self.card_golds.set_value(f"{lic_gold} / 60", f"{lic_passed} tests passed")
        pct = f"{(100.0 * save.stats.total_wins / save.stats.total_races):.1f}%" if save.stats.total_races > 0 else "—"
        self.card_winrate.set_value(pct, f"{save.stats.total_wins:,} / {save.stats.total_races:,} races")

    def load(self, save: SaveData, container_format: str, detected: DetectedSave) -> None:
        self._loading = True
        try:
            self.meta_format_label.setText(container_format)
            self.meta_serial_label.setText(f"{detected.entry.serial} [{detected.region}]")
            blocks = ",".join(str(b) for b in detected.entry.block_indices) or "single slot"
            self.meta_blocks_label.setText(blocks)
            if detected.stored_crc32 is not None:
                status = "OK" if detected.checksum_valid else "MISMATCH"
                self.meta_crc_label.setText(f"0x{detected.stored_crc32:08X} ({status})")
            else:
                self.meta_crc_label.setText("N/A")

            lang_idx = self.language_combo.findData(int(save.language))
            self.language_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 1)
            self.player_name_edit.setText(save.player_name)
            self.money_spin.setValue(min(save.money, self.money_spin.maximum()))
            self.current_car_spin.setValue(save.current_car)
            self.ending_movie_check.setChecked(save.ending_movie_unlocked)

            self.day_spin.setValue(min(save.stats.day, self.day_spin.maximum()))
            self.races_spin.setValue(min(save.stats.total_races, self.races_spin.maximum()))
            self.wins_spin.setValue(min(save.stats.total_wins, self.wins_spin.maximum()))
            self.sum_best_spin.setValue(min(save.stats.sum_best_rankings, self.sum_best_spin.maximum()))
            self.sum_rank_spin.setValue(min(save.stats.sum_rankings, self.sum_rank_spin.maximum()))
            self.winnings_spin.setValue(min(save.stats.total_winnings, self.winnings_spin.maximum()))
            self.refresh_dashboard(save)
        finally:
            self._loading = False

    def apply_to(self, save: SaveData) -> None:
        save.language = int(self.language_combo.currentData())
        save.player_name = self.player_name_edit.text()
        save.money = self.money_spin.value()
        save.current_car = self.current_car_spin.value()
        save.ending_movie_unlocked = self.ending_movie_check.isChecked()
        save.stats.day = self.day_spin.value()
        save.stats.total_races = self.races_spin.value()
        save.stats.total_wins = self.wins_spin.value()
        save.stats.sum_best_rankings = self.sum_best_spin.value()
        save.stats.sum_rankings = self.sum_rank_spin.value()
        save.stats.total_winnings = self.winnings_spin.value()
