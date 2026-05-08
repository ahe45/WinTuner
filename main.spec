# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

from PyInstaller.config import CONF

PROJECT_DIR = SPECPATH if "SPECPATH" in globals() else os.getcwd()
SPEC_NAME = specnm if "specnm" in globals() else "WinTuner"
CONF["distpath"] = os.path.join(PROJECT_DIR, "artifacts", "dist")
CONF["workpath"] = os.path.join(PROJECT_DIR, "artifacts", "build")
CONF["warnfile"] = os.path.join(CONF["workpath"], f"warn-{SPEC_NAME}.txt")
CONF["dot-file"] = os.path.join(CONF["workpath"], f"graph-{SPEC_NAME}.dot")
CONF["xref-file"] = os.path.join(CONF["workpath"], f"xref-{SPEC_NAME}.html")
os.makedirs(CONF["distpath"], exist_ok=True)
os.makedirs(CONF["workpath"], exist_ok=True)

ROOT = Path(PROJECT_DIR)


def collect_data(pattern, dest):
    return [(str(path), dest) for path in sorted(ROOT.glob(pattern))]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('resources/icon.ico', 'resources'),
        ('resources/WinTuner.manifest', 'resources'),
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
