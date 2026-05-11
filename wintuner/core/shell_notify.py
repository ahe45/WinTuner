import ctypes


def broadcast_shell_change(timeout_ms: int = 2000) -> None:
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
                int(timeout_ms),
                None,
            )
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass
