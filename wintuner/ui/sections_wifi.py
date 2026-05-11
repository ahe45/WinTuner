from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox, QLabel, QLineEdit


def create_wifi_section(window) -> QGroupBox:
    wifi_box = QGroupBox("Wi-Fi 설정", window)
    window.wifi_box = wifi_box

    wifi_layout = QGridLayout(wifi_box)
    wifi_layout.setContentsMargins(14, 10, 14, 10)
    wifi_layout.setHorizontalSpacing(8)
    wifi_layout.setVerticalSpacing(window.SECTION_ITEM_SPACING)
    wifi_layout.setColumnStretch(1, 1)
    window.chk_wifi_forget = QCheckBox("알려진 네트워크 모두 삭제", wifi_box)
    window.chk_wifi_profile = QCheckBox("자동 연결 프로필 등록", wifi_box)
    window.chk_wifi_profile.stateChanged.connect(window._update_wifi_widgets_state)
    wifi_layout.addWidget(window.chk_wifi_forget, 0, 0, 1, 2)
    wifi_layout.addWidget(window.chk_wifi_profile, 1, 0, 1, 2)

    window.lbl_wifi_ssid = QLabel("Wi-Fi 이름", wifi_box)
    window.ent_wifi_ssid = QLineEdit(wifi_box)
    wifi_layout.addWidget(window.lbl_wifi_ssid, 2, 0)
    wifi_layout.addWidget(window.ent_wifi_ssid, 2, 1)

    window.lbl_wifi_password = QLabel("비밀번호", wifi_box)
    window.ent_wifi_password = QLineEdit(wifi_box)
    window.ent_wifi_password.setEchoMode(QLineEdit.EchoMode.Normal)
    wifi_layout.addWidget(window.lbl_wifi_password, 3, 0)
    wifi_layout.addWidget(window.ent_wifi_password, 3, 1)
    return wifi_box
