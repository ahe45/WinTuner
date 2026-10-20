"""Offscreen UI smoke test, with all existing machine-changing startup hooks disabled."""
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from PySide6.QtWidgets import QApplication, QGroupBox
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtGui import QFontDatabase
from wintuner.ui.main_window import WinTunerWindow
from wintuner.ui.app_control_dialog import AppControlDialog
from wintuner.ui.theme import apply_win11_theme
from wintuner.core.app_control import AppControl, StateStore
from test_app_control import FakeBackend
import tempfile


def wait_worker(app, dialog):
    deadline = time.monotonic() + 10
    while dialog.worker is not None:
        app.processEvents()
        if time.monotonic() > deadline:
            raise RuntimeError("UI worker did not finish")
        time.sleep(0.01)
    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def main():
    app = QApplication([])
    for name in ("malgun.ttf", "malgunbd.ttf", "segoeui.ttf", "segoeuib.ttf"):
        QFontDatabase.addApplicationFont(str(Path(os.environ["WINDIR"]) / "Fonts" / name))
    apply_win11_theme(app)
    output = ROOT / "artifacts/verification"
    output.mkdir(parents=True, exist_ok=True)
    # Instantiate the real main layout without Defender, WUB or scheduler writes.
    hooks = ["_on_run_wub", "_apply_defender_exclusion", "_refresh_adapters", "_load_ip_prefs_into_ui",
             "_load_ui_prefs_into_ui", "_refresh_monitor_status", "_save_ui_prefs_from_ui", "_save_ip_prefs_from_ui"]
    from contextlib import ExitStack
    with ExitStack() as stack:
        for hook in hooks:
            stack.enter_context(patch.object(WinTunerWindow, hook, lambda *args, **kwargs: None))
        # The external WUB native HWND embed cannot be exercised by Qt offscreen.
        def wub_placeholder(parent):
            box = QGroupBox("윈도우 업데이트 설정", parent)
            box.setFixedHeight(195)
            parent.wub_box = box
            return box
        stack.enter_context(patch("wintuner.ui.window_layout.create_wub_section", wub_placeholder))
        window = WinTunerWindow()
        window.show()
        app.processEvents()
        assert window.app_control_box.isVisible()
        assert window.basic_box.geometry().bottom() < window.power_mode_box.geometry().top()
        window.grab().save(str(output / "main-window.png"))
        with tempfile.TemporaryDirectory() as directory:
            # Exercise the default UI factory, replacing only its Windows backend.
            with patch("wintuner.ui.app_control_dialog.AppControl", side_effect=lambda **kwargs:
                       AppControl(FakeBackend(Path(directory)), StateStore(directory), **kwargs)) as factory:
                dialog = AppControlDialog(window)
                factory.assert_called_once_with(validation_mode=True)
            dialog.show()
            wait_worker(app, dialog)
            assert dialog.enable_button.isEnabled()
            dialog.enable_button.click()
            wait_worker(app, dialog)
            assert dialog.status_label.text() == "차단 켜짐"
            assert not dialog.enable_button.isEnabled()
            assert dialog.disable_button.isEnabled()
            dialog.grab().save(str(output / "app-control.png"))
            dialog.disable_button.click()
            wait_worker(app, dialog)
            assert dialog.status_label.text() == "차단 꺼짐"
            assert not dialog.disable_button.isEnabled()
            assert dialog.enable_button.isEnabled()
            dialog.close()
            dialog.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            locked_service = AppControl(FakeBackend(Path(directory)), StateStore(directory))
            locked_dialog = AppControlDialog(window, locked_service)
            locked_dialog.show()
            wait_worker(app, locked_dialog)
            assert not locked_dialog.enable_button.isEnabled()
            locked_dialog.close()
            locked_dialog.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
    print("PASS Main layout, simple on/off UI and worker lifecycle")


if __name__ == "__main__":
    main()
