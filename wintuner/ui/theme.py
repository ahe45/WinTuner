from PySide6.QtWidgets import QApplication

from wintuner.ui.theme_effects import apply_window_effects
from wintuner.ui.theme_palette import light_colors, make_palette
from wintuner.ui.theme_stylesheet import make_stylesheet


def apply_win11_theme(app: QApplication) -> bool:
    colors = light_colors()
    app.setStyle("Fusion")
    app.setPalette(make_palette(colors))
    app.setStyleSheet(make_stylesheet(colors))
    return False


__all__ = ["apply_win11_theme", "apply_window_effects"]
