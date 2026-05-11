from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGroupBox, QLabel, QSizePolicy, QVBoxLayout, QWidget

from wintuner.ui.wub_embed import WUB_HOST_HEIGHT, WUB_HOST_MIN_WIDTH, WubEmbedController


def create_wub_section(window) -> QGroupBox:
    wub_box = QGroupBox("윈도우 업데이트 설정", window)
    wub_box.setObjectName("WubBox")
    window.wub_box = wub_box

    wub_layout = QVBoxLayout(wub_box)
    wub_layout.setContentsMargins(2, 2, 2, 2)
    wub_layout.setSpacing(0)

    window.lbl_wub_status = QLabel("Windows Update Blocker", wub_box)
    window.lbl_wub_status.setObjectName("StatusLabel")
    window.lbl_wub_status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    window.lbl_wub_status.setVisible(False)

    window.wub_host = QWidget(wub_box)
    window.wub_host.setAttribute(Qt.WA_NativeWindow, True)
    window.wub_host.setAttribute(Qt.WA_DontCreateNativeAncestors, True)
    window.wub_host.setMinimumWidth(WUB_HOST_MIN_WIDTH)
    window.wub_host.setFixedHeight(WUB_HOST_HEIGHT)
    window.wub_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    window.wub_host.installEventFilter(window)

    window.wub_host_layout = QVBoxLayout(window.wub_host)
    window.wub_host_layout.setContentsMargins(0, 0, 0, 0)
    window.wub_host_layout.setSpacing(0)
    wub_layout.addWidget(window.wub_host)

    window.wub_controller = WubEmbedController(window, window.wub_host, window.lbl_wub_status, window._append_log)
    return wub_box
