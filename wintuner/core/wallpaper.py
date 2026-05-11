import ctypes
from pathlib import Path

from wintuner.core.registry import set_reg_dword
from wintuner.core.shell_notify import broadcast_shell_change


SPI_SETDESKWALLPAPER = 20
SPIF_UPDATEINIFILE = 1


def set_wallpaper_to_solid_black() -> None:
    configure_wallpaper("solid", "0 0 0", "", "fill")


def configure_wallpaper(mode: str = "solid", color: str = "0 0 0", image_path: str = "", fit: str = "fill") -> None:
    normalized = (mode or "solid").strip().lower()
    if normalized == "picture":
        _set_picture_wallpaper(image_path, fit)
        return
    _set_solid_wallpaper(color)


def _set_solid_wallpaper(color: str) -> None:
    import winreg

    rgb = _normalize_wallpaper_color(color)
    red, green, blue = _wallpaper_rgb_tuple(rgb)
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Colors", 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, "Background", 0, winreg.REG_SZ, rgb)
        winreg.CloseKey(key)
    except Exception:
        pass

    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop", 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, "Wallpaper", 0, winreg.REG_SZ, "")
        winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, "0")
        winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, "0")
        winreg.CloseKey(key)
    except Exception:
        pass

    _set_wallpaper_background_type(1)
    _apply_desktop_solid_color(red, green, blue)
    try:
        ctypes.windll.user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, "", SPIF_UPDATEINIFILE)
    except Exception:
        pass

    broadcast_shell_change(timeout_ms=500)


def _set_picture_wallpaper(image_path: str, fit: str = "fill") -> None:
    import winreg

    path = Path(image_path or "")
    if not path.exists() or not path.is_file():
        raise FileNotFoundError("바탕화면 사진 파일을 찾을 수 없습니다.")

    wallpaper = str(path.resolve())
    wallpaper_style, tile_wallpaper = _wallpaper_picture_style(fit)
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop", 0, winreg.KEY_SET_VALUE)
    try:
        winreg.SetValueEx(key, "Wallpaper", 0, winreg.REG_SZ, wallpaper)
        winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, wallpaper_style)
        winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, tile_wallpaper)
    finally:
        winreg.CloseKey(key)

    _set_wallpaper_background_type(0)
    ctypes.windll.user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, wallpaper, SPIF_UPDATEINIFILE)
    broadcast_shell_change()


def _set_wallpaper_background_type(value: int) -> None:
    import winreg

    try:
        set_reg_dword(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Wallpapers",
            "BackgroundType",
            value,
        )
    except Exception:
        pass


def _wallpaper_picture_style(fit: str) -> tuple[str, str]:
    styles = {
        "fill": ("10", "0"),
        "fit": ("6", "0"),
        "stretch": ("2", "0"),
        "tile": ("0", "1"),
        "center": ("0", "0"),
        "span": ("22", "0"),
    }
    return styles.get((fit or "fill").strip().lower(), styles["fill"])


def _wallpaper_rgb_tuple(rgb: str) -> tuple[int, int, int]:
    parts = _normalize_wallpaper_color(rgb).split()
    return int(parts[0]), int(parts[1]), int(parts[2])


def _apply_desktop_solid_color(red: int, green: int, blue: int) -> None:
    try:
        color_desktop = 1
        colorref = red | (green << 8) | (blue << 16)
        elements = (ctypes.c_int * 1)(color_desktop)
        colors = (ctypes.c_int * 1)(colorref)
        ctypes.windll.user32.SetSysColors(1, elements, colors)
    except Exception:
        pass


def _normalize_wallpaper_color(color: str) -> str:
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
