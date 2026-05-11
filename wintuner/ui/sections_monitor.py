import datetime

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QCheckBox, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from wintuner import core
from wintuner.ui.widgets import CenteredComboBox


def create_monitor_section(window) -> QGroupBox:
    monitor_box = QGroupBox("화면 꺼짐 설정", window)
    window.monitor_box = monitor_box
    monitor_layout = QVBoxLayout(monitor_box)
    monitor_layout.setSpacing(window.SECTION_ITEM_SPACING)

    _add_monitor_header(window, monitor_box, monitor_layout)
    _add_monitor_status(window, monitor_box, monitor_layout)
    _add_monitor_time_settings(window, monitor_box, monitor_layout)
    return monitor_box


def _add_monitor_header(window, monitor_box: QGroupBox, monitor_layout: QVBoxLayout) -> None:
    header_row = QHBoxLayout()
    window.chk_monitor = QCheckBox("화면 꺼짐 스케줄 적용", monitor_box)
    window.chk_monitor.setChecked(True)
    window.chk_monitor.stateChanged.connect(window._on_toggle_monitor)
    header_row.addWidget(window.chk_monitor)
    header_row.addStretch(1)
    monitor_layout.addLayout(header_row)


def _add_monitor_status(window, monitor_box: QGroupBox, monitor_layout: QVBoxLayout) -> None:
    status_row = QHBoxLayout()
    window.lbl_monitor_status = QLabel("현재 상태 : 확인 중...", monitor_box)
    window.btn_monitor_delete = QPushButton(monitor_box)
    window.btn_monitor_delete.setObjectName("IconButton")
    window.btn_monitor_delete.setToolTip("스케줄러 삭제")
    window.btn_monitor_delete.setAccessibleName("스케줄러 삭제")
    window.btn_monitor_delete.setIcon(QIcon(core.resource_path("wintuner/ui/assets/trash_light.svg")))
    window.btn_monitor_delete.setIconSize(QSize(15, 15))
    window.btn_monitor_delete.setFixedSize(34, 30)
    window.btn_monitor_delete.setEnabled(False)
    window.btn_monitor_delete.clicked.connect(window._on_delete_monitor_schedule)
    status_row.addWidget(window.lbl_monitor_status)
    status_row.addStretch(1)
    status_row.addWidget(window.btn_monitor_delete)
    monitor_layout.addLayout(status_row)


def _add_monitor_time_settings(window, monitor_box: QGroupBox, monitor_layout: QVBoxLayout) -> None:
    time_layout = QVBoxLayout()
    time_layout.setContentsMargins(0, 2, 0, 0)
    time_layout.setSpacing(window.SECTION_ITEM_SPACING)

    time_range_row = _compact_time_row()
    time_delete_row = _compact_time_row()
    _add_time_range_controls(window, monitor_box, time_range_row)
    _add_delete_date_controls(window, monitor_box, time_delete_row)

    time_layout.addLayout(time_range_row)
    time_layout.addLayout(time_delete_row)
    monitor_layout.addLayout(time_layout)


def _compact_time_row() -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(2)
    row.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return row


def _add_time_range_controls(window, monitor_box: QGroupBox, row: QHBoxLayout) -> None:
    hours = [f"{hour:02d}" for hour in range(24)]
    minutes = [f"{minute:02d}" for minute in range(0, 60, 5)]

    _add_fixed_label(window, row, "lbl_monitor_apply_time", "적용 시간 : ", monitor_box)
    window.cmb_monitor_start_h = _time_combo(window, monitor_box, hours, "23", 44)
    window.cmb_monitor_start_m = _time_combo(window, monitor_box, minutes, "00", 44)
    row.addWidget(window.cmb_monitor_start_h)
    _add_fixed_label(window, row, "lbl_monitor_start_h", "시  ", monitor_box)
    row.addWidget(window.cmb_monitor_start_m)
    _add_fixed_label(window, row, "lbl_monitor_start_m", "분 부터   ", monitor_box)

    window.cmb_monitor_end_h = _time_combo(window, monitor_box, hours, "07", 44)
    window.cmb_monitor_end_m = _time_combo(window, monitor_box, minutes, "00", 44)
    row.addWidget(window.cmb_monitor_end_h)
    _add_fixed_label(window, row, "lbl_monitor_end_h", "시  ", monitor_box)
    row.addWidget(window.cmb_monitor_end_m)
    _add_fixed_label(window, row, "lbl_monitor_end_m", "분 까지", monitor_box)


def _add_delete_date_controls(window, monitor_box: QGroupBox, row: QHBoxLayout) -> None:
    today = datetime.date.today()
    years = [str(today.year + offset) for offset in range(0, 10)]
    months = [f"{month:02d}" for month in range(1, 13)]

    _add_fixed_label(window, row, "lbl_monitor_delete", "삭제 일시 : ", monitor_box)
    window.cmb_monitor_del_year = _time_combo(window, monitor_box, years, str(today.year), 62)
    window.cmb_monitor_del_month = _time_combo(window, monitor_box, months, f"{today.month:02d}", 44)
    window.cmb_monitor_del_day = _time_combo(window, monitor_box, (), f"{today.day:02d}", 44)
    window.cmb_monitor_del_year.currentIndexChanged.connect(window._update_monitor_delete_days)
    window.cmb_monitor_del_month.currentIndexChanged.connect(window._update_monitor_delete_days)
    window._update_monitor_delete_days()

    row.addWidget(window.cmb_monitor_del_year)
    _add_fixed_label(window, row, "lbl_monitor_delete_y", "년  ", monitor_box)
    row.addWidget(window.cmb_monitor_del_month)
    _add_fixed_label(window, row, "lbl_monitor_delete_m", "월  ", monitor_box)
    row.addWidget(window.cmb_monitor_del_day)
    _add_fixed_label(window, row, "lbl_monitor_delete_d", "일", monitor_box)


def _time_combo(window, parent: QGroupBox, items, current: str, width: int) -> CenteredComboBox:
    combo = CenteredComboBox(parent)
    combo.addItems(list(items))
    combo.setCurrentText(current)
    combo.setFixedWidth(width)
    window._style_time_combo(combo)
    return combo


def _add_fixed_label(window, row: QHBoxLayout, attr: str, text: str, parent: QGroupBox) -> QLabel:
    label = QLabel(text, parent)
    label.setFixedWidth(label.sizeHint().width())
    setattr(window, attr, label)
    row.addWidget(label)
    return label
