import json
from pathlib import Path

from wintuner.core.paths import get_app_dir


def save_ip_prefs(adapter, ip, mask, gw, dns1, dns2) -> None:
    data = {
        "adapter": adapter or "",
        "ip": ip or "",
        "mask": mask or "",
        "gateway": gw or "",
        "dns1": dns1 or "",
        "dns2": dns2 or "",
    }
    _write_json(_ip_prefs_path(), data)


def load_ip_prefs():
    return _read_json(_ip_prefs_path())


def save_ui_prefs(checks: dict) -> None:
    _write_json(_ui_prefs_path(), checks)


def load_ui_prefs():
    return _read_json(_ui_prefs_path())


def _prefs_dir() -> Path:
    path = Path(get_app_dir()) / "data" / "settings"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _ip_prefs_path() -> Path:
    return _prefs_dir() / "ip_prefs.json"


def _ui_prefs_path() -> Path:
    return _prefs_dir() / "ui_prefs.json"


def _write_json(path: Path, data: dict) -> None:
    try:
        with path.open("w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _read_json(path: Path):
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as fp:
            return json.load(fp)
    except Exception:
        return None
