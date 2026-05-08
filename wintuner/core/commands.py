import subprocess
from collections.abc import Sequence
import os


def hidden_subprocess_kwargs() -> dict[str, object]:
    if os.name != "nt":
        return {}

    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
    return {
        "startupinfo": startupinfo,
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
    }


def run(cmd: str, check: bool = True):
    cp = subprocess.run(cmd, shell=True, capture_output=True, text=True, **hidden_subprocess_kwargs())
    if check and cp.returncode != 0:
        raise subprocess.CalledProcessError(cp.returncode, cmd, cp.stdout, cp.stderr)
    return cp


def run_args(cmd: Sequence[str], check: bool = True):
    cp = subprocess.run(list(cmd), shell=False, capture_output=True, text=True, **hidden_subprocess_kwargs())
    if check and cp.returncode != 0:
        raise subprocess.CalledProcessError(cp.returncode, cmd, cp.stdout, cp.stderr)
    return cp
