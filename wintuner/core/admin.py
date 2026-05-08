import ctypes
import os
import subprocess
import sys

from wintuner.core.paths import app_base_dir


def _is_windows_admin() -> bool:
    try:
        return os.name == "nt" and bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _should_elevate() -> bool:
    return os.environ.get("WINTUNER_ADMIN", "0").strip() == "1" or "--admin" in sys.argv


def ensure_admin_or_relaunch() -> None:
    if os.name != "nt" or _is_windows_admin() or "--elevated" in sys.argv:
        return

    try:
        if getattr(sys, "frozen", False):
            exe = os.path.abspath(sys.executable)
            args = [a for a in sys.argv[1:] if a != "--elevated"] + ["--elevated"]
        else:
            exe = os.path.abspath(sys.executable)
            script = os.path.join(app_base_dir(), "main.py")
            args = [script] + [a for a in sys.argv[1:] if a != "--elevated"] + ["--elevated"]

        rc = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            exe,
            subprocess.list2cmdline(args),
            None,
            1,
        )
        if rc > 32:
            raise SystemExit(0)
    except SystemExit:
        raise
    except Exception:
        return
