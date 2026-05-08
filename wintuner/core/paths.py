import os
import subprocess
import sys
from pathlib import Path


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def app_base_dir() -> str:
    if is_frozen():
        return str(Path(sys.executable).resolve().parent)
    return str(Path(__file__).resolve().parents[2])


def get_app_dir() -> str:
    return app_base_dir()


def resource_path(rel_path: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidate = Path(base) / rel_path
        if candidate.exists():
            return str(candidate)

    candidates = [
        Path(app_base_dir()) / rel_path,
        Path(get_app_dir()) / rel_path,
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return str(candidates[0])


def run_wub_exe(log_fn=None) -> tuple[bool, str]:
    try:
        wub_path = Path(get_app_dir()) / "data" / "Wub" / "Wub_x64.exe"
        if not wub_path.exists():
            msg = f"Wub_x64.exe를 찾을 수 없습니다: {wub_path}"
            _safe_log(log_fn, f"[WARN] {msg}")
            return False, msg

        subprocess.Popen([str(wub_path)], shell=False, cwd=str(wub_path.parent))
        _safe_log(log_fn, f"[OK] Wub 실행: {wub_path}")
        return True, str(wub_path)
    except Exception as exc:
        msg = f"Wub 실행 실패: {exc}"
        _safe_log(log_fn, f"[WARN] {msg}")
        return False, msg


def _safe_log(log_fn, message: str) -> None:
    if not log_fn:
        return
    try:
        log_fn(message)
    except Exception:
        pass
