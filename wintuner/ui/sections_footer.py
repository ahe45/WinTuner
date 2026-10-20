from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QWidget
from wintuner.ui.sections_app_control import create_app_control_section


def create_footer(window) -> QWidget:
    footer = QWidget(window)
    footer.setObjectName("FooterBar")
    footer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    footer_layout = QHBoxLayout(footer)
    footer_layout.setContentsMargins(10, 8, 10, 8)
    footer_layout.setSpacing(10)
    window.btn_select_all = QPushButton("전체 선택", window)
    window.btn_clear_all = QPushButton("전체 해제", window)
    window.btn_run = QPushButton("적용 실행", window)
    window.btn_run.setObjectName("AccentButton")
    window.btn_stop = QPushButton("중지", window)
    window.btn_stop.setEnabled(False)
    window.btn_select_all.clicked.connect(window._select_all)
    window.btn_clear_all.clicked.connect(window._clear_all)
    window.btn_run.clicked.connect(window._on_run)
    window.btn_stop.clicked.connect(window._on_stop)
    footer_layout.addWidget(window.btn_select_all)
    footer_layout.addWidget(window.btn_clear_all)
    footer_layout.addWidget(create_app_control_section(window))
    footer_layout.addStretch(1)
    footer_layout.addWidget(window.btn_run)
    footer_layout.addWidget(window.btn_stop)
    return footer
