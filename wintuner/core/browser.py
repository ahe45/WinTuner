import os
import shutil
from pathlib import Path

from wintuner.core.paths import get_app_dir


_VOLATILE_NAMES = {
    "cache",
    "code cache",
    "gpucache",
    "shadercache",
    "grshadercache",
    "dawncache",
    "crashpad",
    "session storage",
}
_VOLATILE_SUFFIXES = {".log", ".tmp", ".journal"}
_VOLATILE_FILES = {"lock", "current"}


def get_chromium_default_dir() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "Chromium", "User Data", "Default")


def get_chrome_default_dir() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "Google", "Chrome", "User Data", "Default")


def chromium_disable_autofill() -> bool:
    return _copy_browser_profile_template("chromium", get_chromium_default_dir())


def chrome_disable_autofill() -> bool:
    return _copy_browser_profile_template("chrome", get_chrome_default_dir())


def _copy_browser_profile_template(browser_dir_name: str, dst_root: str) -> bool:
    src_root = Path(get_app_dir()) / "data" / "sub" / browser_dir_name
    if not src_root.is_dir():
        raise FileNotFoundError(f"원본 폴더가 없습니다: {src_root}")

    dst = Path(dst_root)
    dst.mkdir(parents=True, exist_ok=True)

    for root, dirs, files in os.walk(src_root):
        dirs[:] = [name for name in dirs if not _is_volatile_path(name)]
        rel_path = Path(root).relative_to(src_root)
        dst_dir = dst if str(rel_path) == "." else dst / rel_path
        dst_dir.mkdir(parents=True, exist_ok=True)

        for name in files:
            if _is_volatile_file(name):
                continue
            shutil.copy2(Path(root) / name, dst_dir / name)

    return True


def _is_volatile_path(name: str) -> bool:
    return name.strip().lower() in _VOLATILE_NAMES


def _is_volatile_file(name: str) -> bool:
    lower = name.strip().lower()
    return lower in _VOLATILE_FILES or any(lower.endswith(suffix) for suffix in _VOLATILE_SUFFIXES)
