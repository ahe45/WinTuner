"""Read-only Windows integration checks. Never applies policy or runs fixtures."""
import base64
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from wintuner.core.app_control import WindowsBackend
from wintuner.core.app_control_policy import build_machine_policy, signature
from wintuner.core.commands import hidden_subprocess_kwargs


def main():
    backend = WindowsBackend()
    before = backend.snapshot()
    if not before["supported"]:
        raise RuntimeError("A supported Windows PC is required.")
    target = before["operator_sid"]
    with tempfile.TemporaryDirectory(prefix="wintuner-policy-test-") as directory:
        directory = Path(directory)
        approved = directory / "approved.exe"
        renamed = directory / "renamed.com"
        modified = directory / "modified.exe"
        shutil.copyfile(sys.executable, approved)
        shutil.copyfile(approved, renamed)
        shutil.copyfile(approved, modified)
        # Change PE content, not the excluded checksum/signature/overlay fields.
        content = bytearray(modified.read_bytes())
        content[1024] ^= 1
        modified.write_bytes(content)
        msi = directory / "sample.msi"
        encoded_path = base64.b64encode(str(msi).encode("utf-8")).decode()
        script = r'''
$ErrorActionPreference='Stop'
$path=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('PATH_BASE64'))
$installer=New-Object -ComObject WindowsInstaller.Installer
$db=$installer.GetType().InvokeMember('OpenDatabase','InvokeMethod',$null,$installer,@($path,3))
$db.GetType().InvokeMember('Commit','InvokeMethod',$null,$db,$null) | Out-Null
[Runtime.InteropServices.Marshal]::FinalReleaseComObject($db) | Out-Null
[Runtime.InteropServices.Marshal]::FinalReleaseComObject($installer) | Out-Null
'''.replace("PATH_BASE64", encoded_path)
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                        base64.b64encode(script.encode("utf-16-le")).decode()], check=True,
                       capture_output=True, **hidden_subprocess_kwargs())
        hashes = backend.hashes([str(approved)])
        xml = build_machine_policy([item["condition"] for item in hashes])
        backend.call("preflight", xml=xml, paths=[str(approved)], check_existing=False)
        checks = [
            ("Windows shell allowed", r"C:\Windows\explorer.exe", target, "Allowed"),
            ("Unapproved executable denied for operator", str(ROOT / "data/Wub/Wub_x64.exe"), target, "DeniedByDefault"),
            ("Approved file allowed", str(approved), target, "Allowed"),
            ("Same hash after rename allowed", str(renamed), target, "Allowed"),
            ("Modified executable denied", str(modified), target, "DeniedByDefault"),
            ("MSI denied", str(msi), target, "Denied"),
        ]
        for user in before["users"]:
            checks.append(("Other account denied", str(modified), user["sid"], "DeniedByDefault"))
        for name, path, sid, expected in checks:
            result = backend.call("evaluate", xml=xml, path=path, sid=sid)
            assert result["decision"] == expected, (name, result)
            if expected != "DeniedByDefault":
                assert result["rule"], ("Missing matching rule", name)
            print("PASS", name)
    after = backend.snapshot()
    assert signature(before["local"]) == signature(after["local"])
    assert signature(before["effective"]) == signature(after["effective"])
    assert before["service_status"] == after["service_status"]
    assert before["service_start"] == after["service_start"]
    print("PASS Host policies and service unchanged")


if __name__ == "__main__":
    main()
