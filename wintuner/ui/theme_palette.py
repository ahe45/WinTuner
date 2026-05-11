from dataclasses import dataclass

from PySide6.QtGui import QColor, QPalette


@dataclass(frozen=True)
class ThemeColors:
    accent: str
    accent_hover: str
    accent_pressed: str
    window: str
    surface: str
    surface_alt: str
    surface_hover: str
    input: str
    text: str
    text_muted: str
    border: str
    border_strong: str
    disabled: str
    selection_text: str
    log_bg: str


def light_colors() -> ThemeColors:
    return ThemeColors(
        accent="#0078D4",
        accent_hover="#0B74D1",
        accent_pressed="#005A9E",
        window="#EEF7FF",
        surface="#F8FCFF",
        surface_alt="#EAF4FF",
        surface_hover="#DDEEFF",
        input="#F4FAFF",
        text="#202020",
        text_muted="#5A6875",
        border="#D3E3F5",
        border_strong="#AFC7DF",
        disabled="#61778C",
        selection_text="#FFFFFF",
        log_bg="#F4FAFF",
    )


def make_palette(colors: ThemeColors) -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(colors.window))
    palette.setColor(QPalette.WindowText, QColor(colors.text))
    palette.setColor(QPalette.Base, QColor(colors.input))
    palette.setColor(QPalette.AlternateBase, QColor(colors.surface_alt))
    palette.setColor(QPalette.ToolTipBase, QColor(colors.surface))
    palette.setColor(QPalette.ToolTipText, QColor(colors.text))
    palette.setColor(QPalette.Text, QColor(colors.text))
    palette.setColor(QPalette.Button, QColor(colors.surface_alt))
    palette.setColor(QPalette.ButtonText, QColor(colors.text))
    palette.setColor(QPalette.BrightText, QColor("#FFFFFF"))
    palette.setColor(QPalette.Highlight, QColor(colors.accent))
    palette.setColor(QPalette.HighlightedText, QColor(colors.selection_text))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(colors.disabled))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(colors.disabled))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(colors.disabled))
    return palette
