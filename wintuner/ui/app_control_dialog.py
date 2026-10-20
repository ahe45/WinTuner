from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from wintuner.core.app_control import AppControl


def create_app_control_service():
    # Manual testing on a recovery-equipped PC is authorized. Core preflight,
    # runtime verification and independent recovery remain mandatory.
    return AppControl(validation_mode=True)


class PolicyWorker(QThread):
    result = Signal(object)
    error = Signal(str)

    def __init__(self, function, parent):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.result.emit(self.function())
        except Exception as exc:
            self.error.emit(str(exc))
        finally:
            self.function = None


class AppControlDialog(QDialog):
    status_changed = Signal(str)

    def __init__(self, parent=None, service=None):
        super().__init__(parent)
        self.service = service or create_app_control_service()
        self.worker = None
        self.current_status = None
        self.setWindowTitle("설치프로그램 실행 차단")
        self.setFixedWidth(540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(16)
        self.status_label = QLabel("현재 상태 확인 중…")
        self.status_label.setStyleSheet("font-size: 20px; font-weight: 600;")
        layout.addWidget(self.status_label)
        self.details = QLabel()
        self.details.setTextFormat(Qt.PlainText)
        self.details.setWordWrap(True)
        layout.addWidget(self.details)
        info = QLabel(
            "이 PC의 모든 사용자에게 적용됩니다. 관리자와 새로 만든 계정도 포함됩니다.\n\n"
            "Windows와 기본 설치 폴더의 프로그램은 계속 사용할 수 있습니다. "
            "그 밖의 위치에 있는 실행파일과 MSI 설치를 제한합니다.\n\n"
            "포터블 프로그램도 제한될 수 있습니다. 필요한 설치·업데이트를 할 때는 차단을 꺼 주세요."
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        row = QHBoxLayout()
        self.enable_button = QPushButton("차단 켜기")
        self.enable_button.setObjectName("AccentButton")
        self.disable_button = QPushButton("차단 끄기")
        self.enable_button.setMinimumHeight(40)
        self.disable_button.setMinimumHeight(40)
        self.enable_button.clicked.connect(self.enable)
        self.disable_button.clicked.connect(self.disable)
        row.addWidget(self.enable_button)
        row.addWidget(self.disable_button)
        layout.addLayout(row)
        self.error_output = QPlainTextEdit()
        self.error_output.setObjectName("LogText")
        self.error_output.setReadOnly(True)
        self.error_output.setMaximumHeight(110)
        self.error_output.hide()
        layout.addWidget(self.error_output)
        self.activity = QLabel()
        self.activity.setWordWrap(True)
        layout.addWidget(self.activity)
        footer = QHBoxLayout()
        self.refresh_button = QPushButton("상태 확인")
        self.refresh_button.clicked.connect(self.refresh)
        self.close_button = QPushButton("닫기")
        self.close_button.clicked.connect(self.reject)
        footer.addWidget(self.refresh_button)
        footer.addStretch(1)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        self.controls = (self.enable_button, self.disable_button, self.refresh_button, self.close_button)
        self.refresh()

    def _start(self, label, function):
        if self.worker is not None:
            return
        for control in self.controls:
            control.setEnabled(False)
        self.activity.setText(label)
        self.error_output.hide()
        worker = PolicyWorker(function, self)
        self.worker = worker
        worker.result.connect(self._show_status)
        worker.error.connect(self._error)
        worker.finished.connect(self._finished)
        worker.start()

    def _finished(self):
        worker = self.worker
        self.worker = None
        if worker:
            worker.result.disconnect()
            worker.error.disconnect()
            worker.finished.disconnect()
            worker.deleteLater()
        self.refresh_button.setEnabled(True)
        self.close_button.setEnabled(True)
        status = self.current_status
        self.enable_button.setEnabled(bool(status and status["can_enable"]))
        self.disable_button.setEnabled(bool(status and status["restore_available"]))
        self.activity.setText("")

    def _error(self, message):
        self.current_status = None
        self.status_label.setText("상태 확인 필요")
        self.details.setText("작업을 완료하지 못했습니다. 상태 확인을 눌러 다시 확인하세요.")
        self.error_output.setPlainText(message)
        self.error_output.show()
        self.status_changed.emit("상태 확인 필요")
        self.adjustSize()

    def _show_status(self, status):
        self.current_status = status
        self.status_label.setText(status["title"])
        self.details.setText(status["details"])
        self.status_changed.emit(status["title"])
        if status.get("operation_error"):
            self.error_output.setPlainText(status["operation_error"])
            self.error_output.show()
        self.adjustSize()

    def _run_action(self, action):
        try:
            return action()
        except Exception as exc:
            # Show the verified post-failure state, including a working recovery
            # button, instead of discarding it and requiring a manual refresh.
            status = self.service.status()
            status["operation_error"] = str(exc)
            return status

    def refresh(self):
        self._start("현재 상태를 확인하고 있습니다…", self.service.status)

    def enable(self):
        self._start("복원 경로를 확인하고 차단을 켜고 있습니다…", lambda: self._run_action(self.service.enable))

    def disable(self):
        self._start("차단을 끄고 실제 실행 여부를 확인하고 있습니다…", lambda: self._run_action(self.service.restore))

    def reject(self):
        if self.worker is None:
            super().reject()

    def closeEvent(self, event):
        if self.worker is not None:
            event.ignore()
        else:
            super().closeEvent(event)


def open_app_control(window):
    dialog = AppControlDialog(window)
    dialog.status_changed.connect(lambda title: window.lbl_app_control_status.setText(title))
    dialog.exec()
    dialog.deleteLater()
