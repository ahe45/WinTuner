import ctypes
import os
import shutil
from pathlib import Path

from wintuner.core.commands import run
from wintuner.core.registry import set_reg_dword


def restart_explorer() -> None:
    try:
        run("taskkill /f /im explorer.exe", check=False)
    finally:
        run("start explorer", check=False)


def set_master_volume_zero() -> None:
    hwnd_broadcast = 0xFFFF
    wm_appcommand = 0x0319
    appcommand_volume_down = 0x0009
    smto_normal = 0x0000

    for _ in range(50):
        ctypes.windll.user32.SendMessageTimeoutW(
            hwnd_broadcast,
            wm_appcommand,
            0,
            appcommand_volume_down << 16,
            smto_normal,
            1,
            None,
        )


def disable_global_toasts() -> None:
    import winreg

    try:
        set_reg_dword(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\PushNotifications",
            "ToastEnabled",
            0,
        )
    except Exception:
        pass


def configure_power_settings() -> None:
    commands = [
        "powercfg /change monitor-timeout-ac 0",
        "powercfg /change monitor-timeout-dc 0",
        "powercfg /change standby-timeout-ac 0",
        "powercfg /change standby-timeout-dc 0",
        "powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS SBUTTONACTION 0",
        "powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS SBUTTONACTION 0",
        "powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0",
        "powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0",
        "powercfg /setactive SCHEME_CURRENT",
    ]
    for command in commands:
        run(command, check=False)


def set_display_scale_100() -> None:
    import winreg

    desk_path = r"Control Panel\Desktop"
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, desk_path, 0, winreg.KEY_SET_VALUE)
    try:
        winreg.SetValueEx(key, "Win8DpiScaling", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "LogPixels", 0, winreg.REG_DWORD, 96)
        try:
            winreg.SetValueEx(key, "DesktopDPIOverride", 0, winreg.REG_DWORD, 0)
        except Exception:
            pass
    finally:
        winreg.CloseKey(key)


def set_wallpaper_to_solid_black() -> None:
    import winreg

    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Colors", 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, "Background", 0, winreg.REG_SZ, "0 0 0")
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

    ctypes.windll.user32.SystemParametersInfoW(20, 0, "", 3)


def hide_desktop_icons() -> None:
    import winreg

    base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons"
    clsids = (
        "{20D04FE0-3AEA-1069-A2D8-08002B30309D}",
        "{59031a47-3f72-44a7-89c5-5595fe6b30ee}",
        "{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}",
        "{645FF040-5081-101B-9F08-00AA002F954E}",
        "{5399E694-6CE5-4D6C-8FCE-1D8870FDCBA0}",
    )
    for subkey in ("ClassicStartMenu", "NewStartPanel"):
        key_path = base + "\\" + subkey
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path)
        try:
            for clsid in clsids:
                set_reg_dword(winreg.HKEY_CURRENT_USER, key_path, clsid, 1)
        finally:
            winreg.CloseKey(key)

    for desktop_dir in _desktop_dirs():
        _clear_directory_contents(desktop_dir)

    _broadcast_shell_change()


def taskbar_tweaks() -> None:
    taskbar_hide_search_news_widgets_taskview_enforced()


def taskbar_hide_search_news_widgets_taskview_enforced() -> None:
    import winreg

    def safe_set(hive, path, name, value, force_64=False):
        try:
            set_reg_dword(hive, path, name, value, force_64=force_64)
        except Exception:
            pass

    safe_set(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "ShowTaskViewButton", 0)
    safe_set(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Search", "SearchboxTaskbarMode", 0)
    safe_set(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Search", "SearchOnTaskbarMode", 0)
    safe_set(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "TaskbarDa", 0)
    safe_set(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Feeds", "ShellFeedsTaskbarViewMode", 2)
    safe_set(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Feeds", "ShellFeedsTaskbarOpenOnHover", 0)
    safe_set(winreg.HKEY_CURRENT_USER, r"Software\Policies\Microsoft\Windows\Windows Feeds", "EnableFeeds", 0)
    safe_set(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Policies\Microsoft\Windows\Windows Feeds",
        "EnableFeeds",
        0,
        force_64=True,
    )
    _broadcast_shell_change()


def taskbar_unpin_all() -> None:
    import winreg

    appdata = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    pinned_root = Path(appdata) / "Microsoft" / "Internet Explorer" / "Quick Launch" / "User Pinned"

    run("taskkill /f /im explorer.exe", check=False)
    for directory in (pinned_root / "TaskBar", pinned_root / "ImplicitAppShortcuts"):
        _clear_directory_contents(directory)

    try:
        _delete_registry_tree(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Taskband")
    except Exception:
        pass

    run("start explorer", check=False)


def _desktop_dirs() -> list[Path]:
    dirs = [Path(os.path.expanduser("~")) / "Desktop"]
    public_root = os.environ.get("PUBLIC")
    if public_root:
        dirs.append(Path(public_root) / "Desktop")
    return dirs


def _clear_directory_contents(directory: Path) -> None:
    if not directory.exists() or not directory.is_dir():
        return
    for entry in directory.iterdir():
        try:
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
        except Exception:
            pass


def _delete_registry_tree(hive, subkey: str) -> None:
    import winreg

    try:
        with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | 0x0100) as key:
            index = 0
            while True:
                try:
                    child = winreg.EnumKey(key, index)
                    index += 1
                    _delete_registry_tree(hive, subkey + "\\" + child)
                except OSError:
                    break
    except OSError:
        return

    try:
        winreg.DeleteKey(hive, subkey)
    except OSError:
        pass


def _broadcast_shell_change() -> None:
    try:
        hwnd_broadcast = 0xFFFF
        wm_settingchange = 0x1A
        smto_normal = 0x0000
        for param in ("TraySettings", "Policy", "ShellState"):
            ctypes.windll.user32.SendMessageTimeoutW(
                hwnd_broadcast,
                wm_settingchange,
                0,
                param,
                smto_normal,
                2000,
                None,
            )
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass
