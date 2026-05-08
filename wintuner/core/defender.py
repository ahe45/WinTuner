import os

from wintuner.core.commands import run_args


def ensure_defender_exclusions(exe_path: str, app_dir: str, include_folder: bool = False) -> tuple[bool, str]:
    if os.name != "nt":
        return True, "Windows가 아니므로 Defender 예외 등록을 건너뜁니다."
    if not exe_path or not os.path.exists(exe_path):
        return False, f"대상 실행 파일을 찾을 수 없음: {exe_path}"

    script = [
        "try {",
        f"  $exe = {_ps_quote(exe_path)}",
        "  if (Test-Path -LiteralPath $exe) {",
        "    Add-MpPreference -ExclusionPath $exe -ErrorAction SilentlyContinue",
    ]
    if exe_path.lower().endswith(".exe"):
        script.append("    Add-MpPreference -ExclusionProcess $exe -ErrorAction SilentlyContinue")
    script.append("  }")
    if include_folder and app_dir and os.path.isdir(app_dir):
        script.append(f"  Add-MpPreference -ExclusionPath {_ps_quote(app_dir)} -ErrorAction SilentlyContinue")
    script.extend(["  Write-Host '[OK] Defender exclusions ensured.'", "  exit 0", "} catch {", "  Write-Error $_", "  exit 1", "}"])

    try:
        cp = run_args(
            [
                "powershell",
                "-NoProfile",
                "-WindowStyle",
                "Hidden",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                "\n".join(script),
            ],
            check=False,
        )
    except Exception as exc:
        return False, f"예외 처리 중 오류: {exc}"

    if cp.returncode == 0:
        return True, (cp.stdout or "[OK]").strip()
    return False, (cp.stderr or cp.stdout or "Unknown error").strip()


def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"
