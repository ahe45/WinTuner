from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from wintuner import core
from wintuner.ui.widgets import IPInput, PositionedComboBox


def create_network_section(window, height: int) -> QGroupBox:
    net_box = QGroupBox("네트워크 설정", window)
    window.net_box = net_box
    net_box.setFixedHeight(height)
    net_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    net_layout = QVBoxLayout(net_box)
    net_layout.setSpacing(6)

    header_row = QHBoxLayout()
    window.chk_eth = QCheckBox("네트워크 어댑터 설정", net_box)
    window.chk_eth.setChecked(True)
    window.chk_eth.stateChanged.connect(window._on_toggle_eth)
    header_row.addWidget(window.chk_eth)
    header_row.addStretch(1)
    net_layout.addLayout(header_row)

    ip_mode_row = QHBoxLayout()
    window.rb_ip_static = QRadioButton("수동 IP 설정", net_box)
    window.rb_ip_dhcp = QRadioButton("자동 IP 설정", net_box)
    window.rb_ip_static.setChecked(True)
    window.rb_ip_static.toggled.connect(window._on_change_ip_mode)
    window.rb_ip_dhcp.toggled.connect(window._on_change_ip_mode)
    ip_mode_row.setSpacing(10)
    ip_mode_row.addWidget(window.rb_ip_static)
    ip_mode_row.addWidget(window.rb_ip_dhcp)
    ip_mode_row.addStretch(1)
    net_layout.addLayout(ip_mode_row)

    adapter_layout = QGridLayout()
    adapter_layout.setContentsMargins(0, 7, 0, 0)
    adapter_layout.setHorizontalSpacing(6)
    adapter_layout.setVerticalSpacing(window.SECTION_ITEM_SPACING)
    for row in range(6):
        adapter_layout.setRowMinimumHeight(row, 36)
    for column in range(5):
        adapter_layout.setColumnStretch(column, 0)

    window.lbl_adapter = QLabel("어댑터 선택", net_box)
    window.lbl_adapter.setMinimumWidth(82)
    adapter_layout.addWidget(window.lbl_adapter, 0, 0)
    window.cmb_adapter = PositionedComboBox(net_box)
    window.cmb_adapter.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    window.cmb_adapter.setFixedWidth(220)
    window.cmb_adapter.setFixedHeight(27)
    window.btn_adapter_refresh = QPushButton(net_box)
    window.btn_adapter_refresh.setObjectName("RefreshButton")
    window.btn_adapter_refresh.setToolTip("새로고침")
    window.btn_adapter_refresh.setAccessibleName("어댑터 목록 새로고침")
    window.btn_adapter_refresh.setIcon(QIcon(core.resource_path("wintuner/ui/assets/refresh_light.svg")))
    window.btn_adapter_refresh.setIconSize(QSize(15, 15))
    window.btn_adapter_refresh.setFixedSize(34, 30)
    window.btn_adapter_refresh.clicked.connect(window._refresh_adapters)
    adapter_picker = QWidget(net_box)
    adapter_picker_layout = QHBoxLayout(adapter_picker)
    adapter_picker_layout.setContentsMargins(0, 0, 0, 0)
    adapter_picker_layout.setSpacing(3)
    adapter_picker_layout.addWidget(window.cmb_adapter)
    adapter_picker_layout.addWidget(window.btn_adapter_refresh)
    adapter_picker_layout.addStretch(1)
    adapter_layout.addWidget(adapter_picker, 0, 1, 1, 4)

    window.lbl_ip = QLabel("IP Address", net_box)
    window.lbl_ip.setMinimumWidth(82)
    adapter_layout.addWidget(window.lbl_ip, 1, 0)
    window.ip_ip = IPInput(net_box)
    window.ip_ip.setFixedWidth(190)
    window.btn_ip_plus = QPushButton("+1", net_box)
    window.btn_ip_plus.setObjectName("StepPlusButton")
    window.btn_ip_minus = QPushButton("-1", net_box)
    window.btn_ip_minus.setObjectName("StepMinusButton")
    for btn in (window.btn_ip_plus, window.btn_ip_minus):
        btn.setFixedWidth(42)
        btn.setFixedHeight(26)
    window.btn_ip_plus.clicked.connect(lambda: window._bump_ip_last(window.ip_ip, 1))
    window.btn_ip_minus.clicked.connect(lambda: window._bump_ip_last(window.ip_ip, -1))
    adapter_layout.addWidget(window.ip_ip, 1, 1)
    adapter_layout.addWidget(window.btn_ip_plus, 1, 2)
    adapter_layout.addWidget(window.btn_ip_minus, 1, 3)

    window.lbl_mask = QLabel("Subnet Mask", net_box)
    window.lbl_mask.setMinimumWidth(82)
    adapter_layout.addWidget(window.lbl_mask, 2, 0)
    window.ip_mask = IPInput(net_box)
    window.ip_mask.setFixedWidth(190)
    adapter_layout.addWidget(window.ip_mask, 2, 1, 1, 3)

    window.lbl_gw = QLabel("Gateway", net_box)
    window.lbl_gw.setMinimumWidth(82)
    adapter_layout.addWidget(window.lbl_gw, 3, 0)
    window.ip_gw = IPInput(net_box)
    window.ip_gw.setFixedWidth(190)
    adapter_layout.addWidget(window.ip_gw, 3, 1, 1, 3)

    window.lbl_dns1 = QLabel("DNS1", net_box)
    window.lbl_dns1.setMinimumWidth(82)
    adapter_layout.addWidget(window.lbl_dns1, 4, 0)
    window.ip_dns1 = IPInput(net_box)
    window.ip_dns1.setFixedWidth(190)
    adapter_layout.addWidget(window.ip_dns1, 4, 1, 1, 3)

    window.lbl_dns2 = QLabel("DNS2", net_box)
    window.lbl_dns2.setMinimumWidth(82)
    adapter_layout.addWidget(window.lbl_dns2, 5, 0)
    window.ip_dns2 = IPInput(net_box)
    window.ip_dns2.setFixedWidth(190)
    adapter_layout.addWidget(window.ip_dns2, 5, 1, 1, 3)

    net_layout.addLayout(adapter_layout)
    net_layout.addStretch(1)
    return net_box
