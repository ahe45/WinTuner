import os
import shutil
import base64
import json
import re
import subprocess
import tempfile
from pathlib import Path

from wintuner.core.paths import get_app_dir, resource_path
from wintuner.core.commands import hidden_subprocess_kwargs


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
IRON_SHORTCUT_NAME = "온라인 논술채점 시스템"


def get_chromium_default_dir() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "Chromium", "User Data", "Default")


def get_chrome_default_dir() -> str:
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "Google", "Chrome", "User Data", "Default")


def chromium_disable_autofill(log_fn=None) -> bool:
    src = Path(get_app_dir()) / "data" / "sub" / "chromium"
    if not src.is_dir():
        raise FileNotFoundError(f"원본 폴더가 없습니다: {src}")

    dst = Path(get_chromium_default_dir())
    resolved_dst = dst.resolve()
    if resolved_dst != dst.parent.resolve() / "Default":
        raise ValueError(f"대상 폴더가 다른 위치로 연결되어 있습니다: {dst}")
    resolved_src = src.resolve()
    if (resolved_src == resolved_dst or resolved_src in resolved_dst.parents
            or resolved_dst in resolved_src.parents):
        raise ValueError("원본 폴더와 대상 폴더가 겹칩니다.")

    # Validate the complete replacement before changing files or shortcuts.
    preferences = (src / "Preferences").read_bytes()
    if not isinstance(json.loads(preferences.decode("utf-8-sig")), dict):
        raise ValueError("Preferences는 JSON 객체여야 합니다.")
    if (dst / "Preferences").is_symlink():
        raise ValueError("Preferences가 다른 위치로 연결되어 있습니다.")
    if not (src / "Extensions").is_dir():
        raise FileNotFoundError(f"원본 확장 폴더가 없습니다: {src / 'Extensions'}")
    extensions_dst = dst / "Extensions"
    if extensions_dst.resolve() != resolved_dst / "Extensions":
        raise ValueError(f"확장 폴더가 다른 위치로 연결되어 있습니다: {extensions_dst}")
    # Reject running Iron before changing its preferences or extension files.
    installation = _iron_windows("Inspect")
    extension_paths = _prepare_iron_extensions(src, dst)
    shortcut = None
    if extension_paths:
        shortcut_result = _iron_windows(
            "Shortcut", exe=installation["exe"],
            desktop=installation["desktop"], paths=[str(p) for p in extension_paths],
            shortcut_name=IRON_SHORTCUT_NAME,
            common_desktop=installation.get("common_desktop"),
        )
        shortcut = shortcut_result["shortcut"]
        if log_fn:
            log_fn(f"[Iron] 기존 바탕화면 Iron 바로가기 {shortcut_result.get('removed_shortcuts', 0)}개 삭제")
    if log_fn:
        log_fn(f"[Iron] 설정 원본: {src / 'Preferences'}")
        log_fn(f"[Iron] 설정 대상: {dst / 'Preferences'}")

    dst.mkdir(parents=True, exist_ok=True)
    extensions_dst.mkdir(parents=True, exist_ok=True)
    for child in extensions_dst.iterdir():
        if child.is_symlink() or not child.is_dir():
            child.unlink()
        else:
            shutil.rmtree(child)
    shutil.copytree(src / "Extensions", extensions_dst, dirs_exist_ok=True)
    _write_iron_preferences(dst / "Preferences", preferences)
    if log_fn:
        log_fn("[Iron] Preferences 덮어쓰기 및 Default\\Extensions 전체 교체 완료")
    if log_fn and shortcut:
        log_fn(f"[Iron] 확장 {len(extension_paths)}개 준비 완료. 실행 바로가기: {shortcut}")
        log_fn(f"[Iron] {IRON_SHORTCUT_NAME} 바로가기로 실행하면 확장 자동 로드 및 "
               "http://192.168.0.251 키오스크 모드로 접속합니다.")
    return True


def _write_iron_preferences(target: Path, preferences: bytes) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=target.parent,
                                         prefix="Preferences-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(preferences)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def _prepare_iron_extensions(src: Path, profile: Path) -> list[Path]:
    """Keep unpacked extensions outside the browser-managed install directory."""
    selected = []
    extension_root = src / "Extensions"
    if not extension_root.is_dir():
        return []
    for extension in sorted(extension_root.iterdir()):
        if not extension.is_dir():
            continue
        if not re.fullmatch(r"[a-p]{32}", extension.name):
            raise ValueError(f"확장 ID가 올바르지 않습니다: {extension.name}")
        versions = []
        for manifest in extension.glob("*/manifest.json"):
            data = json.loads(manifest.read_text(encoding="utf-8-sig"))
            version = str(data.get("version", ""))
            if not re.fullmatch(r"\d+(?:\.\d+){0,3}", version):
                raise ValueError(f"확장 버전이 올바르지 않습니다: {manifest}")
            versions.append((tuple(int(n) for n in version.split(".")), manifest.parent))
        if not versions:
            raise ValueError(f"확장 manifest.json이 없습니다: {extension}")
        selected.append((extension.name, max(versions, key=lambda item: item[0])[1]))

    base = profile.parents[2] / "WinTuner" / "IronExtensions"
    paths = []
    for extension_id, source in selected:
        target = base / extension_id / source.name
        # Never follow a redirected directory when replacing persistent files.
        if target.resolve() != target.absolute():
            raise ValueError(f"확장 보관 경로가 다른 위치로 연결되어 있습니다: {target}")
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target)
        for original in source.rglob("*"):
            if original.is_file():
                copied = target / original.relative_to(source)
                if original.read_bytes() != copied.read_bytes():
                    raise OSError(f"확장 파일 복사 검증 실패: {copied}")
        paths.append(target)
    return paths


def _iron_windows(action: str, **payload) -> dict:
    script = resource_path("wintuner/core/iron_windows.ps1")
    command = "& '" + script.replace("'", "''") + "' -Action '" + action + "'"
    system_dir = "Sysnative" if os.environ.get("PROCESSOR_ARCHITEW6432") else "System32"
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / system_dir / "WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-EncodedCommand", base64.b64encode(command.encode("utf-16-le")).decode("ascii")],
        input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), capture_output=True,
        **hidden_subprocess_kwargs(),
    )
    try:
        data = json.loads(result.stdout.decode("utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError("Iron 실행 설정 도우미의 응답을 읽을 수 없습니다.") from exc
    if result.returncode or not data.get("ok"):
        raise RuntimeError(data.get("error", "Iron 실행 설정에 실패했습니다."))
    return data["result"]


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
