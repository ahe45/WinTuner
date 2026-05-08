import ctypes
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QWidget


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


def apply_win11_theme(app: QApplication) -> bool:
    colors = _light_colors()
    app.setStyle("Fusion")
    app.setPalette(_make_palette(colors))
    app.setStyleSheet(_make_stylesheet(colors))
    return False


def apply_window_effects(window: QWidget, is_dark: bool) -> None:
    window.setObjectName(window.objectName() or "WinTunerRoot")
    window.style().unpolish(window)
    window.style().polish(window)
    window.update()

    if not sys.platform.startswith("win"):
        return

    hwnd = int(window.winId())
    if hwnd <= 0:
        return

    _set_immersive_dark_mode(hwnd, is_dark)
    _enable_mica(hwnd)


def _light_colors() -> ThemeColors:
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


def _make_palette(colors: ThemeColors) -> QPalette:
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


def _make_stylesheet(colors: ThemeColors) -> str:
    focus_ring = _rgba(colors.accent, 44)
    check_icon = _asset_url("check_light.svg")
    radio_checked_icon = _asset_url("radio_checked_light.svg")
    radio_unchecked_icon = _asset_url("radio_unchecked_light.svg")
    radio_disabled_icon = _asset_url("radio_disabled_light.svg")
    spin_up_icon = _asset_url("chevron_up_light.svg")
    spin_down_icon = _asset_url("chevron_down_light.svg")
    root_bg = "rgba(238, 247, 255, 224)"
    pane = "rgba(249, 252, 255, 214)"
    control = "rgba(247, 251, 255, 218)"
    control_hover = "rgba(232, 244, 255, 226)"
    control_pressed = "rgba(219, 235, 250, 210)"
    control_disabled = "rgba(240, 247, 253, 220)"
    subtle_border = "rgba(80, 130, 180, 70)"
    strong_border = "rgba(72, 112, 154, 118)"
    divider = "rgba(80, 130, 180, 28)"

    return f"""
    QWidget#WinTunerRoot, QMainWindow#WinTunerRoot {{
        background-color: {root_bg};
    }}

    QWidget {{
        color: {colors.text};
        selection-background-color: {colors.accent};
        selection-color: {colors.selection_text};
        font-family: "Segoe UI", "Malgun Gothic";
        font-size: 9pt;
    }}

    QDialog, QMessageBox, QFileDialog {{
        background-color: {colors.window};
        color: {colors.text};
    }}

    QGroupBox {{
        background-color: {pane};
        border: 1px solid {subtle_border};
        border-radius: 7px;
        margin-top: 17px;
        padding: 13px 10px 10px 10px;
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 10px;
        top: 0px;
        padding: 1px 9px 0px 9px;
        color: {colors.text};
        background-color: {pane};
        border: 1px solid {subtle_border};
        border-bottom: 1px solid {pane};
        border-top-left-radius: 5px;
        border-top-right-radius: 5px;
        font-weight: 600;
    }}

    QFrame#VerticalSectionDivider {{
        background-color: {divider};
        border: none;
        min-width: 1px;
        max-width: 1px;
    }}

    QWidget#FooterBar {{
        background-color: {pane};
        border: 1px solid {subtle_border};
        border-radius: 7px;
    }}

    QLabel, QCheckBox, QRadioButton {{
        background: transparent;
    }}

    QLabel:enabled, QCheckBox:enabled, QRadioButton:enabled {{
        color: {colors.text};
    }}

    QLabel#StatusLabel {{
        color: {colors.text_muted};
        font-weight: 500;
    }}

    QLabel:disabled, QCheckBox:disabled, QRadioButton:disabled {{
        color: {colors.disabled};
    }}

    QCheckBox, QRadioButton {{
        spacing: 8px;
        min-height: 23px;
    }}

    QRadioButton::indicator {{
        width: 18px;
        height: 18px;
        border: none;
        background: transparent;
        image: url("{radio_unchecked_icon}");
    }}

    QRadioButton::indicator:hover {{
        image: url("{radio_unchecked_icon}");
    }}

    QRadioButton::indicator:checked {{
        border: none;
        background: transparent;
        image: url("{radio_checked_icon}");
    }}

    QRadioButton::indicator:disabled {{
        image: url("{radio_disabled_icon}");
    }}

    QRadioButton::indicator:checked:disabled {{
        image: url("{radio_checked_icon}");
    }}

    QCheckBox::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 5px;
        border: 1px solid #7FA0BF;
        background-color: #F7FBFF;
    }}

    QCheckBox::indicator:hover {{
        background-color: rgba(80, 130, 180, 24);
        border-color: #6E91B2;
    }}

    QCheckBox::indicator:checked {{
        background-color: {colors.accent};
        border: 1px solid {colors.accent};
        image: url("{check_icon}");
    }}

    QCheckBox::indicator:checked:disabled {{
        background-color: {colors.accent};
        border-color: {colors.accent};
        image: url("{check_icon}");
    }}

    QCheckBox::indicator:disabled {{
        border-color: #AFC5DA;
        background-color: #F3F8FD;
    }}

    QPushButton {{
        background-color: {control};
        border: 1px solid {subtle_border};
        border-radius: 7px;
        padding: 5px 12px;
        min-height: 20px;
    }}

    QPushButton#MiniButton {{
        min-height: 24px;
        max-height: 24px;
        padding: 2px 8px;
        border-radius: 6px;
    }}

    QPushButton:hover {{
        background-color: {control_hover};
        border-color: {subtle_border};
    }}

    QPushButton:pressed {{
        background-color: {control_pressed};
        border-color: {subtle_border};
        color: {colors.text_muted};
        padding-top: 6px;
        padding-bottom: 4px;
    }}

    QPushButton:focus {{
        border-color: {colors.accent};
        background-color: {focus_ring};
    }}

    QPushButton:disabled {{
        color: {colors.disabled};
        background-color: {control_disabled};
        border-color: rgba(80, 130, 180, 18);
    }}

    QPushButton#AccentButton:enabled {{
        background-color: {colors.accent};
        border-color: {colors.accent};
        color: {colors.selection_text};
        font-weight: 600;
    }}

    QPushButton#AccentButton:enabled:hover {{
        background-color: {colors.accent_hover};
        border-color: {colors.accent_hover};
    }}

    QPushButton#AccentButton:enabled:pressed {{
        background-color: {colors.accent_pressed};
        border-color: {colors.accent_pressed};
    }}

    QPushButton#RefreshButton, QPushButton#IconButton {{
        min-width: 34px;
        max-width: 34px;
        min-height: 30px;
        max-height: 30px;
        padding: 0px;
        border-radius: 7px;
    }}

    QLineEdit, QSpinBox, QComboBox, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget {{
        background-color: {control};
        border: 1px solid {subtle_border};
        border-radius: 7px;
        border-bottom: 1px solid {strong_border};
        color: {colors.text};
        padding: 4px 6px;
    }}

    QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled,
    QTextEdit:disabled, QPlainTextEdit:disabled, QListWidget:disabled, QTableWidget:disabled {{
        color: {colors.disabled};
        background-color: {control_disabled};
        border-color: rgba(80, 130, 180, 56);
    }}

    QLineEdit:read-only {{
        color: {colors.text_muted};
        background-color: rgba(244, 250, 255, 170);
    }}

    QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus,
    QListWidget:focus, QTableWidget:focus {{
        background-color: rgba(232, 244, 255, 170);
        border: 1px solid {subtle_border};
        border-bottom: 2px solid {colors.accent};
    }}

    QComboBox {{
        padding-right: 24px;
    }}

    QSpinBox {{
        padding-right: 23px;
    }}

    QSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 19px;
        margin: 1px 1px 0px 0px;
        border-left: 1px solid rgba(80, 130, 180, 30);
        border-top-right-radius: 6px;
        background-color: rgba(236, 247, 255, 118);
    }}

    QSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 19px;
        margin: 0px 1px 1px 0px;
        border-left: 1px solid rgba(80, 130, 180, 30);
        border-bottom-right-radius: 6px;
        background-color: rgba(236, 247, 255, 118);
    }}

    QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
        background-color: {control_hover};
    }}

    QSpinBox::up-arrow {{
        image: url("{spin_up_icon}");
        width: 8px;
        height: 8px;
    }}

    QSpinBox::down-arrow {{
        image: url("{spin_down_icon}");
        width: 8px;
        height: 8px;
    }}

    QComboBox QAbstractItemView {{
        background-color: rgba(248, 252, 255, 244);
        border: 1px solid {subtle_border};
        border-radius: 7px;
        selection-background-color: {colors.accent};
        selection-color: {colors.selection_text};
        outline: 0;
    }}

    QTextEdit, QPlainTextEdit {{
        background-color: {control};
        color: {colors.text};
        font-family: "Cascadia Mono", "Consolas", "Malgun Gothic";
    }}

    QPlainTextEdit#LogText {{
        background-color: rgba(247, 251, 255, 236);
        color: #1F3348;
        font-size: 9pt;
        font-weight: 500;
    }}

    QFrame {{
        color: {colors.border};
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 11px;
        margin: 1px;
    }}

    QScrollBar::handle:vertical {{
        background-color: {colors.border_strong};
        min-height: 28px;
        border-radius: 5px;
    }}

    QScrollBar::handle:vertical:hover {{
        background-color: {colors.text_muted};
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 11px;
        margin: 1px;
    }}

    QScrollBar::handle:horizontal {{
        background-color: {colors.border_strong};
        min-width: 28px;
        border-radius: 5px;
    }}

    QScrollBar::handle:horizontal:hover {{
        background-color: {colors.text_muted};
    }}

    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0;
        height: 0;
    }}
    """


def _rgba(hex_color: str, alpha: int) -> str:
    hex_value = hex_color.lstrip("#")
    if len(hex_value) != 6:
        return f"rgba(0, 103, 192, {alpha})"
    r = int(hex_value[0:2], 16)
    g = int(hex_value[2:4], 16)
    b = int(hex_value[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


def _asset_url(filename: str) -> str:
    return str((Path(__file__).resolve().parent / "assets" / filename)).replace("\\", "/")


def _enable_mica(hwnd: int) -> bool:
    if not _is_windows_11_or_later():
        return False

    try:
        value = ctypes.c_int(2)
        result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(38),
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
        return result == 0
    except Exception:
        return False


def _is_windows_11_or_later() -> bool:
    if not sys.platform.startswith("win"):
        return False
    try:
        return int(sys.getwindowsversion().build) >= 22000
    except Exception:
        return False


def _set_immersive_dark_mode(hwnd: int, is_dark: bool) -> None:
    enabled = ctypes.c_int(1 if is_dark else 0)
    for attribute in (20, 19):
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(attribute),
                ctypes.byref(enabled),
                ctypes.sizeof(enabled),
            )
        except Exception:
            continue
