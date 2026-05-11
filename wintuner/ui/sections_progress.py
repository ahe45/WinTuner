from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from wintuner import core


def create_progress_section(window, height: int, inline_log_height: int) -> QGroupBox:
    progress_box = QGroupBox("진행상황", window)
    window.progress_box = progress_box
    progress_box.setFixedHeight(height)
    progress_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    progress_layout = QVBoxLayout(progress_box)
    progress_layout.setContentsMargins(6, 12, 6, 13)
    progress_layout.setSpacing(8)

    window.lbl_current_task = QLabel("현재 작업 : 대기 중", progress_box)
    window.lbl_current_task.setObjectName("StatusLabel")
    window.lbl_current_task.setWordWrap(True)
    window.lbl_current_task.setMinimumHeight(22)
    window.lbl_current_task.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    window.progress_bar = QProgressBar(progress_box)
    window.progress_bar.setTextVisible(True)
    window.progress_bar.setRange(0, 1)
    window.progress_bar.setValue(0)
    window.progress_bar.setFormat("0 / 0")

    progress_actions = QHBoxLayout()
    progress_actions.setContentsMargins(0, 0, 0, 0)
    progress_actions.setSpacing(8)
    progress_actions.addWidget(window.lbl_current_task, 1)
    progress_layout.addLayout(progress_actions)
    progress_layout.addWidget(window.progress_bar, 0, Qt.AlignTop)

    inline_log_panel = QWidget(progress_box)
    window.inline_log_panel = inline_log_panel
    inline_log_panel.setObjectName("InlineLogPanel")
    inline_log_panel.setFixedHeight(inline_log_height)
    inline_log_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    inline_log_layout = QGridLayout(inline_log_panel)
    inline_log_layout.setContentsMargins(0, 0, 0, 0)
    inline_log_layout.setSpacing(0)
    window.inline_log = QPlainTextEdit(inline_log_panel)
    window.inline_log.setObjectName("InlineLogText")
    window.inline_log.setMinimumHeight(0)
    window.inline_log.setReadOnly(True)
    window.inline_log.setPlaceholderText("로그가 여기에 표시됩니다.")
    window.inline_log.setLineWrapMode(QPlainTextEdit.WidgetWidth)
    window.inline_log.setViewportMargins(0, 0, 38, 0)
    window.inline_log.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    window.inline_log.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    window.inline_log.document().setMaximumBlockCount(200)

    inline_log_button_wrap = QWidget(inline_log_panel)
    inline_log_button_wrap.setFixedSize(34, 30)
    inline_log_button_layout = QHBoxLayout(inline_log_button_wrap)
    inline_log_button_layout.setContentsMargins(0, 4, 6, 0)
    inline_log_button_layout.setSpacing(0)
    window.btn_inline_log_detail = QPushButton(inline_log_button_wrap)
    window.btn_inline_log_detail.setObjectName("InlineLogButton")
    window.btn_inline_log_detail.setToolTip("상세 로그")
    window.btn_inline_log_detail.setAccessibleName("상세 로그")
    window.btn_inline_log_detail.setIcon(QIcon(core.resource_path("wintuner/ui/assets/expand_light.svg")))
    window.btn_inline_log_detail.setIconSize(QSize(15, 15))
    window.btn_inline_log_detail.setFixedSize(26, 24)
    window.btn_inline_log_detail.clicked.connect(window._show_log_dialog)
    inline_log_button_layout.addWidget(window.btn_inline_log_detail, 0, Qt.AlignRight | Qt.AlignTop)
    inline_log_layout.addWidget(window.inline_log, 0, 0)
    inline_log_layout.addWidget(inline_log_button_wrap, 0, 0, Qt.AlignRight | Qt.AlignTop)
    inline_log_button_wrap.raise_()

    progress_layout.addWidget(inline_log_panel)
    return progress_box
