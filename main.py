import sys
import ctypes
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from wintuner import core
from wintuner.ui.main_window import WinTunerWindow
from wintuner.ui.theme import apply_win11_theme, apply_window_effects


def main() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("UplusSystem.WinTuner")
        except Exception:
            pass

        # Always run elevated on Windows. If elevation is denied/canceled, exit.
        core.ensure_admin_or_relaunch()
        if not core._is_windows_admin():
            raise SystemExit(1)

    app = QApplication(sys.argv)
    is_dark = apply_win11_theme(app)

    icon_candidates = [
        Path(core.resource_path("resources/icon.ico")),
    ]
    icon_path = next((p for p in icon_candidates if p.exists()), None)
    if icon_path:
        app.setWindowIcon(QIcon(str(icon_path)))

    window = WinTunerWindow()
    window.setObjectName("WinTunerRoot")
    apply_window_effects(window, is_dark)
    if icon_path:
        window.setWindowIcon(QIcon(str(icon_path)))
    window.setMinimumSize(1350, 760)
    window.resize(1350, 760)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
