import sys
import ctypes
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from wintuner import core
from wintuner.ui.main_window import WinTunerWindow


def main() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("UplusSystem.WinTuner")
        except Exception:
            pass

    if core._should_elevate():
        core.ensure_admin_or_relaunch()

    app = QApplication(sys.argv)

    icon_candidates = [
        Path(core.resource_path("artifacts/icon.ico")),
    ]
    icon_path = next((p for p in icon_candidates if p.exists()), None)
    if icon_path:
        app.setWindowIcon(QIcon(str(icon_path)))

    window = WinTunerWindow()
    if icon_path:
        window.setWindowIcon(QIcon(str(icon_path)))
    window.setMinimumSize(900, 850)
    window.resize(900, 850)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
