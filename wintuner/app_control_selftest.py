"""Explicit, separate-PC test harness. Never imported by normal app startup.

The packaged source PC is refused before any policy, service or MSI operation.
Only the fixed, hash-verified bundled MSI and this exact executable can run.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from .core.app_control import AppControl, WindowsBackend
from .core import app_control_policy as policy
from .core.app_control_probe import _source_path
from .core.commands import hidden_subprocess_kwargs


class SelfTestError(RuntimeError):
    pass


class SourceHostRefused(SelfTestError):
    pass


class SelfTestUnavailable(SelfTestError):
    pass


@dataclass(frozen=True)
class TestContext:
    executable: Path
    executable_sha256: str
    fixture: Path
    fixture_sha256: str
    snapshot: dict
    machine_sha256: str

    @property
    def result_path(self):
        return self.executable.parent / "tests-result.json"


def _sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _machine_sha256(machine):
    return hashlib.sha256(machine.strip().lower().encode("utf-8")).hexdigest()


def _write_json(path, data):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".pending")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _guard(service):
    if not getattr(sys, "frozen", False) or not getattr(sys, "_MEIPASS", None):
        raise SelfTestError("별도 테스트용으로 빌드한 EXE에서만 검사를 실행할 수 있습니다.")
    bundle = Path(sys._MEIPASS).resolve(strict=True)
    manifest_path = bundle / "resources/app-control-test-build.json"
    if not manifest_path.exists():
        raise SelfTestUnavailable("일반 배포 빌드에는 자동 시험 도구가 포함되지 않습니다.")
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise SelfTestError("빌드에 포함된 시험 정보를 찾지 못했습니다.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    blocked = manifest.get("blocked_machine_sha256", "")
    fixture_hash = manifest.get("fixture_sha256", "")
    if (not re.fullmatch(r"[a-f0-9]{64}", blocked) or
            not re.fullmatch(r"[a-f0-9]{64}", fixture_hash) or
            manifest.get("fixture_relative_path") != "app-control-test.msi"):
        raise SelfTestError("빌드 시험 정보의 형식이 올바르지 않습니다.")
    snapshot = service.backend.snapshot()
    machine = snapshot.get("machine", "")
    if not isinstance(machine, str) or not machine.strip():
        raise SelfTestError("PC 식별 정보를 확인하지 못했습니다.")
    machine_hash = _machine_sha256(machine)
    if machine_hash == blocked:
        raise SourceHostRefused("이 EXE를 만든 작업 PC에서는 차단 시험을 실행할 수 없습니다. 별도 테스트 PC로 옮겨 주세요.")
    if not snapshot.get("admin"):
        raise SelfTestError("테스트 EXE를 관리자 권한으로 실행하세요.")
    if not snapshot.get("supported") or snapshot.get("managed"):
        raise SelfTestError("지원되는 독립 테스트 PC에서만 검사할 수 있습니다. 회사 관리 PC는 제외됩니다.")
    if (policy.signature(snapshot["local"]) != policy.signature(snapshot["effective"]) or
            policy.has_policy(snapshot["local"]) or policy.has_policy(snapshot["effective"])):
        raise SelfTestError("기존 AppLocker 정책이 있는 PC에서는 시험을 시작하지 않습니다.")
    state = service.store.read()
    if state and (state.get("phase") != "restored" or state.get("machine") != machine):
        raise SelfTestError("이전 제한의 복원 기록부터 확인해야 합니다. 새 시험을 시작하지 않았습니다.")
    executable = Path(sys.executable).resolve(strict=True)
    fixture = executable.parent / "app-control-test.msi"
    if fixture.is_symlink() or not fixture.is_file() or fixture.resolve(strict=True).parent != executable.parent:
        raise SelfTestError("EXE와 같은 폴더의 시험용 MSI를 찾지 못했습니다.")
    if _sha256(fixture) != fixture_hash:
        raise SelfTestError("시험용 MSI가 빌드 원본과 다릅니다. 실행하지 않았습니다.")
    return TestContext(executable, _sha256(executable), fixture, fixture_hash, snapshot, machine_hash)


def verify_selftest_guard(report_path):
    """Read-only check: test tools are absent or the source PC is refused."""
    service = AppControl(validation_mode=True)
    result = {"ok": False, "read_only": True, "source_host_refused": False,
              "policy_unchanged": False, "service_unchanged": False}
    code = 2
    try:
        before = service.backend.snapshot()
        try:
            _guard(service)
            result["decision"] = "eligible_separate_test_pc"
            code = 1
        except SourceHostRefused as exc:
            result.update(source_host_refused=True, decision="refused_source_pc", message=str(exc))
            code = 0
        except SelfTestUnavailable as exc:
            result.update(test_tools_unavailable=True, decision="test_tools_not_bundled", message=str(exc))
            code = 0
        after = service.backend.snapshot()
        result["policy_unchanged"] = all(before[key] == after[key] for key in ("local", "effective"))
        result["service_unchanged"] = all(before[key] == after[key] for key in
                                           ("service_status", "service_start", "service_delayed"))
        result["ok"] = bool((result["source_host_refused"] or result.get("test_tools_unavailable"))
                            and result["policy_unchanged"] and result["service_unchanged"])
        if not result["policy_unchanged"] or not result["service_unchanged"]:
            code = 2
    except Exception as exc:
        result["error"] = str(exc)
        code = 2
    _write_json(Path(report_path), result)
    return code


def _check_executable(context):
    if _sha256(context.executable) != context.executable_sha256:
        raise SelfTestError("테스트 EXE가 검사 시작 이후 변경되어 실행을 중단했습니다.")


def _run_msi(context, name):
    if name not in ("before", "blocked", "restored", "crash-released"):
        raise SelfTestError("알 수 없는 MSI 시험 단계입니다.")
    if _sha256(context.fixture) != context.fixture_sha256:
        raise SelfTestError("시험용 MSI가 변경되어 실행하지 않았습니다.")
    installer = _source_path().parent / "msiexec.exe"
    if not installer.is_file():
        raise SelfTestError("Windows Installer 실행 파일을 찾지 못했습니다.")
    log = context.executable.parent / ("tests-msi-" + name + ".log")
    since = datetime.now(timezone.utc).isoformat()
    completed = subprocess.run(
        [str(installer), "/i", str(context.fixture), "/qn", "/norestart", "/l*v", str(log)],
        shell=False, capture_output=True, timeout=60, check=False,
        cwd=str(context.executable.parent), **hidden_subprocess_kwargs(),
    )
    return {"returncode": completed.returncode, "since": since,
            "path": str(context.fixture), "sha256": context.fixture_sha256, "log": str(log)}


def _msi_block_event(service, context, since):
    event = {}
    for attempt in range(3):
        event = service.backend.call("probe_event", path=str(context.fixture),
                                     sid=context.snapshot["operator_sid"], since=since)
        if event.get("matched") is True and event.get("event_id") == 8007:
            return event
        if attempt < 2:
            time.sleep(0.2)
    raise SelfTestError("MSI 실행은 거부됐지만 일치하는 AppLocker 차단 기록을 확인하지 못했습니다.")


def _verify_recovery_exe(context):
    _check_executable(context)
    output = context.executable.parent / "tests-startup-result.json"
    # Remove only our exact prior report; an old success must never pass a new run.
    output.unlink(missing_ok=True)
    completed = subprocess.run(
        [str(context.executable), "--verify-startup", str(output)], shell=False,
        capture_output=True, timeout=60, check=False, cwd=str(context.executable.parent),
        **hidden_subprocess_kwargs(),
    )
    data = json.loads(output.read_text(encoding="utf-8")) if output.is_file() else {}
    if completed.returncode != 0 or data.get("ok") is not True:
        raise SelfTestError("차단 중 WinTuner 복원 도구의 재실행을 확인하지 못했습니다.")
    return {"returncode": completed.returncode, "report": data, "path": str(output)}


def _require_runtime(service, xml, blocked):
    evidence = service.backend.verify_runtime(xml, blocked)
    if not evidence.get("verified"):
        raise SelfTestError(evidence.get("details", "실제 실행 상태를 확인하지 못했습니다."))
    return evidence


def _wait_for_watchdog(service, context, previous_operation, progress, timeout=100):
    state = service.store.read()
    if (not state or state.get("machine") != context.snapshot["machine"] or
            state.get("operation_id") == previous_operation):
        raise SelfTestError("강제 종료 시험의 새 복원 기록을 확인하지 못했습니다.")
    operation = state.get("operation_id", "")
    if not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", operation):
        raise SelfTestError("강제 종료 시험의 작업 식별자가 올바르지 않습니다.")
    expected = service.store.path.resolve() / ("watchdog-" + operation + "-result.json")
    actual = Path(state.get("watchdog", {}).get("result_path", "")).resolve()
    if actual != expected:
        raise SelfTestError("자동 복구 결과 경로가 일치하지 않습니다.")
    deadline = time.monotonic() + timeout
    next_message = 0
    while time.monotonic() < deadline:
        if actual.is_file():
            result = json.loads(actual.read_text(encoding="utf-8"))
            if result.get("operation_id") != operation or result.get("status") not in ("recovered", "already_released"):
                raise SelfTestError("자동 복구가 완료되지 않았습니다: " + str(result.get("status", "unknown")))
            snapshot = service.backend.snapshot()
            evidence = _require_runtime(service, snapshot["effective"], False)
            return {"watchdog": result, "runtime": evidence, "operation_id": operation}
        if time.monotonic() >= next_message:
            progress("강제 종료 후 Windows의 자동 복구를 기다리고 있습니다.")
            next_message = time.monotonic() + 10
        time.sleep(1)
    raise SelfTestError("자동 복구 대기 시간이 초과됐습니다. 일반 복원을 시도합니다.")


def _crash_test(service, context, progress):
    _check_executable(context)
    previous = service.store.read() or {}
    child = subprocess.Popen(
        [str(context.executable), "--app-control-crash-probe"], shell=False,
        cwd=str(context.executable.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        **hidden_subprocess_kwargs(),
    )
    try:
        code = child.wait(timeout=100)
    except subprocess.TimeoutExpired:
        # This is only the child created immediately above, never another app.
        child.kill()
        child.wait(timeout=10)
        raise SelfTestError("강제 종료 시험 프로세스가 응답하지 않아 종료했습니다.")
    if code != 79:
        raise SelfTestError(f"강제 종료 시험이 예정된 단계에 도달하지 못했습니다. 종료 코드: {code}")
    result = _wait_for_watchdog(service, context, previous.get("operation_id"), progress)
    result["child_returncode"] = code
    msi = _run_msi(context, "crash-released")
    result["msi"] = msi
    if msi["returncode"] != 0:
        raise SelfTestError("자동 복구 후 시험 MSI가 다시 실행되지 않았습니다.")
    service.restore()
    return result


def _snapshot_report(snapshot):
    keys = ("build", "admin", "supported", "managed", "operator_sid", "local", "effective",
            "service_status", "service_start", "service_delayed")
    return {key: snapshot.get(key) for key in keys}


def run_suite(service=None, progress=None, run_crash=True):
    """Run a guarded suite; dependencies are replaceable with mocks in unit tests."""
    service = service or AppControl(validation_mode=True)
    progress = progress or (lambda message: None)
    report = {"version": 1, "ok": False, "started_utc": datetime.now(timezone.utc).isoformat(),
              "steps": [], "errors": [], "cleanup": {"attempted": False, "restored": False},
              "coverage": {"current_admin_token": "not_tested", "exe_com": "not_tested",
                           "msi": "not_tested", "recovery_exe": "not_tested", "crash_recovery": "not_tested",
                           "standard_user": "not_tested", "new_user": "not_tested", "reboot": "not_tested"}}
    context = None
    mutation_started = False
    failed = False

    def log(message):
        # Logging and UI callbacks must never prevent the finally restoration.
        try:
            progress(message)
        except Exception as exc:
            report.setdefault("log_errors", []).append(str(exc))
        if context:
            try:
                with (context.executable.parent / "tests-result.log").open("a", encoding="utf-8") as stream:
                    stream.write(datetime.now(timezone.utc).isoformat() + " " + message + "\n")
            except Exception as exc:
                report.setdefault("log_errors", []).append(str(exc))

    def step(name, evidence):
        report["steps"].append({"name": name, "evidence": evidence})
        _write_json(context.result_path, report)

    try:
        context = _guard(service)  # All boundary checks precede MSI/policy/service work.
        report.update(machine_sha256=context.machine_sha256, exe_sha256=context.executable_sha256,
                      fixture_sha256=context.fixture_sha256, baseline=_snapshot_report(context.snapshot))
        _write_json(context.result_path, report)  # Fail before applying if results cannot be saved.
        log("테스트 PC 확인 완료. 차단 전 실행 상태를 검사합니다.")
        step("baseline_runtime", _require_runtime(service, context.snapshot["effective"], False))
        msi = _run_msi(context, "before")
        step("baseline_msi", msi)
        if msi["returncode"] != 0:
            raise SelfTestError("차단 전부터 시험 MSI가 정상 실행되지 않아 정책을 변경하지 않았습니다.")
        log("차단을 켜고 EXE·COM·MSI의 실제 실행 거부를 검사합니다.")
        mutation_started = True
        report["policy_changes_started"] = True
        enabled = service.enable()
        if not enabled.get("enabled"):
            raise SelfTestError("차단 적용과 실제 실행 검사 완료를 확인하지 못했습니다.")
        step("enabled", enabled)
        msi = _run_msi(context, "blocked")
        step("blocked_msi_process", msi)
        if msi["returncode"] != 1625:
            raise SelfTestError(f"차단 중 시험 MSI의 정책 거부를 확인하지 못했습니다. 종료 코드: {msi['returncode']}")
        step("blocked_msi_event", _msi_block_event(service, context, msi["since"]))
        step("recovery_exe", _verify_recovery_exe(context))
        report["coverage"]["recovery_exe"] = "passed"
        log("차단을 끄고 원래 정책과 실행 가능 상태를 검사합니다.")
        step("restored", service.restore())
        snapshot = service.backend.snapshot()
        step("restored_runtime", _require_runtime(service, snapshot["effective"], False))
        msi = _run_msi(context, "restored")
        step("restored_msi", msi)
        if msi["returncode"] != 0:
            raise SelfTestError("차단 해제 후 시험 MSI가 정상 실행되지 않았습니다.")
        report["coverage"].update(current_admin_token="passed", exe_com="passed", msi="passed")
        if run_crash:
            log("검증 프로세스를 의도적으로 종료해 자동 복구를 검사합니다. 약 1분 이상 걸립니다.")
            step("crash_recovery", _crash_test(service, context, log))
            report["coverage"]["crash_recovery"] = "passed"
        else:
            report["coverage"]["crash_recovery"] = "skipped"
    except Exception as exc:
        failed = True
        report["errors"].append(str(exc))
        try:
            log("검사 중단: " + str(exc))
        except Exception:
            pass
    finally:
        if context and mutation_started:
            try:
                state = service.store.read()
                if state and state.get("machine") == context.snapshot["machine"] and state.get("phase") != "restored":
                    report["cleanup"]["attempted"] = True
                    log("남은 제한을 원래 정책으로 복원하고 있습니다.")
                    service.restore()
                final = service.backend.snapshot()
                report["final"] = _snapshot_report(final)
                baseline_equal = (policy.signature(final["local"]) == policy.signature(context.snapshot["local"]) and
                                  policy.signature(final["effective"]) == policy.signature(context.snapshot["effective"]))
                if not baseline_equal:
                    raise SelfTestError("시험 전 정책과 최종 정책이 일치하지 않습니다.")
                evidence = _require_runtime(service, final["effective"], False)
                report["cleanup"].update(restored=True, runtime=evidence,
                    service_configuration_retained=any(final.get(key) != context.snapshot.get(key)
                        for key in ("service_status", "service_start", "service_delayed")))
            except Exception as exc:
                failed = True
                report["errors"].append("최종 복원 확인 실패: " + str(exc))
        report["ok"] = bool(context and mutation_started and not failed and report["cleanup"]["restored"])
        report["completed_utc"] = datetime.now(timezone.utc).isoformat()
        if context:
            try:
                _write_json(context.result_path, report)
                log("검사가 끝났습니다. 결과 파일: " + str(context.result_path))
            except Exception as exc:
                report["ok"] = False
                report["errors"].append("결과 저장 실패: " + str(exc))
    return report


class CrashProbeBackend(WindowsBackend):
    def __init__(self):
        self.context = None

    def arm_watchdog(self, state):
        return self.call("watchdog_arm", operation_id=state["operation_id"],
                         expected_xml=state["last_policy"], release_xml=policy.audit_policy(state["last_policy"]),
                         deadline_seconds=60)

    def disarm_watchdog(self, state):
        evidence = state.get("runtime_evidence", {})
        if (self.context and state.get("phase") == "active" and not state.get("watchdog_disarmed") and state.get("mode") == "Enabled" and
                evidence.get("verified") is True and evidence.get("outcome") == "blocked"):
            _write_json(self.context.executable.parent / "tests-crash-result.json",
                        {"operation_id": state["operation_id"], "intentional_exit": 79, "runtime_evidence": evidence})
            # Simulate process death after verified enforcement but before the
            # controller can disarm the separately scheduled recovery.
            os._exit(79)
        return super().disarm_watchdog(state)


def _run_crash_child():
    backend = CrashProbeBackend()
    service = AppControl(backend=backend, validation_mode=True)
    context = None
    attempted = False
    try:
        context = _guard(service)
        backend.context = context
        attempted = True
        service.enable()
        raise SelfTestError("강제 종료 지점이 실행되지 않았습니다.")
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}
        if context and attempted:
            try:
                state = service.store.read()
                if state and state.get("machine") == context.snapshot["machine"] and state.get("phase") != "restored":
                    service.restore()
            except Exception as restore:
                result["restore_error"] = str(restore)
        if context:
            _write_json(context.executable.parent / "tests-crash-result.json", result)
        return 2


def run_selftest_gui(crash_child=False):
    if crash_child:
        return _run_crash_child()
    from PySide6.QtCore import QThread, Signal
    from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

    class Worker(QThread):
        progress = Signal(str)
        result = Signal(object)

        def __init__(self, include_crash, parent):
            super().__init__(parent)
            self.include_crash = include_crash

        def run(self):
            self.result.emit(run_suite(progress=self.progress.emit, run_crash=self.include_crash))

    class TestDialog(QDialog):
        def __init__(self):
            super().__init__()
            self.worker = None
            self.setWindowTitle("WinTuner — 별도 PC 차단·복구 검사")
            self.resize(680, 510)
            layout = QVBoxLayout(self)
            info = QLabel("작업에 사용하지 않는 별도 테스트 PC에서 실행하세요.\n"
                          "이 PC의 실행 제한을 잠시 켠 뒤 해제하고, 자동 복구까지 검사합니다.\n"
                          "Windows Application Identity 서비스는 검사 후 자동 시작 상태로 남습니다.\n"
                          "다른 사용자 계정과 재부팅 후 동작은 이번 자동 검사에 포함되지 않습니다.")
            info.setWordWrap(True)
            layout.addWidget(info)
            self.crash = QCheckBox("의도적인 프로세스 종료 후 자동 복구도 검사 (약 1분 이상)")
            self.crash.setChecked(True)
            layout.addWidget(self.crash)
            self.output = QPlainTextEdit()
            self.output.setReadOnly(True)
            layout.addWidget(self.output)
            self.summary = QLabel("검사 시작을 누르기 전에는 정책을 변경하지 않습니다.")
            self.summary.setWordWrap(True)
            layout.addWidget(self.summary)
            buttons = QHBoxLayout()
            self.start_button = QPushButton("검사 시작")
            self.start_button.clicked.connect(self.start_test)
            self.close_button = QPushButton("닫기")
            self.close_button.clicked.connect(self.reject)
            buttons.addWidget(self.start_button)
            buttons.addStretch()
            buttons.addWidget(self.close_button)
            layout.addLayout(buttons)

        def start_test(self):
            if self.worker:
                return
            self.start_button.setEnabled(False)
            self.close_button.setEnabled(False)
            self.crash.setEnabled(False)
            self.summary.setText("검사 및 복원 중입니다. 완료될 때까지 창을 닫지 마세요.")
            self.worker = Worker(self.crash.isChecked(), self)
            self.worker.progress.connect(self.output.appendPlainText)
            self.worker.result.connect(self.show_result)
            self.worker.finished.connect(self.finished_test)
            self.worker.start()

        def show_result(self, result):
            if result["ok"]:
                self.summary.setText("선택한 자동 검사 통과 · 원래 정책과 실행 허용 복원 확인. 다른 계정·재부팅 검사는 아직 필요합니다.")
            else:
                self.summary.setText("검사가 통과하지 못했습니다. 아래 기록과 tests-result.json을 확인하세요.")
                self.output.appendPlainText("\n".join(result["errors"]))

        def finished_test(self):
            worker = self.worker
            self.worker = None
            worker.deleteLater()
            self.close_button.setEnabled(True)
            # A new invocation performs a fresh baseline guard before another run.

        def reject(self):
            if self.worker is None:
                super().reject()

        def closeEvent(self, event):
            if self.worker is not None:
                event.ignore()
            else:
                event.accept()

    app = QApplication.instance() or QApplication([])
    dialog = TestDialog()
    dialog.exec()
    return 0
