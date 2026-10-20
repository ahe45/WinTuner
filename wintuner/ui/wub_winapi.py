import ctypes
import ctypes.wintypes


WUB_HOST_MIN_WIDTH = 360


def request_close_window(hwnd: int, pid: int) -> bool:
    """Post WM_CLOSE only if the window still belongs to our process."""
    user32 = ctypes.windll.user32
    HWND = ctypes.wintypes.HWND
    DWORD = ctypes.wintypes.DWORD
    user32.GetWindowThreadProcessId.argtypes = [HWND, ctypes.POINTER(DWORD)]
    user32.GetWindowThreadProcessId.restype = DWORD
    user32.PostMessageW.argtypes = [HWND, ctypes.wintypes.UINT,
                                   ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM]
    user32.PostMessageW.restype = ctypes.wintypes.BOOL
    owner = DWORD()
    user32.GetWindowThreadProcessId(HWND(int(hwnd)), ctypes.byref(owner))
    if owner.value != pid:
        return False
    return bool(user32.PostMessageW(HWND(int(hwnd)), 0x0010, 0, 0))


def move_child_window(hwnd: int, width: int, height: int) -> None:
    user32 = ctypes.windll.user32
    HWND = ctypes.wintypes.HWND
    INT = ctypes.c_int
    BOOL = ctypes.wintypes.BOOL
    user32.MoveWindow.argtypes = [HWND, INT, INT, INT, INT, BOOL]
    user32.MoveWindow.restype = BOOL
    user32.MoveWindow(HWND(int(hwnd)), 0, 0, max(1, width), max(1, height), True)


def find_window_by_pid(pid: int):
    user32 = ctypes.windll.user32
    found = ctypes.wintypes.HWND()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    def enum_proc(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid_out = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_out))
        if pid_out.value == pid:
            found.value = hwnd
            return False
        return True

    user32.EnumWindows(enum_proc, 0)
    return found.value if found.value else None


def prepare_embed(hwnd: int, host, log_fn) -> bool:
    if host is None:
        return False
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    HWND = ctypes.wintypes.HWND
    LONG = ctypes.wintypes.LONG
    UINT = ctypes.wintypes.UINT
    BOOL = ctypes.wintypes.BOOL
    INT = ctypes.c_int
    GWL_STYLE = -16
    GWL_EXSTYLE = -20
    WS_CHILD = 0x40000000
    WS_POPUP = 0x80000000
    WS_CAPTION = 0x00C00000
    WS_THICKFRAME = 0x00040000
    WS_MINIMIZEBOX = 0x00020000
    WS_MAXIMIZEBOX = 0x00010000
    WS_SYSMENU = 0x00080000
    WS_EX_APPWINDOW = 0x00040000
    SWP_NOMOVE = 0x0002
    SWP_NOSIZE = 0x0001
    SWP_NOZORDER = 0x0004
    SWP_NOACTIVATE = 0x0010
    SWP_FRAMECHANGED = 0x0020

    # Explicit prototypes prevent HWND(64-bit) overflow on ctypes default conversion.
    user32.SetParent.argtypes = [HWND, HWND]
    user32.SetParent.restype = HWND
    user32.GetWindowLongW.argtypes = [HWND, INT]
    user32.GetWindowLongW.restype = LONG
    user32.SetWindowLongW.argtypes = [HWND, INT, LONG]
    user32.SetWindowLongW.restype = LONG
    user32.SetWindowPos.argtypes = [HWND, HWND, INT, INT, INT, INT, UINT]
    user32.SetWindowPos.restype = BOOL
    user32.ShowWindow.argtypes = [HWND, INT]
    user32.ShowWindow.restype = BOOL
    user32.UpdateWindow.argtypes = [HWND]
    user32.UpdateWindow.restype = BOOL
    user32.GetWindowRect.argtypes = [HWND, ctypes.POINTER(ctypes.wintypes.RECT)]
    user32.GetWindowRect.restype = BOOL

    child_hwnd = HWND(int(hwnd))

    try:
        rect = ctypes.wintypes.RECT()
        if user32.GetWindowRect(child_hwnd, ctypes.byref(rect)):
            host.setMinimumWidth(max(WUB_HOST_MIN_WIDTH, rect.right - rect.left))
    except Exception:
        pass

    try:
        host_hwnd = HWND(int(host.winId()))
        kernel32.SetLastError(0)
        prev_parent = user32.SetParent(child_hwnd, host_hwnd)
        err = kernel32.GetLastError()
        prev_parent_value = getattr(prev_parent, "value", None) or 0
        set_parent_ok = not (prev_parent_value == 0 and err != 0)
        if prev_parent_value == 0 and err != 0:
            log_fn(f"[WARN] Wub SetParent 실패 (err={err})")
        style = int(user32.GetWindowLongW(child_hwnd, GWL_STYLE)) & 0xFFFFFFFF
        style |= WS_CHILD
        style &= ~(WS_POPUP | WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)
        user32.SetWindowLongW(child_hwnd, GWL_STYLE, ctypes.c_long(style).value)
        ex_style = int(user32.GetWindowLongW(child_hwnd, GWL_EXSTYLE)) & 0xFFFFFFFF
        ex_style &= ~WS_EX_APPWINDOW
        user32.SetWindowLongW(child_hwnd, GWL_EXSTYLE, ctypes.c_long(ex_style).value)
        user32.SetWindowPos(
            child_hwnd,
            HWND(0),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
        user32.ShowWindow(child_hwnd, 5)
        user32.UpdateWindow(child_hwnd)
    except Exception as exc:
        log_fn(f"[WARN] Wub 임베드 처리 실패: {exc}")
        return False

    move_child_window(int(hwnd), host.width(), host.height())
    return is_embedded(int(hwnd), host) or set_parent_ok


def is_embedded(hwnd: int, host) -> bool:
    if host is None:
        return False
    try:
        user32 = ctypes.windll.user32
        HWND = ctypes.wintypes.HWND
        BOOL = ctypes.wintypes.BOOL
        user32.IsWindow.argtypes = [HWND]
        user32.IsWindow.restype = BOOL
        user32.GetParent.argtypes = [HWND]
        user32.GetParent.restype = HWND
        user32.IsChild.argtypes = [HWND, HWND]
        user32.IsChild.restype = BOOL

        child_hwnd = HWND(int(hwnd))
        if not user32.IsWindow(child_hwnd):
            return False
        expected_parent = HWND(int(host.winId()))
        actual_parent = user32.GetParent(child_hwnd)
        actual_value = getattr(actual_parent, "value", None) or 0
        expected_value = getattr(expected_parent, "value", None) or int(host.winId())
        return actual_value == expected_value or bool(user32.IsChild(expected_parent, child_hwnd))
    except Exception:
        return False


def is_windows_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
