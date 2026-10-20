# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from pathlib import Path

from PyInstaller.config import CONF

PROJECT_DIR = SPECPATH if "SPECPATH" in globals() else os.getcwd()
SPEC_NAME = specnm if "specnm" in globals() else "WinTuner"
CONF["distpath"] = os.environ.get("WINTUNER_DIST_DIR") or os.path.join(PROJECT_DIR, "artifacts", "dist")
if not Path(CONF["distpath"]).resolve().is_relative_to(Path(PROJECT_DIR).resolve()):
    raise ValueError("Build output must be inside the project root")
CONF["workpath"] = os.path.join(PROJECT_DIR, "artifacts", "build")
CONF["warnfile"] = os.path.join(CONF["workpath"], f"warn-{SPEC_NAME}.txt")
CONF["dot-file"] = os.path.join(CONF["workpath"], f"graph-{SPEC_NAME}.dot")
CONF["xref-file"] = os.path.join(CONF["workpath"], f"xref-{SPEC_NAME}.html")
os.makedirs(CONF["distpath"], exist_ok=True)
os.makedirs(CONF["workpath"], exist_ok=True)

ROOT = Path(PROJECT_DIR)

# The build host can have unrelated native runtimes (for example Poppler) on
# PATH. Their icuuc.dll exports version-suffixed symbols, while Qt imports the
# unversioned Windows ICU API. Do not let dependency discovery bundle that DLL.
# Qt's hooks add the installed PySide6 directory explicitly.
windows_dir = Path(os.environ.get('SystemRoot', r'C:\Windows'))
os.environ['PATH'] = os.pathsep.join(str(path) for path in (
    Path(sys.executable).parent,
    Path(sys.base_prefix),
    windows_dir / 'System32',
    windows_dir,
))


def collect_data(pattern, dest):
    return [(str(path), dest) for path in sorted(ROOT.glob(pattern))]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('resources/icon.ico', 'resources'),
        ('resources/WinTuner.manifest', 'resources'),
        ('wintuner/core/app_control_windows.ps1', 'wintuner/core'),
        ('wintuner/core/app_control_watchdog.ps1', 'wintuner/core'),
        ('wintuner/core/iron_windows.ps1', 'wintuner/core'),
    ] + collect_data('wintuner/ui/assets/*.svg', 'wintuner/ui/assets'),
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='WinTuner',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    uac_admin=True,
    icon=['resources\\icon.ico'],
    manifest='resources\\WinTuner.manifest',
)
