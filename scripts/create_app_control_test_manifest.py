"""Bind the explicit test runner to this build and prohibit tests on its host."""
import hashlib
import json
from pathlib import Path
import sys
import winreg


def main():
    fixture = Path(sys.argv[1]).resolve(strict=True)
    output = Path(sys.argv[2]).resolve()
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                        0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
        machine = winreg.QueryValueEx(key, "MachineGuid")[0]
    manifest = {
        "version": 1,
        "release_ready": False,
        "manual_activation_enabled": True,
        "blocked_machine_sha256": hashlib.sha256(machine.strip().lower().encode("utf-8")).hexdigest(),
        "fixture_sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
        "fixture_relative_path": "app-control-test.msi",
    }
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
