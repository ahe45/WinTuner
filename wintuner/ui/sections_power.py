from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox, QLabel

from wintuner.ui.widgets import PositionedComboBox


def create_power_mode_section(window) -> QGroupBox:
    power_mode_box = QGroupBox("배터리 성능 모드 설정", window)
    window.power_mode_box = power_mode_box

    power_mode_layout = QGridLayout(power_mode_box)
    power_mode_layout.setContentsMargins(10, 8, 10, 10)
    power_mode_layout.setHorizontalSpacing(8)
    power_mode_layout.setVerticalSpacing(window.SECTION_ITEM_SPACING)
    power_mode_layout.setColumnStretch(1, 1)

    window.chk_power_mode = QCheckBox("전원 모드 적용", power_mode_box)
    window.chk_power_mode.setChecked(True)
    window.chk_power_mode.stateChanged.connect(window._on_toggle_power_mode)
    power_mode_layout.addWidget(window.chk_power_mode, 0, 0, 1, 2)

    window.lbl_power_ac = QLabel("전원 사용 시", power_mode_box)
    window.cmb_power_ac = PositionedComboBox(power_mode_box)
    window._populate_power_mode_combo(window.cmb_power_ac, "performance")
    window.cmb_power_ac.currentIndexChanged.connect(window._on_change_power_mode)
    window.lbl_power_dc = QLabel("배터리 사용 시", power_mode_box)
    window.cmb_power_dc = PositionedComboBox(power_mode_box)
    window._populate_power_mode_combo(window.cmb_power_dc, "efficiency")
    window.cmb_power_dc.currentIndexChanged.connect(window._on_change_power_mode)

    power_mode_layout.addWidget(window.lbl_power_ac, 1, 0)
    power_mode_layout.addWidget(window.cmb_power_ac, 1, 1)
    power_mode_layout.addWidget(window.lbl_power_dc, 2, 0)
    power_mode_layout.addWidget(window.cmb_power_dc, 2, 1)
    return power_mode_box
