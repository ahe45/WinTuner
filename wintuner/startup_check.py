"""Read-only smoke check used by the release build, including frozen Qt DLLs."""
import json
from pathlib import Path
import traceback


def verify_startup(args):
    if len(args) != 1:
        return 2
    report = Path(args[0])
    app = None
    dialog = None
    try:
        from PySide6.QtCore import qVersion
        from PySide6.QtGui import QIcon, QPixmap
        from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QVBoxLayout
        from wintuner.core.paths import resource_path
        from wintuner.ui.app_control_dialog import AppControlDialog, create_app_control_service
        from wintuner.ui.main_window import WinTunerWindow

        app = QApplication([])
        dialog = QDialog()
        layout = QVBoxLayout(dialog)
        layout.addWidget(QPushButton("WinTuner startup check", dialog))
        pixmap = QPixmap(16, 16)
        if pixmap.isNull():
            raise RuntimeError("Qt graphics initialization failed")
        icon = QIcon(resource_path("resources/icon.ico"))
        if icon.isNull():
            raise RuntimeError("Application icon is missing")
        script = Path(resource_path("wintuner/core/app_control_windows.ps1"))
        if not script.is_file():
            raise RuntimeError("Application control script is missing")
        # Construction only: do not query or apply policy in this startup check.
        manual_activation = create_app_control_service().validation_mode
        if not manual_activation:
            raise RuntimeError("Normal app-control UI is still locked")
        app.processEvents()
        result = {"ok": True, "qt_version": qVersion(), "platform": app.platformName(),
                  "main_window": WinTunerWindow.__name__, "app_control": AppControlDialog.__name__,
                  "manual_activation_enabled": manual_activation}
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    finally:
        if dialog is not None:
            dialog.close()
            # Destroy widgets while QApplication is still alive.
            import shiboken6
            shiboken6.delete(dialog)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["ok"] else 1
