from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from wintuner.ui.app_control_dialog import open_app_control


def create_app_control_section(window):
    box = QWidget(window)
    window.app_control_box = box
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    button = QPushButton("설치프로그램 차단…", box)
    button.clicked.connect(lambda: open_app_control(window))
    row.addWidget(button)
    window.lbl_app_control_status = QLabel("", box)
    window.lbl_app_control_status.setMaximumWidth(230)
    row.addWidget(window.lbl_app_control_status)
    return box
