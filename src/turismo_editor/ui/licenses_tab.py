"""Modern GT2 Licenses editor tab with one-click metallic Gold/Silver/Bronze medal pills."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from turismo_editor.core.i18n import tr
from turismo_editor.games.gt2.models import (
    TESTS_PER_LICENSE,
    LicenseTestResult,
    SaveData,
)
from turismo_editor.games.gt2.profiles import SaveProfile

DISPLAY_LICENSE_ORDER = ("B", "A", "IC", "IB", "IA", "S")
MEDAL_BUTTONS: tuple[tuple[str, str, int], ...] = (
    ("—", "none", int(LicenseTestResult.NONE)),
    ("K", "kids", int(LicenseTestResult.KIDS_PRIZE)),
    ("B", "bronze", int(LicenseTestResult.BRONZE)),
    ("S", "silver", int(LicenseTestResult.SILVER)),
    ("G", "gold", int(LicenseTestResult.GOLD)),
)


class MedalPicker(QWidget):
    """Compact row of clickable segmented medal buttons."""

    def __init__(
        self,
        options: tuple[tuple[str, str, int], ...],
        on_change: Callable[[int], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._value = 0
        self._on_change = on_change
        self._buttons: dict[int, QPushButton] = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)
        for text, medal_key, val in options:
            btn = QPushButton(text)
            btn.setObjectName("medalBtn")
            btn.setProperty("medal", medal_key)
            btn.setProperty("active", "false")
            btn.setToolTip(medal_key.title())
            btn.clicked.connect(lambda _=False, v=val: self._picked(v))
            lay.addWidget(btn)
            self._buttons[val] = btn
        self.set_value(0)

    def value(self) -> int:
        return self._value

    def set_value(self, val: int) -> None:
        self._value = val
        for v, btn in self._buttons.items():
            active = "true" if v == val else "false"
            if btn.property("active") != active:
                btn.setProperty("active", active)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

    def _picked(self, val: int) -> None:
        if val != self._value:
            self.set_value(val)
            self._on_change(val)


class LicensesTab(QWidget):
    """Edit best medal result across all 60 GT2 license tests with 1-click pills."""

    def __init__(self, on_dirty: Callable[[], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_dirty = on_dirty
        self._loading = False
        self._pickers: dict[str, list[MedalPicker]] = {}
        self._labels: dict[str, list[QLabel]] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        top_row = QHBoxLayout()
        self._all_gold_btn = QPushButton("Set All 60 Tests Gold")
        self._all_gold_btn.setObjectName("primaryBtn")
        self._all_clear_btn = QPushButton("Clear All Licenses")
        self._all_gold_btn.clicked.connect(lambda: self._fill_all(int(LicenseTestResult.GOLD)))
        self._all_clear_btn.clicked.connect(lambda: self._fill_all(int(LicenseTestResult.NONE)))
        self._hint = QLabel("Click:  — None   K Kids   B Bronze   S Silver   G Gold")
        self._hint.setObjectName("mutedLabel")
        top_row.addWidget(self._all_gold_btn)
        top_row.addWidget(self._all_clear_btn)
        top_row.addSpacing(12)
        top_row.addWidget(self._hint)
        top_row.addStretch(1)
        root.addLayout(top_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        host.setObjectName("scrollHost")
        grid = QGridLayout(host)
        grid.setSpacing(12)

        self._lic_gold_btns: list[QPushButton] = []
        for idx, lic in enumerate(DISPLAY_LICENSE_ORDER):
            group = QGroupBox(f"{lic} License")
            g_layout = QVBoxLayout(group)
            btn_row = QHBoxLayout()
            lic_gold = QPushButton("All Gold")
            self._lic_gold_btns.append(lic_gold)
            lic_gold.clicked.connect(
                lambda _=False, name=lic: self._fill_license(name, int(LicenseTestResult.GOLD))
            )
            btn_row.addWidget(lic_gold)
            btn_row.addStretch(1)
            g_layout.addLayout(btn_row)

            self._pickers[lic] = []
            self._labels[lic] = []
            test_grid = QGridLayout()
            test_grid.setVerticalSpacing(5)
            test_grid.setHorizontalSpacing(10)
            for t_idx in range(TESTS_PER_LICENSE):
                lbl = QLabel(f"{lic}-{t_idx + 1}")
                lbl.setObjectName("licenseTestLabel")
                picker = MedalPicker(MEDAL_BUTTONS, self._on_medal_changed)
                test_grid.addWidget(lbl, t_idx, 0)
                test_grid.addWidget(picker, t_idx, 1)
                self._labels[lic].append(lbl)
                self._pickers[lic].append(picker)

            g_layout.addLayout(test_grid)
            grid.addWidget(group, idx // 2, idx % 2)

        scroll.setWidget(host)
        root.addWidget(scroll, 1)

    def set_language(self, lang: str) -> None:
        self._all_gold_btn.setText(tr("lic_all_gold", lang))
        self._all_clear_btn.setText(tr("lic_clear_all", lang))
        self._hint.setText(tr("lic_hint", lang))
        for b in self._lic_gold_btns:
            b.setText(tr("lic_group_all_gold", lang))

    def _on_medal_changed(self, _val: int) -> None:
        if not self._loading:
            self._on_dirty()

    def _fill_license(self, lic: str, result: int) -> None:
        self._loading = True
        try:
            for picker in self._pickers[lic]:
                picker.set_value(result)
        finally:
            self._loading = False
        self._on_dirty()

    def _fill_all(self, result: int) -> None:
        self._loading = True
        try:
            for pickers in self._pickers.values():
                for picker in pickers:
                    picker.set_value(result)
        finally:
            self._loading = False
        self._on_dirty()

    def update_profile(self, profile: SaveProfile) -> None:
        for lic in DISPLAY_LICENSE_ORDER:
            for t_idx, lbl in enumerate(self._labels[lic]):
                lbl.setText(profile.get_license_test_label(lic, t_idx))

    def load(self, save: SaveData, profile: SaveProfile | None) -> None:
        self._loading = True
        try:
            for lic in DISPLAY_LICENSE_ORDER:
                tests = save.licenses.get(lic, [])
                for t_idx, picker in enumerate(self._pickers[lic]):
                    val = int(tests[t_idx].best_result) if t_idx < len(tests) else 0
                    picker.set_value(val)
            if profile is not None:
                self.update_profile(profile)
        finally:
            self._loading = False

    def apply_to(self, save: SaveData) -> None:
        for lic in DISPLAY_LICENSE_ORDER:
            tests = save.licenses.get(lic, [])
            for t_idx, picker in enumerate(self._pickers[lic]):
                if t_idx < len(tests):
                    tests[t_idx].best_result = picker.value()
