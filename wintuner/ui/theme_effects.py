import ctypes
import sys

from PySide6.QtWidgets import QWidget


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
