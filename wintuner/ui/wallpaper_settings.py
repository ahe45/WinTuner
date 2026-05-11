from dataclasses import dataclass

from PySide6.QtGui import QColor

from wintuner.ui.widgets import PositionedComboBox


WALLPAPER_FIT_OPTIONS = (
    ("채우기", "fill"),
    ("맞춤", "fit"),
    ("확대", "stretch"),
    ("바둑판식 배열", "tile"),
    ("가운데", "center"),
    ("스팬", "span"),
)


@dataclass(frozen=True)
class WallpaperSettings:
    mode: str
    color: str
    image_path: str
    fit: str


def populate_wallpaper_fit_combo(combo: PositionedComboBox) -> None:
    combo.clear()
    for label, value in WALLPAPER_FIT_OPTIONS:
        combo.addItem(label, value)


def combo_data(combo: PositionedComboBox, fallback: str = "") -> str:
    data = combo.currentData()
    return data if isinstance(data, str) and data else fallback


def normalize_ui_rgb(color: str | None) -> str:
    raw = (color or "0 0 0").strip()
    if raw.startswith("#") and len(raw) == 7:
        try:
            return f"{int(raw[1:3], 16)} {int(raw[3:5], 16)} {int(raw[5:7], 16)}"
        except ValueError:
            return "0 0 0"

    parts = raw.replace(",", " ").split()
    if len(parts) != 3:
        return "0 0 0"
    try:
        values = [max(0, min(255, int(part))) for part in parts]
    except ValueError:
        return "0 0 0"
    return " ".join(str(value) for value in values)


def rgb_to_hex(rgb: str) -> str:
    parts = normalize_ui_rgb(rgb).split()
    return "#{:02X}{:02X}{:02X}".format(*(int(part) for part in parts))


def qcolor_from_rgb(rgb: str) -> QColor:
    parts = normalize_ui_rgb(rgb).split()
    return QColor(*(int(part) for part in parts))


def wallpaper_fit_index(combo: PositionedComboBox, fit: str) -> int:
    idx = combo.findData(fit)
    return idx if idx >= 0 else 0
