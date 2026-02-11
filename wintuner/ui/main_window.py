import os
import sys
import threading
import subprocess
import traceback
import datetime
import calendar
import ctypes
import ctypes.wintypes

from PySide6.QtCore import Qt, QObject, Signal, QTimer, QEvent
from PySide6.QtGui import QIcon, QIntValidator, QWindow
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
)

from wintuner import core


class LogEmitter(QObject):
    message = Signal(str)


class IPInput(QWidget):
    def __init__(self, parent=None, width=38):
        super().__init__(parent)
        self.parts = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        for idx in range(4):
            edit = QLineEdit(self)
            edit.setFixedWidth(width)
            edit.setMaxLength(3)
            edit.setAlignment(Qt.AlignCenter)
            edit.setValidator(QIntValidator(0, 255, self))
            edit.textChanged.connect(lambda text, i=idx: self._auto_advance(i, text))
            layout.addWidget(edit)
            self.parts.append(edit)
            if idx < 3:
                layout.addWidget(QLabel(".", self))

    def _auto_advance(self, idx, text):
        if len(text) >= 3 and idx < len(self.parts) - 1:
            nxt = self.parts[idx + 1]
            nxt.setFocus()
            nxt.selectAll()

    def get(self) -> str:
        vals = [p.text().strip() for p in self.parts]
        if all(v == "" for v in vals):
            return ""
        if any(v == "" for v in vals):
            return ""
        return ".".join(vals)

    def set(self, value: str):
        vals = (value.split(".") + ["", "", "", ""])[:4]
        for i, edit in enumerate(self.parts):
            v = vals[i].strip()
            edit.setText(v if (v.isdigit() and int(v) <= 255) else "")


class WinTunerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.runner = None
        self.thread = None
        self.log_emitter = LogEmitter()
        self.log_emitter.message.connect(self._append_log_ui)

        self.setWindowTitle("WinTuner - Windows 설정 도구 (유플러스시스템)")
        self.setMinimumSize(700, 850)
        self.resize(700, 850)

        self._build_widgets()
        self._refresh_adapters()
        self._load_ip_prefs_into_ui()
        self._load_ui_prefs_into_ui()
        self._update_ip_widgets_state()
        self._update_browser_widgets_state()
        self._update_copy_widgets_state()
        self._update_monitor_widgets_state()
        self._refresh_monitor_status(sync_checkbox=True)
        QTimer.singleShot(200, self._on_run_wub)

        QTimer.singleShot(200, self._apply_defender_exclusion)

    def _build_widgets(self):
        central = QWidget(self)
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        top_row = QHBoxLayout()
        root.addLayout(top_row)

        left_col = QVBoxLayout()
        right_col = QVBoxLayout()
        top_row.addLayout(left_col, 1)
        top_row.addLayout(right_col, 1)

        wub_box = QGroupBox("윈도우 업데이트 설정", self)
        wub_layout = QVBoxLayout(wub_box)
        wub_layout.setContentsMargins(0, 0, 0, 0)
        wub_layout.setSpacing(5)
        self.wub_host = QWidget(wub_box)
        self.wub_host.setMinimumSize(520, 260)
        self.wub_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.wub_host_layout = QVBoxLayout(self.wub_host)
        self.wub_host_layout.setContentsMargins(0, 0, 0, 0)
        self.wub_host_layout.setSpacing(0)
        self.wub_host.installEventFilter(self)
        wub_layout.addWidget(self.wub_host)
        self._wub_proc = None
        self._wub_container = None
        self._wub_window = None
        left_col.addWidget(wub_box)

        basic_box = QGroupBox("윈도우 기본 설정", self)
        basic_layout = QVBoxLayout(basic_box)
        self.chk_scale = QCheckBox("디스플레이 배율 100%", basic_box)
        self.chk_volume = QCheckBox("마스터 볼륨 0 (음소거)", basic_box)
        self.chk_toasts = QCheckBox("전체 알림 끄기", basic_box)
        self.chk_power = QCheckBox("화면 자동 꺼짐 / 덮개 동작 끄기", basic_box)
        self.chk_wallpaper = QCheckBox("바탕화면 배경 설정 (단색 / 검정)", basic_box)
        self.chk_icons = QCheckBox("바탕화면 기본 아이콘 숨김, 폴더 및 파일 삭제", basic_box)
        self.chk_taskbar = QCheckBox("작업표시줄 검색 / 뉴스(위젯) / 작업 보기 숨김", basic_box)
        self.chk_taskbar_unpin = QCheckBox("작업표시줄 바로가기 전부 삭제", basic_box)
        self.chk_restart = QCheckBox("윈도우 탐색기(Explorer) 재시작", basic_box)
        for chk in (
            self.chk_scale,
            self.chk_volume,
            self.chk_toasts,
            self.chk_power,
            self.chk_wallpaper,
            self.chk_icons,
            self.chk_taskbar,
            self.chk_taskbar_unpin,
            self.chk_restart,
        ):
            chk.setChecked(True)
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
        self.chk_copyfiles = QCheckBox("copy 폴더의 모든 파일을 복사 위치에 붙여넣기(덮어쓰기)", copy_box)
        self.chk_copyfiles.setChecked(True)
        self.chk_copyfiles.stateChanged.connect(self._update_copy_widgets_state)
        copy_layout.addWidget(self.chk_copyfiles, 0, 0, 1, 3)
        copy_layout.addWidget(QLabel("복사 위치", copy_box), 1, 0)
        self.ent_copy_dest = QLineEdit(copy_box)
        self.btn_copy_dest = QPushButton("📁", copy_box)
        self.btn_copy_dest.setFixedSize(26, 26)
        f = self.btn_copy_dest.font()
        f.setPointSize(f.pointSize() + 4)
        self.btn_copy_dest.setFont(f)
        self.btn_copy_dest.setStyleSheet("QPushButton { padding: 0px 0px 3px 0px; }")
        self.btn_copy_dest.clicked.connect(self._choose_copy_dest)
        copy_layout.addWidget(self.ent_copy_dest, 1, 1)
        copy_layout.addWidget(self.btn_copy_dest, 1, 2)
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
        time_layout.addWidget(QLabel("시작 시간 :", time_group), 0, 0)
        self.cmb_monitor_start_h = QComboBox(time_group)
        self.cmb_monitor_start_h.addItems(hours)
        self.cmb_monitor_start_h.setCurrentText("23")
        self.cmb_monitor_start_h.setFixedWidth(70)
        self.cmb_monitor_start_h.setEditable(True)
        self.cmb_monitor_start_h.lineEdit().setReadOnly(True)
        self.cmb_monitor_start_h.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_start_m = QComboBox(time_group)
        self.cmb_monitor_start_m.addItems(minutes)
        self.cmb_monitor_start_m.setCurrentText("00")
        self.cmb_monitor_start_m.setFixedWidth(70)
        self.cmb_monitor_start_m.setEditable(True)
        self.cmb_monitor_start_m.lineEdit().setReadOnly(True)
        self.cmb_monitor_start_m.lineEdit().setAlignment(Qt.AlignRight)
        time_layout.addWidget(self.cmb_monitor_start_h, 0, 1)
        lbl_start_h = QLabel("시", time_group)
        lbl_start_h.setFixedWidth(20)
        time_layout.addWidget(lbl_start_h, 0, 2)
        time_layout.addWidget(self.cmb_monitor_start_m, 0, 3)
        lbl_start_m = QLabel("분", time_group)
        lbl_start_m.setFixedWidth(20)
        time_layout.addWidget(lbl_start_m, 0, 4)

        time_layout.addWidget(QLabel("종료 시간 :", time_group), 1, 0)
        self.cmb_monitor_end_h = QComboBox(time_group)
        self.cmb_monitor_end_h.addItems(hours)
        self.cmb_monitor_end_h.setCurrentText("07")
        self.cmb_monitor_end_h.setFixedWidth(70)
        self.cmb_monitor_end_h.setEditable(True)
        self.cmb_monitor_end_h.lineEdit().setReadOnly(True)
        self.cmb_monitor_end_h.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_end_m = QComboBox(time_group)
        self.cmb_monitor_end_m.addItems(minutes)
        self.cmb_monitor_end_m.setCurrentText("00")
        self.cmb_monitor_end_m.setFixedWidth(70)
        self.cmb_monitor_end_m.setEditable(True)
        self.cmb_monitor_end_m.lineEdit().setReadOnly(True)
        self.cmb_monitor_end_m.lineEdit().setAlignment(Qt.AlignRight)
        time_layout.addWidget(self.cmb_monitor_end_h, 1, 1)
        lbl_end_h = QLabel("시", time_group)
        lbl_end_h.setFixedWidth(20)
        time_layout.addWidget(lbl_end_h, 1, 2)
        time_layout.addWidget(self.cmb_monitor_end_m, 1, 3)
        lbl_end_m = QLabel("분", time_group)
        lbl_end_m.setFixedWidth(20)
        time_layout.addWidget(lbl_end_m, 1, 4)

        time_layout.addWidget(QLabel("삭제 일시 :", time_group), 2, 0)
        today = datetime.date.today()
        years = [str(today.year + i) for i in range(0, 6)]
        months = [f"{m:02d}" for m in range(1, 13)]
        self.cmb_monitor_del_year = QComboBox(time_group)
        self.cmb_monitor_del_year.addItems(years)
        self.cmb_monitor_del_year.setCurrentText(str(today.year))
        self.cmb_monitor_del_year.setFixedWidth(70)
        self.cmb_monitor_del_year.setEditable(True)
        self.cmb_monitor_del_year.lineEdit().setReadOnly(True)
        self.cmb_monitor_del_year.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_del_month = QComboBox(time_group)
        self.cmb_monitor_del_month.addItems(months)
        self.cmb_monitor_del_month.setCurrentText(f"{today.month:02d}")
        self.cmb_monitor_del_month.setFixedWidth(70)
        self.cmb_monitor_del_month.setEditable(True)
        self.cmb_monitor_del_month.lineEdit().setReadOnly(True)
        self.cmb_monitor_del_month.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_del_day = QComboBox(time_group)
        self.cmb_monitor_del_day.setCurrentText(f"{today.day:02d}")
        self.cmb_monitor_del_day.setFixedWidth(70)
        self.cmb_monitor_del_day.setEditable(True)
        self.cmb_monitor_del_day.lineEdit().setReadOnly(True)
        self.cmb_monitor_del_day.lineEdit().setAlignment(Qt.AlignRight)
        self.cmb_monitor_del_year.currentIndexChanged.connect(self._update_monitor_delete_days)
        self.cmb_monitor_del_month.currentIndexChanged.connect(self._update_monitor_delete_days)
        self._update_monitor_delete_days()
        time_layout.addWidget(self.cmb_monitor_del_year, 2, 1)
        time_layout.addWidget(QLabel("년", time_group), 2, 2)
        time_layout.addWidget(self.cmb_monitor_del_month, 2, 3)
        time_layout.addWidget(QLabel("월", time_group), 2, 4)
        time_layout.addWidget(self.cmb_monitor_del_day, 2, 5)
        time_layout.addWidget(QLabel("일", time_group), 2, 6)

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
        adapter_layout = QGridLayout(adapter_group)
        adapter_layout.setHorizontalSpacing(10)
        adapter_layout.setVerticalSpacing(10)
        for col in range(8):
            adapter_layout.setColumnStretch(col, 0)
        for col in range(1, 7):
            adapter_layout.setColumnStretch(col, 1)
        adapter_layout.setColumnStretch(7, 1)

        adapter_layout.addWidget(QLabel("어댑터 선택", adapter_group), 0, 0)
        self.cmb_adapter = QComboBox(adapter_group)
        self.cmb_adapter.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.btn_adapter_refresh = QPushButton("⟳", adapter_group)
        self.btn_adapter_refresh.setToolTip("새로고침")
        self.btn_adapter_refresh.setFixedHeight(26)
        self.btn_adapter_refresh.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        f = self.btn_adapter_refresh.font()
        f.setPointSize(f.pointSize() + 7)
        self.btn_adapter_refresh.setFont(f)
        self.btn_adapter_refresh.setStyleSheet("QPushButton { padding: 0px 0px 5px 0px; }")
        self.btn_adapter_refresh.clicked.connect(self._refresh_adapters)
        adapter_layout.addWidget(self.cmb_adapter, 0, 1, 1, 3)
        adapter_layout.addWidget(self.btn_adapter_refresh, 0, 4)

        adapter_layout.addWidget(QLabel("IP Address", adapter_group), 1, 0)
        self.ip_ip = IPInput(adapter_group)
        self.btn_ip_plus = QPushButton("+1", adapter_group)
        self.btn_ip_minus = QPushButton("-1", adapter_group)
        for btn in (self.btn_ip_plus, self.btn_ip_minus):
            btn.setFixedWidth(46)
            btn.setFixedHeight(24)
        self.btn_ip_plus.clicked.connect(lambda: self._bump_ip_last(self.ip_ip, 1))
        self.btn_ip_minus.clicked.connect(lambda: self._bump_ip_last(self.ip_ip, -1))
        adapter_layout.addWidget(self.ip_ip, 1, 1)
        adapter_layout.addWidget(self.btn_ip_plus, 1, 2)
        adapter_layout.addWidget(self.btn_ip_minus, 1, 3)

        adapter_layout.addWidget(QLabel("Subnet Mask", adapter_group), 2, 0)
        self.ip_mask = IPInput(adapter_group)
        adapter_layout.addWidget(self.ip_mask, 2, 1)

        adapter_layout.addWidget(QLabel("Gateway", adapter_group), 3, 0)
        self.ip_gw = IPInput(adapter_group)
        adapter_layout.addWidget(self.ip_gw, 3, 1)

        adapter_layout.addWidget(QLabel("DNS1", adapter_group), 4, 0)
        self.ip_dns1 = IPInput(adapter_group)
        adapter_layout.addWidget(self.ip_dns1, 4, 1)

        adapter_layout.addWidget(QLabel("DNS2", adapter_group), 5, 0)
        self.ip_dns2 = IPInput(adapter_group)
        adapter_layout.addWidget(self.ip_dns2, 5, 1)

        net_layout.addWidget(adapter_group)
        right_col.addWidget(net_box)
        right_col.addStretch(1)

        btn_row = QHBoxLayout()
        self.btn_select_all = QPushButton("전체 선택", self)
        self.btn_clear_all = QPushButton("전체 해제", self)
        self.btn_run = QPushButton("적용 실행", self)
        self.btn_stop = QPushButton("중지", self)
        self.btn_stop.setEnabled(False)
        self.btn_select_all.clicked.connect(self._select_all)
        self.btn_clear_all.clicked.connect(self._clear_all)
        self.btn_run.clicked.connect(self._on_run)
        self.btn_stop.clicked.connect(self._on_stop)
        btn_row.addWidget(self.btn_select_all)
        btn_row.addWidget(self.btn_clear_all)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_run)
        btn_row.addWidget(self.btn_stop)
        root.addLayout(btn_row)

        log_box = QGroupBox("로그", self)
        log_layout = QVBoxLayout(log_box)
        self.txt = QPlainTextEdit(log_box)
        self.txt.setReadOnly(True)
        log_layout.addWidget(self.txt)
        root.addWidget(log_box, 1)

    def _append_log(self, text):
        self.log_emitter.message.emit(text)

    def _append_log_ui(self, text):
        self.txt.appendPlainText(text)

    def _on_run_wub(self):
        if self._wub_proc and self._wub_proc.poll() is None:
            self._attach_wub_window()
            return

        app_dir = core.get_app_dir()
        wub_path = os.path.join(app_dir, "data", "Wub", "Wub_x64.exe")
        if not os.path.exists(wub_path):
            QMessageBox.warning(self, "Wub 실행", f"Wub_x64.exe를 찾을 수 없습니다: {wub_path}")
            return
        try:
            if not self._is_windows_admin():
                self._run_wub_elevated(wub_path)
                return
            self._wub_proc = subprocess.Popen([wub_path], shell=False)
            self._append_log(f"[OK] Wub 실행: {wub_path}")
        except Exception as e:
            if "740" in str(e):
                self._run_wub_elevated(wub_path)
                return
            QMessageBox.warning(self, "Wub 실행", f"Wub 실행 실패: {e}")
            return

        self._attach_wub_window()

    def _attach_wub_window(self):
        if not self._wub_proc:
            return
        pid = self._wub_proc.pid
        if not pid:
            return

        def try_attach():
            hwnd = self._find_window_by_pid(pid)
            if not hwnd:
                return False
            if self._wub_container:
                self._wub_container.setParent(None)
            self._wub_window = QWindow.fromWinId(hwnd)
            self._wub_container = QWidget.createWindowContainer(self._wub_window, self.wub_host)
            self._wub_container.setFocusPolicy(Qt.NoFocus)
            self.wub_host_layout.addWidget(self._wub_container)
            self._prepare_wub_embed(hwnd)
            return True

        self._poll_until_attached(try_attach, retries=20, interval_ms=300)

    def _poll_until_attached(self, fn, retries: int, interval_ms: int):
        if fn():
            return
        if retries <= 0:
            return
        QTimer.singleShot(interval_ms, lambda: self._poll_until_attached(fn, retries - 1, interval_ms))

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

    def _prepare_wub_embed(self, hwnd: int):
        user32 = ctypes.windll.user32
        GWL_STYLE = -16
        WS_CHILD = 0x40000000
        WS_CAPTION = 0x00C00000
        WS_THICKFRAME = 0x00040000
        WS_MINIMIZEBOX = 0x00020000
        WS_MAXIMIZEBOX = 0x00010000
        WS_SYSMENU = 0x00080000

        try:
            rect = ctypes.wintypes.RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                w = max(300, rect.right - rect.left)
                h = max(200, rect.bottom - rect.top)
                self.wub_host.setMinimumSize(w, h)
                self.wub_host.setFixedHeight(h)
                self.wub_host.resize(w, h)
        except Exception:
            pass

        try:
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            style |= WS_CHILD
            style &= ~(WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)
            user32.SetWindowLongW(hwnd, GWL_STYLE, style)
            user32.ShowWindow(hwnd, 5)
        except Exception:
            pass

        self._resize_wub_hwnd()
        if self._wub_container:
            self._wub_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self._wub_container.show()

    def _resize_wub_hwnd(self):
        if not self._wub_window:
            return
        hwnd = int(self._wub_window.winId())
        if not hwnd:
            return
        user32 = ctypes.windll.user32
        w = max(1, self.wub_host.width())
        h = max(1, self.wub_host.height())
        user32.MoveWindow(hwnd, 0, 0, w, h, True)

    def eventFilter(self, obj, event):
        if obj is self.wub_host and event.type() == QEvent.Resize:
            self._resize_wub_hwnd()
        return super().eventFilter(obj, event)

    def _is_windows_admin(self) -> bool:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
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

    def _choose_copy_dest(self):
        try:
            initial = self.ent_copy_dest.text().strip() or core.get_app_dir()
            path = QFileDialog.getExistingDirectory(self, "복사 대상 폴더 선택", initial)
            if path:
                self.ent_copy_dest.setText(path)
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

        for w in (self.ip_ip, self.ip_mask, self.ip_gw, self.ip_dns1, self.ip_dns2):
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
        enabled = self.chk_copyfiles.isChecked()
        self.ent_copy_dest.setEnabled(enabled)
        self.btn_copy_dest.setEnabled(enabled)

    def _apply_defender_exclusion(self):
        try:
            app_dir = core.get_app_dir()
            exe_path = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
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
            self.chk_copyfiles,
            self.chk_restart,
            self.chk_eth,
            self.chk_monitor,
            self.chk_browser_enable,
        ):
            chk.setChecked(True)
        self._update_ip_widgets_state()
        self._update_browser_widgets_state()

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
            self.chk_copyfiles,
            self.chk_restart,
            self.chk_eth,
            self.chk_monitor,
            self.chk_browser_enable,
        ):
            chk.setChecked(False)
        self._update_ip_widgets_state()
        self._update_browser_widgets_state()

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
                "copyfiles": self.chk_copyfiles.isChecked(),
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
        checks["copy_dest"] = self.ent_copy_dest.text().strip()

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
            ("copyfiles", self.chk_copyfiles),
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

        val = checks.get("copy_dest")
        if isinstance(val, str):
            self.ent_copy_dest.setText(val)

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
            self.chk_copyfiles.isChecked(),
            self.ent_copy_dest.text().strip(),
        )

        def target():
            try:
                self.runner.run_selected(*args)
            except Exception as e:
                self._append_log("치명적 오류: " + repr(e))
                self._append_log(traceback.format_exc())
            finally:
                QTimer.singleShot(0, lambda: self._finalize_after_run(need_reboot))

        self.thread = threading.Thread(target=target, daemon=True)
        self.thread.start()

    def _finalize_after_run(self, need_reboot: bool):
        self.btn_run.setEnabled(True)
        self.btn_stop.setEnabled(False)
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


