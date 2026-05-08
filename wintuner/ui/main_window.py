import os
import sys
import threading
import subprocess
import traceback
import datetime
import calendar
import ctypes
import ctypes.wintypes

from PySide6.QtCore import Qt, QTimer, QEvent, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGroupBox,
    QCheckBox,
    QRadioButton,
    QComboBox,
    QPushButton,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QFileDialog,
    QMessageBox,
    QGridLayout,
    QSizePolicy,
    QStyle,
)

from wintuner import core
from wintuner.ui.widgets import IPInput, LogEmitter


WUB_HOST_MIN_WIDTH = 426
WUB_HOST_HEIGHT = 190


class WinTunerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.runner = None
        self.thread = None
        self.log_emitter = LogEmitter()
        self.log_emitter.message.connect(self._append_log_ui)
        self.log_emitter.finished.connect(self._finalize_after_run)

        self.setWindowTitle("WinTuner - Windows 설정 도구 (유플러스시스템)")
        self.setObjectName("WinTunerRoot")
        self.setMinimumSize(1280, 760)
        self.resize(1280, 760)

        self._build_widgets()
        self._refresh_adapters()
        self._load_ip_prefs_into_ui()
        self._load_ui_prefs_into_ui()
        self._update_ip_widgets_state()
        self._update_browser_widgets_state()
        self._update_copy_widgets_state()
        self._update_monitor_widgets_state()
        self._refresh_monitor_status(sync_checkbox=True)
        QTimer.singleShot(300, self._on_run_wub)
        QTimer.singleShot(200, self._apply_defender_exclusion)

    def _build_widgets(self):
        central = QWidget(self)
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        top_row = QHBoxLayout()
        top_row.setSpacing(12)
        root.addLayout(top_row, 1)

        left_col = QVBoxLayout()
        right_col = QVBoxLayout()
        third_col = QVBoxLayout()
        left_col.setContentsMargins(0, 0, 0, 0)
        right_col.setContentsMargins(0, 0, 0, 0)
        third_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(10)
        right_col.setSpacing(10)
        third_col.setSpacing(10)
        top_row.addLayout(left_col, 5)
        top_row.addLayout(right_col, 6)
        top_row.addLayout(third_col, 5)

        wub_box = QGroupBox("윈도우 업데이트 설정", self)
        wub_layout = QVBoxLayout(wub_box)
        wub_layout.setContentsMargins(10, 8, 10, 10)
        wub_layout.setSpacing(8)
        wub_top = QHBoxLayout()
        wub_top.setContentsMargins(0, 0, 0, 0)
        wub_top.setSpacing(8)
        self.lbl_wub_status = QLabel("Windows Update Blocker", wub_box)
        self.lbl_wub_status.setObjectName("StatusLabel")
        self.lbl_wub_status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.btn_wub_run = QPushButton("설정 도구 실행", wub_box)
        self.btn_wub_run.clicked.connect(self._on_run_wub)
        wub_top.addWidget(self.lbl_wub_status)
        wub_top.addWidget(self.btn_wub_run)
        wub_layout.addLayout(wub_top)
        self.wub_host = QWidget(wub_box)
        self.wub_host.setAttribute(Qt.WA_NativeWindow, True)
        self.wub_host.setAttribute(Qt.WA_DontCreateNativeAncestors, True)
        self.wub_host.setMinimumWidth(WUB_HOST_MIN_WIDTH)
        self.wub_host.setFixedHeight(WUB_HOST_HEIGHT)
        self.wub_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.wub_host.installEventFilter(self)
        self.wub_host_layout = QVBoxLayout(self.wub_host)
        self.wub_host_layout.setContentsMargins(0, 0, 0, 0)
        self.wub_host_layout.setSpacing(0)
        wub_layout.addWidget(self.wub_host)
        self._wub_proc = None
        self._wub_hwnd = None
        self._wub_path = None
        self._wub_embed_token = 0
        self._wub_embedded = False
        third_col.addWidget(wub_box)

        basic_box = QGroupBox("윈도우 기본 설정", self)
        basic_box.setMinimumHeight(347)
        basic_layout = QVBoxLayout(basic_box)
        basic_layout.setSpacing(5)
        self.chk_scale = QCheckBox("디스플레이 배율 100%", basic_box)
        self.chk_volume = QCheckBox("마스터 볼륨 0 (음소거)", basic_box)
        self.chk_toasts = QCheckBox("전체 알림 끄기", basic_box)
        self.chk_power = QCheckBox("화면 자동 꺼짐 / 덮개 동작 끄기", basic_box)
        self.chk_wallpaper = QCheckBox("바탕화면 배경 설정 (단색 / 검정)", basic_box)
        self.chk_icons = QCheckBox("바탕화면 기본 아이콘 숨김, 폴더 및 파일 삭제", basic_box)
        self.chk_taskbar = QCheckBox("작업표시줄 검색 / 뉴스(위젯) / 작업 보기 숨김", basic_box)
        self.chk_taskbar_unpin = QCheckBox("작업표시줄 바로가기 전부 삭제", basic_box)
        self.chk_restart = QCheckBox("윈도우 탐색기(Explorer) 재시작", basic_box)
        self.basic_checks = (
            self.chk_scale,
            self.chk_volume,
            self.chk_toasts,
            self.chk_power,
            self.chk_wallpaper,
            self.chk_icons,
            self.chk_taskbar,
            self.chk_taskbar_unpin,
            self.chk_restart,
        )
        for chk in self.basic_checks:
            chk.setChecked(True)
        first_basic_row = QHBoxLayout()
        first_basic_row.setContentsMargins(0, 0, 0, 0)
        self.btn_basic_select_all = QPushButton("전체 선택", basic_box)
        self.btn_basic_select_all.setObjectName("MiniButton")
        self.btn_basic_select_all.clicked.connect(self._select_basic_all)
        first_basic_row.addWidget(self.chk_scale)
        first_basic_row.addStretch(1)
        first_basic_row.addWidget(self.btn_basic_select_all)
        basic_layout.addLayout(first_basic_row)
        for chk in self.basic_checks[1:]:
            basic_layout.addWidget(chk)
        left_col.addWidget(basic_box)

        browser_box = QGroupBox("브라우저 설정", self)
        browser_layout = QVBoxLayout(browser_box)
        self.chk_browser_enable = QCheckBox("브라우저 설정 적용", browser_box)
        self.chk_browser_enable.setChecked(True)
        self.chk_browser_enable.stateChanged.connect(self._on_toggle_browser_enable)
        browser_layout.addWidget(self.chk_browser_enable)
        browser_row = QHBoxLayout()
        self.rb_browser_iron = QRadioButton("Iron (Chromium)", browser_box)
        self.rb_browser_chrome = QRadioButton("Chrome", browser_box)
        self.rb_browser_iron.setChecked(True)
        self.rb_browser_iron.toggled.connect(self._on_change_browser_mode)
        self.rb_browser_chrome.toggled.connect(self._on_change_browser_mode)
        browser_row.addWidget(self.rb_browser_iron)
        browser_row.addWidget(self.rb_browser_chrome)
        browser_layout.addLayout(browser_row)
        left_col.addWidget(browser_box)

        copy_box = QGroupBox("파일 복사하기", self)
        copy_layout = QGridLayout(copy_box)
        copy_layout.setHorizontalSpacing(8)
        copy_layout.setVerticalSpacing(7)
        copy_layout.setColumnStretch(1, 1)
        self.chk_copy1files = QCheckBox("copy1 폴더 복사", copy_box)
        self.chk_copy2files = QCheckBox("copy2 폴더 복사", copy_box)
        self.chk_copy1files.setChecked(True)
        self.chk_copy2files.setChecked(True)
        self.chk_copy1files.stateChanged.connect(self._update_copy_widgets_state)
        self.chk_copy2files.stateChanged.connect(self._update_copy_widgets_state)
        copy_layout.addWidget(self.chk_copy1files, 0, 0, 1, 3)
        copy_layout.addWidget(QLabel("copy1 위치", copy_box), 1, 0)
        self.ent_copy1_dest = QLineEdit(copy_box)
        self.btn_copy1_dest = self._make_folder_button("copy1 복사 대상 폴더 선택")
        self.btn_copy1_dest.clicked.connect(lambda: self._choose_copy_dest(self.ent_copy1_dest))
        copy_layout.addWidget(self.ent_copy1_dest, 1, 1)
        copy_layout.addWidget(self.btn_copy1_dest, 1, 2)
        copy_layout.addWidget(self.chk_copy2files, 2, 0, 1, 3)
        copy_layout.addWidget(QLabel("copy2 위치", copy_box), 3, 0)
        self.ent_copy2_dest = QLineEdit(copy_box)
        self.btn_copy2_dest = self._make_folder_button("copy2 복사 대상 폴더 선택")
        self.btn_copy2_dest.clicked.connect(lambda: self._choose_copy_dest(self.ent_copy2_dest))
        copy_layout.addWidget(self.ent_copy2_dest, 3, 1)
        copy_layout.addWidget(self.btn_copy2_dest, 3, 2)
        left_col.addWidget(copy_box)

        left_col.addStretch(1)

        monitor_box = QGroupBox("화면 꺼짐 설정", self)
        monitor_layout = QVBoxLayout(monitor_box)
        monitor_layout.setSpacing(8)

        header_row = QHBoxLayout()
        self.chk_monitor = QCheckBox("화면 꺼짐 스케줄 적용", monitor_box)
        self.chk_monitor.setChecked(True)
        self.chk_monitor.stateChanged.connect(self._on_toggle_monitor)
        header_row.addWidget(self.chk_monitor)
        header_row.addStretch(1)
        monitor_layout.addLayout(header_row)

        status_row = QHBoxLayout()
        self.lbl_monitor_status = QLabel("현재 상태 : 확인 중...", monitor_box)
        self.btn_monitor_delete = QPushButton("스케줄러 삭제", monitor_box)
        self.btn_monitor_delete.clicked.connect(self._on_delete_monitor_schedule)
        status_row.addWidget(self.lbl_monitor_status)
        status_row.addStretch(1)
        status_row.addWidget(self.btn_monitor_delete)
        monitor_layout.addLayout(status_row)

        time_group = QGroupBox("시간 설정", monitor_box)
        time_layout = QGridLayout(time_group)
        time_layout.setHorizontalSpacing(6)
        time_layout.setVerticalSpacing(6)
        for col in range(6):
            time_layout.setColumnStretch(col, 0)
        time_layout.setColumnStretch(5, 1)

        hours = [f"{h:02d}" for h in range(24)]
        minutes = [f"{m:02d}" for m in range(0, 60, 5)]
        self.lbl_monitor_start = QLabel("시작 시간 :", time_group)
        time_layout.addWidget(self.lbl_monitor_start, 0, 0)
        self.cmb_monitor_start_h = QComboBox(time_group)
        self.cmb_monitor_start_h.addItems(hours)
        self.cmb_monitor_start_h.setCurrentText("23")
        self.cmb_monitor_start_h.setFixedWidth(78)
        self.cmb_monitor_start_h.setEditable(True)
        self.cmb_monitor_start_h.lineEdit().setReadOnly(True)
        self.cmb_monitor_start_h.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_start_m = QComboBox(time_group)
        self.cmb_monitor_start_m.addItems(minutes)
        self.cmb_monitor_start_m.setCurrentText("00")
        self.cmb_monitor_start_m.setFixedWidth(78)
        self.cmb_monitor_start_m.setEditable(True)
        self.cmb_monitor_start_m.lineEdit().setReadOnly(True)
        self.cmb_monitor_start_m.lineEdit().setAlignment(Qt.AlignRight)
        time_layout.addWidget(self.cmb_monitor_start_h, 0, 1)
        self.lbl_monitor_start_h = QLabel("시", time_group)
        self.lbl_monitor_start_h.setFixedWidth(20)
        time_layout.addWidget(self.lbl_monitor_start_h, 0, 2)
        time_layout.addWidget(self.cmb_monitor_start_m, 0, 3)
        self.lbl_monitor_start_m = QLabel("분", time_group)
        self.lbl_monitor_start_m.setFixedWidth(20)
        time_layout.addWidget(self.lbl_monitor_start_m, 0, 4)

        self.lbl_monitor_end = QLabel("종료 시간 :", time_group)
        time_layout.addWidget(self.lbl_monitor_end, 1, 0)
        self.cmb_monitor_end_h = QComboBox(time_group)
        self.cmb_monitor_end_h.addItems(hours)
        self.cmb_monitor_end_h.setCurrentText("07")
        self.cmb_monitor_end_h.setFixedWidth(78)
        self.cmb_monitor_end_h.setEditable(True)
        self.cmb_monitor_end_h.lineEdit().setReadOnly(True)
        self.cmb_monitor_end_h.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_end_m = QComboBox(time_group)
        self.cmb_monitor_end_m.addItems(minutes)
        self.cmb_monitor_end_m.setCurrentText("00")
        self.cmb_monitor_end_m.setFixedWidth(78)
        self.cmb_monitor_end_m.setEditable(True)
        self.cmb_monitor_end_m.lineEdit().setReadOnly(True)
        self.cmb_monitor_end_m.lineEdit().setAlignment(Qt.AlignRight)
        time_layout.addWidget(self.cmb_monitor_end_h, 1, 1)
        self.lbl_monitor_end_h = QLabel("시", time_group)
        self.lbl_monitor_end_h.setFixedWidth(20)
        time_layout.addWidget(self.lbl_monitor_end_h, 1, 2)
        time_layout.addWidget(self.cmb_monitor_end_m, 1, 3)
        self.lbl_monitor_end_m = QLabel("분", time_group)
        self.lbl_monitor_end_m.setFixedWidth(20)
        time_layout.addWidget(self.lbl_monitor_end_m, 1, 4)

        self.lbl_monitor_delete = QLabel("삭제 일시 :", time_group)
        time_layout.addWidget(self.lbl_monitor_delete, 2, 0)
        today = datetime.date.today()
        years = [str(today.year + i) for i in range(0, 6)]
        months = [f"{m:02d}" for m in range(1, 13)]
        self.cmb_monitor_del_year = QComboBox(time_group)
        self.cmb_monitor_del_year.addItems(years)
        self.cmb_monitor_del_year.setCurrentText(str(today.year))
        self.cmb_monitor_del_year.setFixedWidth(88)
        self.cmb_monitor_del_year.setEditable(True)
        self.cmb_monitor_del_year.lineEdit().setReadOnly(True)
        self.cmb_monitor_del_year.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_del_month = QComboBox(time_group)
        self.cmb_monitor_del_month.addItems(months)
        self.cmb_monitor_del_month.setCurrentText(f"{today.month:02d}")
        self.cmb_monitor_del_month.setFixedWidth(78)
        self.cmb_monitor_del_month.setEditable(True)
        self.cmb_monitor_del_month.lineEdit().setReadOnly(True)
        self.cmb_monitor_del_month.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_del_day = QComboBox(time_group)
        self.cmb_monitor_del_day.setCurrentText(f"{today.day:02d}")
        self.cmb_monitor_del_day.setFixedWidth(78)
        self.cmb_monitor_del_day.setEditable(True)
        self.cmb_monitor_del_day.lineEdit().setReadOnly(True)
        self.cmb_monitor_del_day.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_del_year.currentIndexChanged.connect(self._update_monitor_delete_days)
        self.cmb_monitor_del_month.currentIndexChanged.connect(self._update_monitor_delete_days)
        self._update_monitor_delete_days()
        time_layout.addWidget(self.cmb_monitor_del_year, 2, 1)
        self.lbl_monitor_delete_y = QLabel("년", time_group)
        time_layout.addWidget(self.lbl_monitor_delete_y, 2, 2)
        time_layout.addWidget(self.cmb_monitor_del_month, 2, 3)
        self.lbl_monitor_delete_m = QLabel("월", time_group)
        time_layout.addWidget(self.lbl_monitor_delete_m, 2, 4)
        time_layout.addWidget(self.cmb_monitor_del_day, 2, 5)
        self.lbl_monitor_delete_d = QLabel("일", time_group)
        time_layout.addWidget(self.lbl_monitor_delete_d, 2, 6)

        monitor_layout.addWidget(time_group)
        right_col.addWidget(monitor_box)
        net_box = QGroupBox("네트워크 어댑터 설정", self)
        net_layout = QVBoxLayout(net_box)
        net_layout.setSpacing(8)

        header_row = QHBoxLayout()
        self.chk_eth = QCheckBox("네트워크 어댑터 IP 설정", net_box)
        self.chk_eth.setChecked(True)
        self.chk_eth.stateChanged.connect(self._on_toggle_eth)
        header_row.addWidget(self.chk_eth)
        header_row.addStretch(1)
        net_layout.addLayout(header_row)

        ip_mode_row = QHBoxLayout()
        self.rb_ip_static = QRadioButton("수동 IP 설정", net_box)
        self.rb_ip_dhcp = QRadioButton("자동 IP 설정", net_box)
        self.rb_ip_static.setChecked(True)
        self.rb_ip_static.toggled.connect(self._on_change_ip_mode)
        self.rb_ip_dhcp.toggled.connect(self._on_change_ip_mode)
        ip_mode_row.setSpacing(10)
        ip_mode_row.addWidget(self.rb_ip_static)
        ip_mode_row.addWidget(self.rb_ip_dhcp)
        ip_mode_row.addStretch(1)
        net_layout.addLayout(ip_mode_row)

        adapter_group = QGroupBox("어댑터/IP 설정", net_box)
        adapter_group.setMinimumHeight(176)
        adapter_layout = QGridLayout(adapter_group)
        adapter_layout.setContentsMargins(14, 10, 14, 10)
        adapter_layout.setHorizontalSpacing(8)
        adapter_layout.setVerticalSpacing(3)
        for row in range(6):
            adapter_layout.setRowMinimumHeight(row, 27)
        adapter_layout.setColumnStretch(0, 0)
        adapter_layout.setColumnStretch(1, 1)
        adapter_layout.setColumnStretch(2, 0)
        adapter_layout.setColumnStretch(3, 0)
        adapter_layout.setColumnStretch(4, 0)

        self.lbl_adapter = QLabel("어댑터 선택", adapter_group)
        adapter_layout.addWidget(self.lbl_adapter, 0, 0)
        self.cmb_adapter = QComboBox(adapter_group)
        self.cmb_adapter.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cmb_adapter.setFixedHeight(27)
        self.btn_adapter_refresh = QPushButton(adapter_group)
        self.btn_adapter_refresh.setObjectName("RefreshButton")
        self.btn_adapter_refresh.setToolTip("새로고침")
        self.btn_adapter_refresh.setAccessibleName("어댑터 목록 새로고침")
        self.btn_adapter_refresh.setIcon(QIcon(core.resource_path("wintuner/ui/assets/refresh_light.svg")))
        self.btn_adapter_refresh.setIconSize(QSize(15, 15))
        self.btn_adapter_refresh.setFixedSize(34, 30)
        self.btn_adapter_refresh.clicked.connect(self._refresh_adapters)
        adapter_layout.addWidget(self.cmb_adapter, 0, 1, 1, 3)
        adapter_layout.addWidget(self.btn_adapter_refresh, 0, 4)

        self.lbl_ip = QLabel("IP Address", adapter_group)
        adapter_layout.addWidget(self.lbl_ip, 1, 0)
        self.ip_ip = IPInput(adapter_group)
        self.btn_ip_plus = QPushButton("+1", adapter_group)
        self.btn_ip_minus = QPushButton("-1", adapter_group)
        for btn in (self.btn_ip_plus, self.btn_ip_minus):
            btn.setObjectName("MiniButton")
            btn.setFixedWidth(48)
            btn.setFixedHeight(26)
        self.btn_ip_plus.clicked.connect(lambda: self._bump_ip_last(self.ip_ip, 1))
        self.btn_ip_minus.clicked.connect(lambda: self._bump_ip_last(self.ip_ip, -1))
        adapter_layout.addWidget(self.ip_ip, 1, 1)
        adapter_layout.addWidget(self.btn_ip_plus, 1, 2)
        adapter_layout.addWidget(self.btn_ip_minus, 1, 3)

        self.lbl_mask = QLabel("Subnet Mask", adapter_group)
        adapter_layout.addWidget(self.lbl_mask, 2, 0)
        self.ip_mask = IPInput(adapter_group)
        adapter_layout.addWidget(self.ip_mask, 2, 1, 1, 3)

        self.lbl_gw = QLabel("Gateway", adapter_group)
        adapter_layout.addWidget(self.lbl_gw, 3, 0)
        self.ip_gw = IPInput(adapter_group)
        adapter_layout.addWidget(self.ip_gw, 3, 1, 1, 3)

        self.lbl_dns1 = QLabel("DNS1", adapter_group)
        adapter_layout.addWidget(self.lbl_dns1, 4, 0)
        self.ip_dns1 = IPInput(adapter_group)
        adapter_layout.addWidget(self.ip_dns1, 4, 1, 1, 3)

        self.lbl_dns2 = QLabel("DNS2", adapter_group)
        adapter_layout.addWidget(self.lbl_dns2, 5, 0)
        self.ip_dns2 = IPInput(adapter_group)
        adapter_layout.addWidget(self.ip_dns2, 5, 1, 1, 3)

        net_layout.addWidget(adapter_group)
        right_col.addWidget(net_box)
        right_col.addStretch(1)

        log_box = QGroupBox("로그", self)
        log_box.setFixedHeight(370)
        log_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        log_layout = QVBoxLayout(log_box)
        self.txt = QPlainTextEdit(log_box)
        self.txt.setObjectName("LogText")
        self.txt.setReadOnly(True)
        self.txt.setMinimumHeight(170)
        log_layout.addWidget(self.txt)
        third_col.addWidget(log_box)
        third_col.addStretch(1)

        footer = QWidget(self)
        footer.setObjectName("FooterBar")
        footer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(10, 8, 10, 8)
        footer_layout.setSpacing(10)
        self.btn_select_all = QPushButton("전체 선택", self)
        self.btn_clear_all = QPushButton("전체 해제", self)
        self.btn_run = QPushButton("적용 실행", self)
        self.btn_run.setObjectName("AccentButton")
        self.btn_stop = QPushButton("중지", self)
        self.btn_stop.setEnabled(False)
        self.btn_select_all.clicked.connect(self._select_all)
        self.btn_clear_all.clicked.connect(self._clear_all)
        self.btn_run.clicked.connect(self._on_run)
        self.btn_stop.clicked.connect(self._on_stop)
        footer_layout.addWidget(self.btn_select_all)
        footer_layout.addWidget(self.btn_clear_all)
        footer_layout.addStretch(1)
        footer_layout.addWidget(self.btn_run)
        footer_layout.addWidget(self.btn_stop)
        root.addWidget(footer)

    def _append_log(self, text):
        self.log_emitter.message.emit(text)

    def _append_log_ui(self, text):
        self.txt.appendPlainText(text)

    def _on_run_wub_external(self):
        ok, msg = core.run_wub_exe(self._append_log)
        if ok:
            self.lbl_wub_status.setText("Windows Update Blocker 실행됨")
            return
        self.lbl_wub_status.setText("설정 도구를 찾을 수 없음")
        QMessageBox.warning(self, "Wub 실행", msg)

    def _on_run_wub(self):
        if self.wub_host is None:
            self._on_run_wub_external()
            return
        if self._wub_proc and self._wub_proc.poll() is None:
            if self._wub_hwnd and (self._wub_embedded or self._is_wub_embedded(self._wub_hwnd)):
                self._wub_embedded = True
                self.lbl_wub_status.setText("Windows Update Blocker 임베드됨")
                return
            self._attach_wub_window()
            return

        app_dir = core.get_app_dir()
        wub_path = os.path.join(app_dir, "data", "Wub", "Wub_x64.exe")
        self._wub_path = wub_path
        if not os.path.exists(wub_path):
            self.lbl_wub_status.setText("설정 도구를 찾을 수 없음")
            QMessageBox.warning(self, "Wub 실행", f"Wub_x64.exe를 찾을 수 없습니다: {wub_path}")
            return
        try:
            if not self._is_windows_admin():
                if self._ensure_admin_for_wub_embed():
                    return
                self.lbl_wub_status.setText("관리자 권한 필요")
                QMessageBox.warning(self, "Wub 실행", "Wub 임베드를 위해 관리자 권한이 필요합니다.")
                return
            self._wub_proc = subprocess.Popen([wub_path], shell=False, cwd=os.path.dirname(wub_path))
            self._wub_hwnd = None
            self._wub_embedded = False
            self.lbl_wub_status.setText("Windows Update Blocker 실행 중...")
            self._append_log(f"[OK] Wub 실행: {wub_path}")
        except Exception as e:
            if "740" in str(e):
                if self._ensure_admin_for_wub_embed():
                    return
                self.lbl_wub_status.setText("관리자 권한 필요")
                QMessageBox.warning(self, "Wub 실행", "Wub 임베드를 위해 관리자 권한이 필요합니다.")
                return
            self.lbl_wub_status.setText("설정 도구 실행 실패")
            QMessageBox.warning(self, "Wub 실행", f"Wub 실행 실패: {e}")
            return

        self._attach_wub_window()

    def _attach_wub_window(self):
        if self.wub_host is None:
            return
        if not self._wub_proc:
            return
        pid = self._wub_proc.pid
        if not pid:
            return

        self._wub_embed_token += 1
        token = self._wub_embed_token

        def try_attach():
            if token != self._wub_embed_token:
                return True
            if self._wub_hwnd and (self._wub_embedded or self._is_wub_embedded(self._wub_hwnd)):
                self._wub_embedded = True
                self.lbl_wub_status.setText("Windows Update Blocker 임베드됨")
                return True
            if self._wub_proc and self._wub_proc.poll() is not None:
                self.lbl_wub_status.setText("Windows Update Blocker 종료됨")
                return True
            hwnd = self._find_window_by_pid(pid)
            if not hwnd:
                return False
            self._wub_hwnd = int(hwnd)
            if self._prepare_wub_embed(self._wub_hwnd):
                self._wub_embedded = True
                self.lbl_wub_status.setText("Windows Update Blocker 임베드됨")
                return True
            return False

        self._poll_until_attached(
            try_attach,
            retries=40,
            interval_ms=300,
            on_timeout=self._on_wub_attach_failed,
            token=token,
        )

    def _poll_until_attached(self, fn, retries: int, interval_ms: int, on_timeout=None, token=None):
        if token is not None and token != self._wub_embed_token:
            return
        if fn():
            return
        if retries <= 0:
            if callable(on_timeout):
                on_timeout(token)
            return
        QTimer.singleShot(
            interval_ms,
            lambda: self._poll_until_attached(fn, retries - 1, interval_ms, on_timeout, token),
        )

    def _on_wub_attach_failed(self, token=None):
        if token is not None and token != self._wub_embed_token:
            return
        if self._wub_hwnd and (self._wub_embedded or self._is_wub_embedded(self._wub_hwnd)):
            self._wub_embedded = True
            self.lbl_wub_status.setText("Windows Update Blocker 임베드됨")
            return
        self.lbl_wub_status.setText("Windows Update Blocker 임베드 실패")
        self._append_log("[WARN] Wub 창 임베드 실패: 실행 중인 창 핸들을 찾거나 부모 창으로 연결하지 못했습니다.")

    def _find_window_by_pid(self, pid: int):
        user32 = ctypes.windll.user32
        found = ctypes.wintypes.HWND()

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
        def enum_proc(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid_out = ctypes.wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_out))
            if pid_out.value == pid:
                found.value = hwnd
                return False
            return True

        user32.EnumWindows(enum_proc, 0)
        return found.value if found.value else None

    def _prepare_wub_embed(self, hwnd: int) -> bool:
        if self.wub_host is None:
            return False
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        HWND = ctypes.wintypes.HWND
        LONG = ctypes.wintypes.LONG
        UINT = ctypes.wintypes.UINT
        BOOL = ctypes.wintypes.BOOL
        INT = ctypes.c_int
        GWL_STYLE = -16
        GWL_EXSTYLE = -20
        WS_CHILD = 0x40000000
        WS_POPUP = 0x80000000
        WS_CAPTION = 0x00C00000
        WS_THICKFRAME = 0x00040000
        WS_MINIMIZEBOX = 0x00020000
        WS_MAXIMIZEBOX = 0x00010000
        WS_SYSMENU = 0x00080000
        WS_EX_APPWINDOW = 0x00040000
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        SWP_FRAMECHANGED = 0x0020

        # Explicit prototypes prevent HWND(64-bit) overflow on ctypes default conversion.
        user32.SetParent.argtypes = [HWND, HWND]
        user32.SetParent.restype = HWND
        user32.GetWindowLongW.argtypes = [HWND, INT]
        user32.GetWindowLongW.restype = LONG
        user32.SetWindowLongW.argtypes = [HWND, INT, LONG]
        user32.SetWindowLongW.restype = LONG
        user32.SetWindowPos.argtypes = [HWND, HWND, INT, INT, INT, INT, UINT]
        user32.SetWindowPos.restype = BOOL
        user32.ShowWindow.argtypes = [HWND, INT]
        user32.ShowWindow.restype = BOOL
        user32.UpdateWindow.argtypes = [HWND]
        user32.UpdateWindow.restype = BOOL
        user32.GetWindowRect.argtypes = [HWND, ctypes.POINTER(ctypes.wintypes.RECT)]
        user32.GetWindowRect.restype = BOOL

        child_hwnd = HWND(int(hwnd))

        try:
            rect = ctypes.wintypes.RECT()
            if user32.GetWindowRect(child_hwnd, ctypes.byref(rect)):
                self.wub_host.setMinimumWidth(max(WUB_HOST_MIN_WIDTH, rect.right - rect.left))
        except Exception:
            pass

        try:
            host_hwnd = HWND(int(self.wub_host.winId()))
            kernel32.SetLastError(0)
            prev_parent = user32.SetParent(child_hwnd, host_hwnd)
            err = kernel32.GetLastError()
            prev_parent_value = getattr(prev_parent, "value", None) or 0
            set_parent_ok = not (prev_parent_value == 0 and err != 0)
            if prev_parent_value == 0 and err != 0:
                self._append_log(f"[WARN] Wub SetParent 실패 (err={err})")
            style = int(user32.GetWindowLongW(child_hwnd, GWL_STYLE)) & 0xFFFFFFFF
            style |= WS_CHILD
            style &= ~(WS_POPUP | WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)
            user32.SetWindowLongW(child_hwnd, GWL_STYLE, ctypes.c_long(style).value)
            ex_style = int(user32.GetWindowLongW(child_hwnd, GWL_EXSTYLE)) & 0xFFFFFFFF
            ex_style &= ~WS_EX_APPWINDOW
            user32.SetWindowLongW(child_hwnd, GWL_EXSTYLE, ctypes.c_long(ex_style).value)
            user32.SetWindowPos(
                child_hwnd,
                HWND(0),
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
            )
            user32.ShowWindow(child_hwnd, 5)
            user32.UpdateWindow(child_hwnd)
        except Exception as e:
            self._append_log(f"[WARN] Wub 임베드 처리 실패: {e}")
            return False

        self._resize_wub_hwnd()
        embedded = self._is_wub_embedded(int(hwnd))
        self._wub_embedded = embedded or set_parent_ok
        return self._wub_embedded

    def _resize_wub_hwnd(self):
        if self.wub_host is None:
            return
        if not self._wub_hwnd:
            return
        hwnd = int(self._wub_hwnd)
        if not hwnd:
            return
        user32 = ctypes.windll.user32
        HWND = ctypes.wintypes.HWND
        INT = ctypes.c_int
        BOOL = ctypes.wintypes.BOOL
        user32.MoveWindow.argtypes = [HWND, INT, INT, INT, INT, BOOL]
        user32.MoveWindow.restype = BOOL
        w = max(1, self.wub_host.width())
        h = max(1, self.wub_host.height())
        user32.MoveWindow(HWND(hwnd), 0, 0, w, h, True)

    def _is_wub_embedded(self, hwnd: int) -> bool:
        if self.wub_host is None:
            return False
        try:
            user32 = ctypes.windll.user32
            HWND = ctypes.wintypes.HWND
            BOOL = ctypes.wintypes.BOOL
            user32.IsWindow.argtypes = [HWND]
            user32.IsWindow.restype = BOOL
            user32.GetParent.argtypes = [HWND]
            user32.GetParent.restype = HWND
            user32.IsChild.argtypes = [HWND, HWND]
            user32.IsChild.restype = BOOL

            child_hwnd = HWND(int(hwnd))
            if not user32.IsWindow(child_hwnd):
                return False
            expected_parent = HWND(int(self.wub_host.winId()))
            actual_parent = user32.GetParent(child_hwnd)
            actual_value = getattr(actual_parent, "value", None) or 0
            expected_value = getattr(expected_parent, "value", None) or int(self.wub_host.winId())
            return actual_value == expected_value or bool(user32.IsChild(expected_parent, child_hwnd))
        except Exception:
            return False

    def eventFilter(self, obj, event):
        if obj is self.wub_host and event.type() == QEvent.Resize:
            self._resize_wub_hwnd()
        return super().eventFilter(obj, event)

    def _is_windows_admin(self) -> bool:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False

    def _ensure_admin_for_wub_embed(self) -> bool:
        try:
            core.ensure_admin_or_relaunch()
        except SystemExit:
            app = QApplication.instance()
            if app is not None:
                app.quit()
            return True
        except Exception:
            return False
        return False

    def _run_wub_elevated(self, wub_path: str):
        try:
            rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", wub_path, None, None, 1)
            if rc <= 32:
                raise RuntimeError("UAC 요청이 취소되었거나 실행에 실패했습니다.")
            self._append_log(f"[OK] Wub 관리자 권한 실행: {wub_path}")
            QMessageBox.information(
                self,
                "Wub 실행",
                "관리자 권한으로 Wub를 실행했습니다.\n"
                "권한 격리 때문에 창 임베드는 제한될 수 있습니다.",
            )
        except Exception as e:
            QMessageBox.warning(self, "Wub 실행", f"Wub 실행 실패: {e}")

    def _refresh_adapters(self):
        names = core.enumerate_net_adapters()
        if not names:
            names = ["Ethernet", "Wi-Fi"]
        self.cmb_adapter.clear()
        self.cmb_adapter.addItems(names)
        prefer = next(
            (n for n in names if n.lower().startswith(("ethernet", "이더넷")) or n.lower().startswith(("wi-fi", "wifi"))),
            names[0],
        )
        idx = self.cmb_adapter.findText(prefer)
        if idx >= 0:
            self.cmb_adapter.setCurrentIndex(idx)

    def _make_folder_button(self, tooltip: str):
        button = QPushButton(self)
        button.setObjectName("IconButton")
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
        button.setIconSize(QSize(15, 15))
        button.setFixedSize(34, 30)
        return button

    def _choose_copy_dest(self, target_edit: QLineEdit):
        try:
            initial = target_edit.text().strip() or core.get_app_dir()
            path = QFileDialog.getExistingDirectory(self, "복사 대상 폴더 선택", initial)
            if path:
                target_edit.setText(path)
        except Exception as e:
            QMessageBox.warning(self, "경로 선택 오류", str(e))

    def _bump_ip_last(self, ip_widget, delta: int):
        try:
            ip_str = ip_widget.get().strip()
        except Exception:
            return

        parts = ip_str.split(".")
        if len(parts) != 4:
            return

        try:
            last = int(parts[-1])
        except ValueError:
            return

        last = max(0, min(255, last + delta))
        parts[-1] = str(last)
        ip_widget.set(".".join(parts))

    def _update_browser_widgets_state(self):
        enabled = self.chk_browser_enable.isChecked()
        self.rb_browser_iron.setEnabled(enabled)
        self.rb_browser_chrome.setEnabled(enabled)

    def _on_toggle_browser_enable(self):
        self._update_browser_widgets_state()
        if self.chk_browser_enable.isChecked():
            self._append_log("[브라우저 설정] 브라우저 설정 적용: 사용")
        else:
            self._append_log("[브라우저 설정] 브라우저 설정 적용: 해제")

    def _on_change_browser_mode(self):
        if self.rb_browser_iron.isChecked():
            self._append_log("[브라우저 설정] Iron 캐시/자동완성 끄기 선택")
        elif self.rb_browser_chrome.isChecked():
            self._append_log("[브라우저 설정] 크롬 자동완성 끄기 선택")

    def _update_ip_widgets_state(self):
        eth_on = self.chk_eth.isChecked()
        is_static = self.rb_ip_static.isChecked()
        rb_state = eth_on
        ip_state = eth_on and is_static

        self.rb_ip_static.setEnabled(rb_state)
        self.rb_ip_dhcp.setEnabled(rb_state)
        self.cmb_adapter.setEnabled(eth_on)
        self.btn_adapter_refresh.setEnabled(eth_on)
        self.lbl_adapter.setEnabled(eth_on)

        for w in (
            self.lbl_ip,
            self.lbl_mask,
            self.lbl_gw,
            self.lbl_dns1,
            self.lbl_dns2,
            self.ip_ip,
            self.ip_mask,
            self.ip_gw,
            self.ip_dns1,
            self.ip_dns2,
        ):
            w.setEnabled(ip_state)

        self.btn_ip_plus.setEnabled(ip_state)
        self.btn_ip_minus.setEnabled(ip_state)

    def _on_toggle_eth(self):
        self._update_ip_widgets_state()
        if self.chk_eth.isChecked():
            self._append_log("[IP 설정] 네트워크 어댑터 IP 적용: 사용")
        else:
            self._append_log("[IP 설정] 네트워크 어댑터 IP 적용: 해제")

    def _on_change_ip_mode(self):
        self._update_ip_widgets_state()
        if self.rb_ip_static.isChecked():
            self._append_log("[IP 설정] 모드 전환: 수동 IP 설정")
        else:
            self._append_log("[IP 설정] 모드 전환: 자동 IP 설정(자동으로 IP 주소 받기)")

    def _update_monitor_delete_days(self):
        try:
            year = int(self.cmb_monitor_del_year.currentText())
            month = int(self.cmb_monitor_del_month.currentText())
        except Exception:
            return

        _, last_day = calendar.monthrange(year, month)
        days = [f"{d:02d}" for d in range(1, last_day + 1)]
        current = self.cmb_monitor_del_day.currentText()
        self.cmb_monitor_del_day.clear()
        self.cmb_monitor_del_day.addItems(days)
        if current in days:
            self.cmb_monitor_del_day.setCurrentText(current)
        elif days:
            self.cmb_monitor_del_day.setCurrentText(days[-1])

    def _on_toggle_monitor(self):
        self._update_monitor_widgets_state()
        if self.chk_monitor.isChecked():
            self._append_log("[화면 설정] 화면 꺼짐 스케줄 적용: 사용")
        else:
            self._append_log("[화면 설정] 화면 꺼짐 스케줄 적용: 해제")

    def _update_monitor_widgets_state(self):
        enabled = self.chk_monitor.isChecked()
        for w in (
            self.lbl_monitor_start,
            self.lbl_monitor_start_h,
            self.lbl_monitor_start_m,
            self.lbl_monitor_end,
            self.lbl_monitor_end_h,
            self.lbl_monitor_end_m,
            self.lbl_monitor_delete,
            self.lbl_monitor_delete_y,
            self.lbl_monitor_delete_m,
            self.lbl_monitor_delete_d,
            self.cmb_monitor_start_h,
            self.cmb_monitor_start_m,
            self.cmb_monitor_end_h,
            self.cmb_monitor_end_m,
            self.cmb_monitor_del_year,
            self.cmb_monitor_del_month,
            self.cmb_monitor_del_day,
        ):
            w.setEnabled(enabled)

    def _update_copy_widgets_state(self):
        copy1_enabled = self.chk_copy1files.isChecked()
        copy2_enabled = self.chk_copy2files.isChecked()
        self.ent_copy1_dest.setEnabled(copy1_enabled)
        self.btn_copy1_dest.setEnabled(copy1_enabled)
        self.ent_copy2_dest.setEnabled(copy2_enabled)
        self.btn_copy2_dest.setEnabled(copy2_enabled)

    def _apply_defender_exclusion(self):
        try:
            app_dir = core.get_app_dir()
            exe_path = sys.executable if getattr(sys, "frozen", False) else os.path.join(core.app_base_dir(), "main.py")
            include_folder = False
            ok, msg = core.ensure_defender_exclusions(exe_path, app_dir, include_folder=include_folder)
            if ok:
                self._append_log("[OK] Defender 예외 등록 완료")
            else:
                self._append_log(f"[WARN] Defender 예외 등록 실패: {msg}")
        except Exception as e:
            self._append_log(f"[WARN] Defender 예외 처리 중 예외: {e}")

    def _select_all(self):
        for chk in (
            self.chk_scale,
            self.chk_volume,
            self.chk_toasts,
            self.chk_power,
            self.chk_wallpaper,
            self.chk_icons,
            self.chk_taskbar,
            self.chk_taskbar_unpin,
            self.chk_copy1files,
            self.chk_copy2files,
            self.chk_restart,
            self.chk_eth,
            self.chk_monitor,
            self.chk_browser_enable,
        ):
            chk.setChecked(True)
        self._update_ip_widgets_state()
        self._update_browser_widgets_state()
        self._update_copy_widgets_state()

    def _select_basic_all(self):
        for chk in self.basic_checks:
            chk.setChecked(True)

    def _clear_all(self):
        for chk in (
            self.chk_scale,
            self.chk_volume,
            self.chk_toasts,
            self.chk_power,
            self.chk_wallpaper,
            self.chk_icons,
            self.chk_taskbar,
            self.chk_taskbar_unpin,
            self.chk_copy1files,
            self.chk_copy2files,
            self.chk_restart,
            self.chk_eth,
            self.chk_monitor,
            self.chk_browser_enable,
        ):
            chk.setChecked(False)
        self._update_ip_widgets_state()
        self._update_browser_widgets_state()
        self._update_copy_widgets_state()

    def _save_ip_prefs_from_ui(self):
        core.save_ip_prefs(
            self.cmb_adapter.currentText().strip(),
            self.ip_ip.get(),
            self.ip_mask.get(),
            self.ip_gw.get(),
            self.ip_dns1.get(),
            self.ip_dns2.get(),
        )

    def _load_ip_prefs_into_ui(self):
        prefs = core.load_ip_prefs()
        if not prefs:
            return
        saved_ad = prefs.get("adapter") or ""
        if saved_ad:
            idx = self.cmb_adapter.findText(saved_ad)
            if idx >= 0:
                self.cmb_adapter.setCurrentIndex(idx)
        for widget, key in (
            (self.ip_ip, "ip"),
            (self.ip_mask, "mask"),
            (self.ip_gw, "gateway"),
            (self.ip_dns1, "dns1"),
            (self.ip_dns2, "dns2"),
        ):
            val = prefs.get(key) or ""
            if val:
                widget.set(val)

    def _save_ui_prefs_from_ui(self):
        checks = core.load_ui_prefs() or {}
        checks.update(
            {
                "scale": self.chk_scale.isChecked(),
                "volume": self.chk_volume.isChecked(),
                "toasts": self.chk_toasts.isChecked(),
                "power": self.chk_power.isChecked(),
                "wallpaper": self.chk_wallpaper.isChecked(),
                "icons": self.chk_icons.isChecked(),
                "taskbar": self.chk_taskbar.isChecked(),
                "taskbar_unpin": self.chk_taskbar_unpin.isChecked(),
                "copy1files": self.chk_copy1files.isChecked(),
                "copy2files": self.chk_copy2files.isChecked(),
                "restart": self.chk_restart.isChecked(),
                "eth": self.chk_eth.isChecked(),
                "monitor_sched": self.chk_monitor.isChecked(),
                "browser_enable": self.chk_browser_enable.isChecked(),
            }
        )

        if self.rb_browser_iron.isChecked():
            checks["browser_mode"] = "iron"
        elif self.rb_browser_chrome.isChecked():
            checks["browser_mode"] = "chrome"

        checks["chromium"] = checks.get("browser_enable") and checks.get("browser_mode") == "iron"
        checks["chrome"] = checks.get("browser_enable") and checks.get("browser_mode") == "chrome"
        checks["copy1_dest"] = self.ent_copy1_dest.text().strip()
        checks["copy2_dest"] = self.ent_copy2_dest.text().strip()

        checks["ip_mode"] = "static" if self.rb_ip_static.isChecked() else "dhcp"

        monitor_start = ""
        if self.cmb_monitor_start_h.currentText() and self.cmb_monitor_start_m.currentText():
            monitor_start = f"{self.cmb_monitor_start_h.currentText()}:{self.cmb_monitor_start_m.currentText()}"

        monitor_end = ""
        if self.cmb_monitor_end_h.currentText() and self.cmb_monitor_end_m.currentText():
            monitor_end = f"{self.cmb_monitor_end_h.currentText()}:{self.cmb_monitor_end_m.currentText()}"

        monitor_delete_at = ""
        if (
            self.cmb_monitor_del_year.currentText()
            and self.cmb_monitor_del_month.currentText()
            and self.cmb_monitor_del_day.currentText()
        ):
            monitor_delete_at = (
                f"{self.cmb_monitor_del_year.currentText()}-"
                f"{self.cmb_monitor_del_month.currentText()}-"
                f"{self.cmb_monitor_del_day.currentText()} 00:00"
            )

        checks["monitor_start"] = monitor_start
        checks["monitor_end"] = monitor_end
        checks["monitor_delete_at"] = monitor_delete_at
        core.save_ui_prefs(checks)

    def _load_ui_prefs_into_ui(self):
        checks = core.load_ui_prefs()
        if not checks:
            return
        mapping = [
            ("scale", self.chk_scale),
            ("volume", self.chk_volume),
            ("toasts", self.chk_toasts),
            ("power", self.chk_power),
            ("wallpaper", self.chk_wallpaper),
            ("icons", self.chk_icons),
            ("taskbar", self.chk_taskbar),
            ("taskbar_unpin", self.chk_taskbar_unpin),
            ("copy1files", self.chk_copy1files),
            ("copy2files", self.chk_copy2files),
            ("restart", self.chk_restart),
            ("eth", self.chk_eth),
            ("monitor_sched", self.chk_monitor),
            ("browser_enable", self.chk_browser_enable),
        ]
        for key, chk in mapping:
            if key in checks:
                chk.setChecked(bool(checks[key]))

        mode = checks.get("browser_mode")
        if isinstance(mode, str) and mode in ("iron", "chrome"):
            if mode == "iron":
                self.rb_browser_iron.setChecked(True)
            else:
                self.rb_browser_chrome.setChecked(True)
        else:
            if checks.get("chromium"):
                self.rb_browser_iron.setChecked(True)
                self.chk_browser_enable.setChecked(True)
            elif checks.get("chrome"):
                self.rb_browser_chrome.setChecked(True)
                self.chk_browser_enable.setChecked(True)

        if "copy1files" not in checks and "copyfiles" in checks:
            self.chk_copy1files.setChecked(bool(checks.get("copyfiles")))

        copy1_dest = checks.get("copy1_dest", checks.get("copy_dest"))
        if isinstance(copy1_dest, str):
            self.ent_copy1_dest.setText(copy1_dest)

        copy2_dest = checks.get("copy2_dest")
        if isinstance(copy2_dest, str):
            self.ent_copy2_dest.setText(copy2_dest)

        mode = checks.get("ip_mode")
        if isinstance(mode, str) and mode in ("static", "dhcp"):
            if mode == "static":
                self.rb_ip_static.setChecked(True)
            else:
                self.rb_ip_dhcp.setChecked(True)

        ms = checks.get("monitor_start", "")
        if isinstance(ms, str) and ":" in ms:
            hh, mm = ms.split(":", 1)
            self.cmb_monitor_start_h.setCurrentText(f"{int(hh):02d}")
            self.cmb_monitor_start_m.setCurrentText(f"{int(mm):02d}")

        me = checks.get("monitor_end", "")
        if isinstance(me, str) and ":" in me:
            hh, mm = me.split(":", 1)
            self.cmb_monitor_end_h.setCurrentText(f"{int(hh):02d}")
            self.cmb_monitor_end_m.setCurrentText(f"{int(mm):02d}")

        md = checks.get("monitor_delete_at", "")
        if isinstance(md, str):
            if " " in md:
                date_part, _time_part = md.split(" ", 1)
            else:
                date_part = md

            if isinstance(date_part, str) and date_part.count("-") == 2:
                y, mo, d = date_part.split("-", 2)
                self.cmb_monitor_del_year.setCurrentText(y)
                self.cmb_monitor_del_month.setCurrentText(mo)
                self._update_monitor_delete_days()
                self.cmb_monitor_del_day.setCurrentText(d)

        self._update_ip_widgets_state()
        self._update_browser_widgets_state()

    def _refresh_monitor_status(self, sync_checkbox: bool = True):
        try:
            enabled = core.is_monitor_tasks_enabled()
        except Exception:
            enabled = None

        if sync_checkbox:
            if enabled is True:
                self.chk_monitor.setChecked(True)
            elif enabled is False:
                self.chk_monitor.setChecked(False)

        if enabled is True:
            text = "현재 상태 : 가동 중(스케줄러 등록됨)"
        elif enabled is False:
            text = "현재 상태 : 꺼짐 (스케줄러 없음)"
        else:
            text = "현재 상태 : 확인 실패 (스케줄러 쿼리 오류)"
        self.lbl_monitor_status.setText(text)

    def _on_delete_monitor_schedule(self):
        try:
            core.delete_monitor_tasks()
            self._append_log("[OK] 화면 꺼짐 스케줄러 작업을 삭제했습니다.")
        except Exception as e:
            self._append_log(f"[WARN] 화면 꺼짐 스케줄러 작업 삭제 실패: {e}")

        self._refresh_monitor_status(sync_checkbox=False)

    def _on_run(self):
        if self.thread and self.thread.is_alive():
            return

        self.txt.clear()
        self._append_log("작업을 시작합니다..")
        self.btn_run.setEnabled(False)
        self.btn_stop.setEnabled(True)

        try:
            self._save_ip_prefs_from_ui()
        except Exception:
            pass
        try:
            self._save_ui_prefs_from_ui()
        except Exception:
            pass

        need_reboot = self.chk_scale.isChecked()
        self.runner = core.TaskRunner(self._append_log)

        browser_enabled = self.chk_browser_enable.isChecked()
        browser_mode = "iron" if self.rb_browser_iron.isChecked() else "chrome"
        do_chromium = browser_enabled and (browser_mode == "iron")
        do_chrome = browser_enabled and (browser_mode == "chrome")

        monitor_start = ""
        if self.cmb_monitor_start_h.currentText() and self.cmb_monitor_start_m.currentText():
            monitor_start = f"{self.cmb_monitor_start_h.currentText()}:{self.cmb_monitor_start_m.currentText()}"

        monitor_end = ""
        if self.cmb_monitor_end_h.currentText() and self.cmb_monitor_end_m.currentText():
            monitor_end = f"{self.cmb_monitor_end_h.currentText()}:{self.cmb_monitor_end_m.currentText()}"

        monitor_delete_at = ""
        if (
            self.cmb_monitor_del_year.currentText()
            and self.cmb_monitor_del_month.currentText()
            and self.cmb_monitor_del_day.currentText()
        ):
            monitor_delete_at = (
                f"{self.cmb_monitor_del_year.currentText()}-"
                f"{self.cmb_monitor_del_month.currentText()}-"
                f"{self.cmb_monitor_del_day.currentText()} 00:00"
            )

        args = (
            self.chk_scale.isChecked(),
            self.chk_volume.isChecked(),
            self.chk_toasts.isChecked(),
            self.chk_power.isChecked(),
            self.chk_wallpaper.isChecked(),
            self.chk_icons.isChecked(),
            do_chromium,
            do_chrome,
            self.chk_taskbar.isChecked(),
            self.chk_taskbar_unpin.isChecked(),
            self.chk_restart.isChecked(),
            self.chk_monitor.isChecked(),
            monitor_start,
            monitor_end,
            monitor_delete_at,
            self.chk_eth.isChecked(),
            "static" if self.rb_ip_static.isChecked() else "dhcp",
            self.cmb_adapter.currentText().strip(),
            self.ip_ip.get(),
            self.ip_mask.get(),
            self.ip_gw.get(),
            self.ip_dns1.get(),
            self.ip_dns2.get(),
            self.chk_copy1files.isChecked(),
            self.ent_copy1_dest.text().strip(),
            self.chk_copy2files.isChecked(),
            self.ent_copy2_dest.text().strip(),
        )

        def target():
            try:
                self.runner.run_selected(*args)
            except Exception as e:
                self._append_log("치명적 오류: " + repr(e))
                self._append_log(traceback.format_exc())
            finally:
                self.log_emitter.finished.emit(need_reboot)

        self.thread = threading.Thread(target=target, daemon=True)
        self.thread.start()

    def _finalize_after_run(self, need_reboot: bool):
        self.btn_run.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.thread = None
        self.runner = None
        self._append_log("작업이 완료되었습니다.")
        self._refresh_monitor_status(sync_checkbox=False)
        self._prompt_reboot(need_reboot)

    def _on_stop(self):
        if self.runner:
            self.runner.stop()
        self.btn_stop.setEnabled(False)
        self._append_log("중지 요청됨. 현재 실행 중인 작업이 끝나면 중지됩니다.")

    def _reboot_now(self):
        self._append_log("재부팅을 진행합니다..")
        try:
            subprocess.run(["shutdown", "/r", "/t", "0"], check=False)
        except Exception as e:
            self._append_log(f"[WARN] 재부팅 명령 실패: {e}")

    def _prompt_reboot(self, need_reboot: bool):
        if not need_reboot:
            return
        res = QMessageBox.question(
            self,
            "재부팅",
            "설정을 완료하기 위하여 재부팅을 진행합니다",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if res == QMessageBox.Yes:
            self._reboot_now()
