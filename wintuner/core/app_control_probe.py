"""Observe EXE/COM enforcement without installing software or changing policy.

Only an unmodified copy of Windows' own whoami.exe is executed, without arguments.
This proves a narrowly scoped process-launch result for the caller's token; it
does not prove MSI enforcement or protection against an administrator.
"""
import ctypes
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

from .commands import hidden_subprocess_kwargs


_DENIED = {"Denied", "DeniedByDefault"}
_ALLOWED = {"Allowed", "AllowedByDefault"}
_SERVICE_SIDS = {"S-1-5-18", "S-1-5-19", "S-1-5-20"}


def _source_path() -> Path:
    # Use Windows' native directory API, never PATH or an executable supplied by
    # the caller. System32 redirection on a 32-bit build selects the OS's x86 copy.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    get_directory = kernel.GetSystemDirectoryW
    get_directory.argtypes = [ctypes.c_wchar_p, ctypes.c_uint]
    get_directory.restype = ctypes.c_uint
    buffer = ctypes.create_unicode_buffer(32768)
    count = get_directory(buffer, len(buffer))
    if not count or count >= len(buffer):
        raise OSError("Windows 시스템 폴더를 확인하지 못했습니다.")
    source = Path(buffer.value) / "whoami.exe"
    info = source.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError("Windows 시험 파일이 일반 파일이 아닙니다.")
    return source


def _run_file(path: Path):
    # No shell, arguments, UAC elevation, installation, or arbitrary payload.
    return subprocess.run(
        [str(path)], shell=False, capture_output=True, timeout=10,
        check=False, cwd=str(path.parent), **hidden_subprocess_kwargs(),
    )


def _result(verified, outcome, details, sid, probes, **extra):
    return {
        "verified": verified,
        "outcome": outcome,
        "details": details,
        "operator_sid": sid,
        "probes": probes,
        "msi_runtime_verified": False,
        **extra,
    }


def verify_runtime(backend, xml: str, expected_blocked: bool) -> dict:
    """Return observed EXE/COM status; errors never become a successful block.

    backend needs snapshot(), evaluate(xml,path,sid), and
    probe_event(path,sid,since)->{matched,event_id,record_id,time}. The latter
    must correlate exact event XML path, TargetUser SID and UTC timestamp.
    The caller may retry this bounded operation while policy changes settle.
    """
    sid = ""
    probes = []
    if sys.platform != "win32" or sys.version_info < (3, 13):
        return _result(False, "unknown", "Windows 실행 검증 환경이 아닙니다.", sid, probes)
    if not isinstance(expected_blocked, bool) or not isinstance(xml, str) or not xml.strip():
        return _result(False, "unknown", "실행 검증 입력이 올바르지 않습니다.", sid, probes)
    try:
        snapshot = backend.snapshot()
        sid = str(snapshot.get("operator_sid", ""))
        if sid in _SERVICE_SIDS or not re.fullmatch(r"S-1-5-21-\d+-\d+-\d+-\d+", sid):
            return _result(False, "unknown", "일반 로그인 사용자 권한에서 실행 검증이 필요합니다.", sid, probes)

        source = _source_path()
        data = source.read_bytes()
        if not data.startswith(b"MZ"):
            raise OSError("Windows 시험 파일의 형식을 확인하지 못했습니다.")
        digest = hashlib.sha256(data).hexdigest()
        # Python >=3.13 creates mkdtemp directories with the Windows 0o700 ACL
        # (current user + administrators). Do not execute from a shared folder.
        base = Path(tempfile.gettempdir()).resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="WinTuner-runtime-", dir=base) as temporary:
            folder = Path(temporary).resolve(strict=True)
            # Verify the exact cleanup target before TemporaryDirectory removes it.
            if folder.parent != base or folder.name != Path(temporary).name:
                raise OSError("시험 임시 폴더의 위치를 확인하지 못했습니다.")
            for extension in (".exe", ".com"):
                path = folder / ("runtime" + extension)
                with path.open("xb") as stream:
                    stream.write(data)
                if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    raise OSError("시험 파일 복사 결과가 원본과 다릅니다.")

                record = {"path": str(path), "extension": extension, "sha256": digest,
                          "outcome": "unknown", "winerror": None, "returncode": None}
                probes.append(record)
                decision = backend.call("evaluate", xml=xml, path=str(path), sid=sid)
                record["decision"] = decision.get("decision")
                # Test-AppLockerPolicy predicts rule decisions even in AuditOnly.
                # During restore a denied prediction can therefore still launch.
                expected_decisions = _DENIED if expected_blocked else _ALLOWED | _DENIED
                if record["decision"] not in expected_decisions:
                    record["error"] = "시험 파일의 정책 판정이 예상과 다릅니다."
                    continue
                since = datetime.now(timezone.utc).isoformat()
                record["since"] = since
                try:
                    completed = _run_file(path)
                    record["returncode"] = completed.returncode
                    # Do not return whoami stdout: no account name is needed.
                    if completed.returncode == 0:
                        record["outcome"] = "allowed"
                    else:
                        record["error"] = "시험 프로세스가 정상 종료되지 않았습니다."
                except OSError as exc:
                    record["winerror"] = getattr(exc, "winerror", None)
                    if record["winerror"] != 1260:
                        record["error"] = "프로세스 생성 오류를 AppLocker 차단으로 확인할 수 없습니다."
                        continue
                    try:
                        # Event delivery can lag CreateProcess's denial. Retry only
                        # this same path/time window, never reuse an older probe.
                        for attempt in range(3):
                            event = backend.call("probe_event", path=str(path), sid=sid, since=since)
                            record["event"] = event
                            record["event_attempts"] = attempt + 1
                            if event.get("matched") is True and event.get("event_id") == 8004:
                                break
                            if attempt < 2:
                                time.sleep(0.2)
                        if event.get("matched") is True and event.get("event_id") == 8004:
                            record["outcome"] = "blocked"
                        else:
                            record["error"] = "실행은 거부됐지만 일치하는 AppLocker 기록을 확인하지 못했습니다."
                    except Exception as exc:
                        record["error"] = "실행 거부 기록을 읽지 못했습니다: " + str(exc)
                except subprocess.TimeoutExpired:
                    record["error"] = "시험 프로세스의 응답 시간이 초과됐습니다."

        outcomes = {record["outcome"] for record in probes}
        expected = "blocked" if expected_blocked else "allowed"
        if outcomes == {expected} and len(probes) == 2:
            detail = "시험 EXE·COM의 실행 차단을 확인했습니다." if expected_blocked else "시험 EXE·COM의 실행 허용을 확인했습니다."
            return _result(True, expected, detail, sid, probes, source=str(source), source_sha256=digest)
        if outcomes == {"allowed"}:
            detail = "차단 대상 시험 EXE·COM이 실행됐습니다."
            outcome = "allowed"
        elif outcomes == {"blocked"}:
            detail = "시험 EXE·COM의 실행이 아직 차단됩니다."
            outcome = "blocked"
        else:
            detail = "시험 EXE·COM의 실행 상태를 확정하지 못했습니다."
            outcome = "unknown"
        return _result(False, outcome, detail, sid, probes, source=str(source), source_sha256=digest)
    except Exception as exc:
        return _result(False, "unknown", "실행 검증을 완료하지 못했습니다: " + str(exc), sid, probes)
