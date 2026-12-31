"""GT2 Game Settings (Global, Arcade, 2P) and Machine Test Records viewer/guard tab."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.core.i18n import tr
from turismo_editor.games.gt2.models import MachineTestRecordList, SaveData
from turismo_editor.games.gt2.profiles import SaveProfile


def _spin(low: int, high: int) -> QSpinBox:
    box = QSpinBox()
    box.setRange(low, high)
    return box


class SettingsTab(QWidget):
    """Edit Global, Arcade, and 2-Player settings plus inspect/reset Machine Test leaderboards."""

    def __init__(self, on_dirty: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_dirty = on_dirty
        self._loading = False
        self._profile: SaveProfile | None = None
        self._last_save: SaveData | None = None
        self._mt_edited: set[str] = set()
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        top = QHBoxLayout()

        # Global Settings
        self._global_group = QGroupBox("Global Settings")
        g_form = QFormLayout(self._global_group)
        self.replay_info_spin = _spin(0, 255)
        self.camera_pos_spin = _spin(0, 255)
        self.chase_view_spin = _spin(0, 255)
        self.course_map_check = QCheckBox("Show Course Map")
        self.view_angle_spin = _spin(0, 255)
        self.music_vol_spin = _spin(0, 255)
        self.sfx_vol_spin = _spin(0, 255)
        g_form.addRow("Replay Info Mode:", self.replay_info_spin)
        g_form.addRow("Camera Position:", self.camera_pos_spin)
        g_form.addRow("Chase View:", self.chase_view_spin)
        g_form.addRow("", self.course_map_check)
        g_form.addRow("View Angle:", self.view_angle_spin)
        g_form.addRow("Music Volume:", self.music_vol_spin)
        g_form.addRow("SFX Volume:", self.sfx_vol_spin)
        top.addWidget(self._global_group, 1)

        # Arcade + 2P Settings
        right_col = QVBoxLayout()
        self._arc_group = QGroupBox("Arcade Mode Settings")
        a_form = QFormLayout(self._arc_group)
        self.arc_damage_check = QCheckBox("Damage Enabled")
        self.arc_laps_spin = _spin(0, 255)
        a_form.addRow("", self.arc_damage_check)
        a_form.addRow("Laps:", self.arc_laps_spin)
        right_col.addWidget(self._arc_group)

        self._p2_group = QGroupBox("2-Player Settings")
        p_form = QFormLayout(self._p2_group)
        self.p2_tire_damage_spin = _spin(0, 255)
        self.p2_damage_check = QCheckBox("Damage Enabled")
        self.p2_laps_spin = _spin(0, 255)
        self.p2_handicap_spin = _spin(-128, 127)
        self.p2_boost_spin = _spin(0, 255)
        p_form.addRow("Tire Damage:", self.p2_tire_damage_spin)
        p_form.addRow("", self.p2_damage_check)
        p_form.addRow("Laps:", self.p2_laps_spin)
        p_form.addRow("Handicap:", self.p2_handicap_spin)
        p_form.addRow("Boost:", self.p2_boost_spin)
        right_col.addWidget(self._p2_group)
        top.addLayout(right_col, 1)
        root.addLayout(top)

        # Machine Test Leaderboards + read-only record viewer
        self._mt_group = QGroupBox("Machine Test Leaderboards (US v1.0/v1.1 Garage Bug Guard)")
        mt_layout = QVBoxLayout(self._mt_group)
        self._mt_note = QLabel(
            "Saving after reaching 8+ Machine Test entries can trigger the GT2 v1.0/v1.1 "
            "Garage Bug. Raw record bytes are preserved unless you reset counts below."
        )
        self._mt_note.setObjectName("secondaryLabel")
        self._mt_note.setWordWrap(True)
        mt_layout.addWidget(self._mt_note)

        mt_form = QHBoxLayout()
        self.mt_400_spin = _spin(0, 999)
        self.mt_1000_spin = _spin(0, 999)
        self.mt_max_spin = _spin(0, 999)
        for label, sp in (
            ("400m:", self.mt_400_spin),
            ("1000m:", self.mt_1000_spin),
            ("Max Speed:", self.mt_max_spin),
        ):
            mt_form.addWidget(QLabel(label))
            mt_form.addWidget(sp)
        self._reset_mt_btn = QPushButton("Reset All Machine Test Counts to 0")
        self._reset_mt_btn.clicked.connect(self._reset_machine_tests)
        mt_form.addWidget(self._reset_mt_btn)
        mt_form.addStretch(1)
        mt_layout.addLayout(mt_form)

        # Read-only leaderboard table viewer
        self._mt_tabs = QTabWidget()
        self._mt_tables: dict[str, QTableWidget] = {}
        for key, title in (("400m", "400m"), ("1000m", "1000m"), ("max", "Max Speed")):
            tbl = QTableWidget(0, 4)
            tbl.setHorizontalHeaderLabels(["#", "Value (Raw)", "Car", "Driver Name"])
            tbl.verticalHeader().setVisible(False)
            tbl.verticalHeader().setDefaultSectionSize(26)
            tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
            tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
            tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
            tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
            tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            self._mt_tables[key] = tbl
            self._mt_tabs.addTab(tbl, title)
        mt_layout.addWidget(self._mt_tabs, 1)

        root.addWidget(self._mt_group, 1)

        for spin in (
            self.replay_info_spin,
            self.camera_pos_spin,
            self.chase_view_spin,
            self.view_angle_spin,
            self.music_vol_spin,
            self.sfx_vol_spin,
            self.arc_laps_spin,
            self.p2_tire_damage_spin,
            self.p2_laps_spin,
            self.p2_handicap_spin,
            self.p2_boost_spin,
            self.mt_400_spin,
            self.mt_1000_spin,
            self.mt_max_spin,
        ):
            spin.valueChanged.connect(self._emit_dirty)
        self.mt_400_spin.valueChanged.connect(lambda _v: self._mark_mt_edited("400m"))
        self.mt_1000_spin.valueChanged.connect(lambda _v: self._mark_mt_edited("1000m"))
        self.mt_max_spin.valueChanged.connect(lambda _v: self._mark_mt_edited("max"))
        for cb in (self.course_map_check, self.arc_damage_check, self.p2_damage_check):
            cb.toggled.connect(self._emit_dirty)

    def set_language(self, lang: str) -> None:
        self._global_group.setTitle(tr("set_global", lang))
        self._arc_group.setTitle(tr("set_arcade", lang))
        self._p2_group.setTitle(tr("set_2p", lang))
        self._mt_group.setTitle(tr("set_mt", lang))
        self._reset_mt_btn.setText(tr("set_mt_reset", lang))
        self._mt_note.setText(tr("set_mt_note", lang))

    def update_profile(self, profile: SaveProfile) -> None:
        self._profile = profile
        if self._last_save is not None:
            self._populate_mt_tables(self._last_save)

    def _emit_dirty(self) -> None:
        if not self._loading:
            self._on_dirty()

    def _mark_mt_edited(self, key: str) -> None:
        if not self._loading:
            self._mt_edited.add(key)

    def _reset_machine_tests(self) -> None:
        self._loading = True
        try:
            self.mt_400_spin.setValue(0)
            self.mt_1000_spin.setValue(0)
            self.mt_max_spin.setValue(0)
        finally:
            self._loading = False
        self._mt_edited.update(("400m", "1000m", "max"))
        self._on_dirty()

    def _populate_one_table(self, key: str, rec_list: MachineTestRecordList) -> None:
        tbl = self._mt_tables[key]
        tbl.setRowCount(len(rec_list.records))
        for i, rec in enumerate(rec_list.records):
            car_txt = (
                self._profile.get_car_display_name(rec.car_id)
                if (self._profile and rec.car_id)
                else (rec.car_id or "—")
            )
            tbl.setItem(i, 0, QTableWidgetItem(f"{i + 1}"))
            tbl.setItem(i, 1, QTableWidgetItem(f"{rec.value:,}"))
            tbl.setItem(i, 2, QTableWidgetItem(car_txt))
            tbl.setItem(i, 3, QTableWidgetItem(rec.name or "—"))

    def _populate_mt_tables(self, save: SaveData) -> None:
        self._populate_one_table("400m", save.machine_test_400m)
        self._populate_one_table("1000m", save.machine_test_1000m)
        self._populate_one_table("max", save.machine_test_max_speed)

    def load(self, save: SaveData, profile: SaveProfile | None = None) -> None:
        self._loading = True
        self._last_save = save
        self._mt_edited.clear()
        if profile is not None:
            self._profile = profile
        try:
            g = save.global_settings
            self.replay_info_spin.setValue(g.replay_info)
            self.camera_pos_spin.setValue(g.camera_position)
            self.chase_view_spin.setValue(g.chase_view)
            self.course_map_check.setChecked(g.course_map)
            self.view_angle_spin.setValue(g.view_angle)
            self.music_vol_spin.setValue(g.music_volume)
            self.sfx_vol_spin.setValue(g.sfx_volume)

            self.arc_damage_check.setChecked(save.arcade_settings.damage_enabled)
            self.arc_laps_spin.setValue(save.arcade_settings.laps)

            p2 = save.two_player_settings
            self.p2_tire_damage_spin.setValue(p2.tire_damage)
            self.p2_damage_check.setChecked(p2.damage_enabled)
            self.p2_laps_spin.setValue(p2.laps)
            self.p2_handicap_spin.setValue(p2.handicap)
            self.p2_boost_spin.setValue(p2.boost)

            self.mt_400_spin.setValue(min(save.machine_test_400m.record_count, 999))
            self.mt_1000_spin.setValue(min(save.machine_test_1000m.record_count, 999))
            self.mt_max_spin.setValue(min(save.machine_test_max_speed.record_count, 999))
            self._populate_mt_tables(save)
        finally:
            self._loading = False

    def apply_to(self, save: SaveData) -> None:
        g = save.global_settings
        g.replay_info = self.replay_info_spin.value()
        g.camera_position = self.camera_pos_spin.value()
        g.chase_view = self.chase_view_spin.value()
        g.course_map = self.course_map_check.isChecked()
        g.view_angle = self.view_angle_spin.value()
        g.music_volume = self.music_vol_spin.value()
        g.sfx_volume = self.sfx_vol_spin.value()

        save.arcade_settings.damage_enabled = self.arc_damage_check.isChecked()
        save.arcade_settings.laps = self.arc_laps_spin.value()

        p2 = save.two_player_settings
        p2.tire_damage = self.p2_tire_damage_spin.value()
        p2.damage_enabled = self.p2_damage_check.isChecked()
        p2.laps = self.p2_laps_spin.value()
        p2.handicap = self.p2_handicap_spin.value()
        p2.boost = self.p2_boost_spin.value()

        if "400m" in self._mt_edited:
            save.machine_test_400m.record_count = self.mt_400_spin.value()
        if "1000m" in self._mt_edited:
            save.machine_test_1000m.record_count = self.mt_1000_spin.value()
        if "max" in self._mt_edited:
            save.machine_test_max_speed.record_count = self.mt_max_spin.value()
