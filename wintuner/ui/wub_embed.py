import os
import subprocess

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from wintuner import core
from wintuner.ui import wub_winapi


WUB_HOST_MIN_WIDTH = wub_winapi.WUB_HOST_MIN_WIDTH
WUB_HOST_HEIGHT = 170


class WubEmbedController:
    def __init__(self, parent, host, status_label, log_fn):
        self.parent = parent
        self.host = host
        self.status_label = status_label
        self.log = log_fn
        self.proc = None
        self.hwnd = None
        self.path = None
        self.embed_token = 0
        self.embedded = False
        self._closing = False
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

    def run(self) -> None:
        if self._closing:
            return
        if self.host is None:
            self._run_external()
            return
        if self.proc and self.proc.poll() is None:
            if self.hwnd and (self.embedded or self._is_embedded(self.hwnd)):
                self.embedded = True
                self.status_label.setText("Windows Update Blocker 임베드됨")
                return
            self._attach_window()
            return

        app_dir = core.get_app_dir()
        wub_path = os.path.join(app_dir, "data", "Wub", "Wub_x64.exe")
        self.path = wub_path
        if not os.path.exists(wub_path):
            self.status_label.setText("설정 도구를 찾을 수 없음")
            QMessageBox.warning(self.parent, "Wub 실행", f"Wub_x64.exe를 찾을 수 없습니다: {wub_path}")
            return
        try:
            if not self._is_windows_admin():
                if self._ensure_admin_for_embed():
                    return
                self.status_label.setText("관리자 권한 필요")
                QMessageBox.warning(self.parent, "Wub 실행", "Wub 임베드를 위해 관리자 권한이 필요합니다.")
                return
            self.proc = subprocess.Popen([wub_path], shell=False, cwd=os.path.dirname(wub_path))
            self.hwnd = None
            self.embedded = False
            self.status_label.setText("Windows Update Blocker 실행 중...")
            self.log(f"[OK] Wub 실행: {wub_path}")
        except Exception as exc:
            if "740" in str(exc):
                if self._ensure_admin_for_embed():
                    return
                self.status_label.setText("관리자 권한 필요")
                QMessageBox.warning(self.parent, "Wub 실행", "Wub 임베드를 위해 관리자 권한이 필요합니다.")
                return
            self.status_label.setText("설정 도구 실행 실패")
            QMessageBox.warning(self.parent, "Wub 실행", f"Wub 실행 실패: {exc}")
            return

        self._attach_window()

    def handle_event_filter(self, obj, event) -> bool:
        if obj is self.host and event.type() == QEvent.Resize:
            self.resize_hwnd()
        return False

    def resize_hwnd(self) -> None:
        if self.host is None or not self.hwnd:
            return
        hwnd = int(self.hwnd)
        if not hwnd:
            return
        width = max(1, self.host.width())
        height = max(1, self.host.height())
        wub_winapi.move_child_window(hwnd, width, height)

    def _run_external(self) -> None:
        if self._closing:
            return
        if self.proc and self.proc.poll() is None:
            return
        path = os.path.join(core.get_app_dir(), "data", "Wub", "Wub_x64.exe")
        try:
            self.proc = subprocess.Popen([path], shell=False, cwd=os.path.dirname(path))
            self.path = path
            self.status_label.setText("Windows Update Blocker 실행됨")
            self.log(f"[OK] Wub 실행: {path}")
            return
        except Exception as exc:
            self.status_label.setText("설정 도구 실행 실패")
            QMessageBox.warning(self.parent, "Wub 실행", f"Wub 실행 실패: {exc}")

    def shutdown(self) -> None:
        """Stop only the Wub process launched by this controller."""
        self._closing = True
        self.embed_token += 1  # Invalidate delayed window-attachment callbacks.
        proc = self.proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    hwnd = self.hwnd or self._find_window_by_pid(proc.pid)
                    if hwnd:
                        wub_winapi.request_close_window(hwnd, proc.pid)
                except Exception as exc:
                    self.log(f"[WARN] Wub 창 닫기 요청 실패, 프로세스 종료 시도: {exc}")
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:
                        proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=1)
            self.proc = None
            self.hwnd = None
            self.embedded = False
            self.log("[OK] WinTuner가 실행한 Wub 종료 완료")
        except Exception as exc:
            self.log(f"[WARN] Wub 종료 실패: {exc}")

    def _attach_window(self) -> None:
        if self.host is None or not self.proc:
            return
        pid = self.proc.pid
        if not pid:
            return

        self.embed_token += 1
        token = self.embed_token

        def try_attach() -> bool:
            if token != self.embed_token:
                return True
            if self.hwnd and (self.embedded or self._is_embedded(self.hwnd)):
                self.embedded = True
                self.status_label.setText("Windows Update Blocker 임베드됨")
                return True
            if self.proc and self.proc.poll() is not None:
                self.status_label.setText("Windows Update Blocker 종료됨")
                return True
            hwnd = self._find_window_by_pid(pid)
            if not hwnd:
                return False
            self.hwnd = int(hwnd)
            if self._prepare_embed(self.hwnd):
                self.embedded = True
                self.status_label.setText("Windows Update Blocker 임베드됨")
                return True
            return False

        self._poll_until_attached(
            try_attach,
            retries=40,
            interval_ms=300,
            on_timeout=self._on_attach_failed,
            token=token,
        )

    def _poll_until_attached(self, fn, retries: int, interval_ms: int, on_timeout=None, token=None) -> None:
        if token is not None and token != self.embed_token:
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

    def _on_attach_failed(self, token=None) -> None:
        if token is not None and token != self.embed_token:
            return
        if self.hwnd and (self.embedded or self._is_embedded(self.hwnd)):
            self.embedded = True
            self.status_label.setText("Windows Update Blocker 임베드됨")
            return
        self.status_label.setText("Windows Update Blocker 임베드 실패")
        self.log("[WARN] Wub 창 임베드 실패: 실행 중인 창 핸들을 찾거나 부모 창으로 연결하지 못했습니다.")

    def _find_window_by_pid(self, pid: int):
        return wub_winapi.find_window_by_pid(pid)

    def _prepare_embed(self, hwnd: int) -> bool:
        if self.host is None:
            return False
        self.embedded = wub_winapi.prepare_embed(hwnd, self.host, self.log)
        return self.embedded

    def _is_embedded(self, hwnd: int) -> bool:
        return wub_winapi.is_embedded(hwnd, self.host)

    def _is_windows_admin(self) -> bool:
        return wub_winapi.is_windows_admin()

    def _ensure_admin_for_embed(self) -> bool:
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
