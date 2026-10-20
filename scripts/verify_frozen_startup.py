"""Launch the release EXE without elevation or machine-setting side effects."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    exe = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "artifacts/dist/WinTuner.exe"
    with tempfile.TemporaryDirectory(prefix="wintuner-startup-") as directory:
        report = Path(directory) / "startup.json"
        env = dict(os.environ)
        # Lower privileges for this read-only diagnostic of the unchanged EXE.
        env["__COMPAT_LAYER"] = "RunAsInvoker"
        # Keep the Windows platform plugin in the test, but create no visible UI.
        env["QT_QPA_PLATFORM"] = "windows"
        for name in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "PYTHONPATH"):
            env.pop(name, None)
        system = Path(env.get("SystemRoot", r"C:\Windows"))
        env["PATH"] = os.pathsep.join((str(system / "System32"), str(system)))
        result = subprocess.run([str(exe), "--verify-startup", str(report)], env=env,
                                cwd=directory, timeout=60, capture_output=True)
        data = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
        if result.returncode or not data.get("ok") or data.get("manual_activation_enabled") is not True:
            raise RuntimeError(f"Packaged startup check failed ({result.returncode}): {data}")
        print(f"PASS Release EXE starts with Qt {data['qt_version']} / {data['platform']}")
        print("PASS Main window and app control imports; graphics, widgets and resources")
        guard_report = Path(directory) / "host-guard.json"
        guarded = subprocess.run([str(exe), "--verify-test-host-guard", str(guard_report)], env=env,
                                 cwd=directory, timeout=60, capture_output=True)
        guard = json.loads(guard_report.read_text(encoding="utf-8")) if guard_report.exists() else {}
        if guarded.returncode or not all(guard.get(key) is True for key in (
                "ok", "policy_unchanged", "service_unchanged")) or not (
                    guard.get("source_host_refused") is True or guard.get("test_tools_unavailable") is True):
            raise RuntimeError(f"Packaged source-PC guard check failed ({guarded.returncode}): {guard}")
        print("PASS Policy tests unavailable or source PC refused; policy/service unchanged")


if __name__ == "__main__":
    main()
