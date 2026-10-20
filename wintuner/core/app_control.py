"""AppLocker service, durable rollback journal and read-only diagnostics."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid

from . import app_control_policy as policy
from .commands import hidden_subprocess_kwargs
from .paths import resource_path, get_app_dir

_PROCESS_LOCK = threading.Lock()


class PolicyError(RuntimeError):
    pass


class WindowsBackend:
    def call(self, action: str, _timeout=None, **payload):
        if os.name != "nt":
            raise PolicyError("Windows에서만 사용할 수 있습니다.")
        system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        # Always use Windows PowerShell; AppLocker is not a PowerShell Core API.
        system_dir = "Sysnative" if os.environ.get("PROCESSOR_ARCHITEW6432") else "System32"
        exe = system / system_dir / "WindowsPowerShell/v1.0/powershell.exe"
        script = resource_path("wintuner/core/app_control_windows.ps1")
        if action.startswith("watchdog_"):
            script = resource_path("wintuner/core/app_control_watchdog.ps1")
            action = action.removeprefix("watchdog_").capitalize()
        command = "& '" + script.replace("'", "''") + "' -Action '" + action + "'"
        encoded = base64.b64encode(command.encode("utf-16-le")).decode("ascii")
        try:
            result = subprocess.run(
                [str(exe), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
                input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), capture_output=True,
                # Never kill an in-flight policy write. The dialog stays responsive
                # and cannot be closed while a mutation is in progress.
                timeout=_timeout if _timeout is not None else (None if action in ("set_policy", "service", "prepare_store", "Arm", "Disarm", "Recover") else 120),
                **hidden_subprocess_kwargs(),
            )
        except subprocess.TimeoutExpired as exc:
            raise PolicyError("조회 시간이 초과되었습니다. 정책 적용 여부를 단정할 수 없습니다.") from exc
        try:
            data = json.loads(result.stdout.decode("utf-8-sig").strip())
        except (ValueError, UnicodeError) as exc:
            error = result.stderr.decode("utf-8", errors="replace")[-1500:]
            raise PolicyError(f"Windows 응답을 읽지 못했습니다. {error}") from exc
        if result.returncode or not data.get("ok"):
            raise PolicyError(data.get("error", "Windows 정책 작업에 실패했습니다."))
        return data["result"]

    def snapshot(self):
        return self.call("snapshot")

    def hashes(self, paths):
        return self.call("hashes", paths=list(paths))["files"]

    def set_policy(self, xml, before):
        return self.call("set_policy", xml=xml, expected_local=before["local"],
                         expected_effective=before["effective"], expected_operation=before.get("_operation_id"))

    def service(self, start, delayed=False, run=False):
        return self.call("service", start=start, delayed=delayed, run=run)

    def verify_runtime(self, xml, expected_blocked):
        from .app_control_probe import verify_runtime
        backend = self
        deadline = time.monotonic() + 20

        class BoundedQueries:
            def call(self, action, **payload):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise PolicyError("실행 검증 제한 시간이 지났습니다.")
                return backend.call(action, _timeout=min(4, remaining), **payload)

            def snapshot(self):
                return self.call("snapshot")

        return verify_runtime(BoundedQueries(), xml, expected_blocked)

    def arm_watchdog(self, state):
        return self.call("watchdog_arm", operation_id=state["operation_id"],
                         expected_xml=state["last_policy"],
                         release_xml=policy.audit_policy(state["last_policy"]),
                         deadline_seconds=120)

    def disarm_watchdog(self, state):
        return self.call("watchdog_disarm", operation_id=state["operation_id"])

    def check_watchdog(self, state):
        lease = state["watchdog"]
        if Path(lease["result_path"]).exists():
            raise PolicyError("자동 복구가 시작되어 차단 적용을 중단합니다.")
        deadline = datetime.fromisoformat(lease["deadline_utc"].replace("Z", "+00:00"))
        if (deadline - datetime.now(timezone.utc)).total_seconds() < 15:
            raise PolicyError("안전하게 확인할 시간이 부족해 차단 적용을 중단합니다.")


class StateStore:
    def __init__(self, path=None):
        self.path = Path(path) if path else Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "WinTuner/AppControl"

    def read(self):
        file = self.path / "state.json"
        try:
            state = json.loads(file.read_text(encoding="utf-8"))
            if (not isinstance(state, dict) or state["version"] != 1 or
                    not state["machine"] or not isinstance(state["baseline"], dict) or
                    not state["baseline"].get("local")):
                raise ValueError("invalid state")
            return state
        except FileNotFoundError:
            return None
        except (ValueError, KeyError, OSError) as exc:
            raise PolicyError("복원 기록을 읽을 수 없습니다. 백업을 보존하며 작업을 중단합니다.") from exc

    def write(self, state):
        temporary = self.path / "state.pending.json"
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, self.path / "state.json")

    @contextmanager
    def lock(self):
        import msvcrt
        with (self.path / "operation.lock").open("a+b") as stream:
            stream.seek(0, 2)
            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise PolicyError("다른 WinTuner에서 실행 제한을 변경하고 있습니다.") from exc
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


class AppControl:
    def __init__(self, backend=None, store=None, validation_mode=False):
        self.backend = backend or WindowsBackend()
        self.store = store or StateStore()
        # Callers explicitly opt into policy activation. The normal UI opts in
        # for the authorized test-PC build; recovery never depends on this flag.
        self.validation_mode = validation_mode

    def _verify_runtime(self, xml, expected_blocked):
        result = self.backend.verify_runtime(xml, expected_blocked)
        if not result.get("verified"):
            raise PolicyError("실제 실행 검사에 실패했습니다. " + result.get("details", "상태를 확인할 수 없습니다."))
        return result

    @contextmanager
    def _mutation(self):
        if not _PROCESS_LOCK.acquire(blocking=False):
            raise PolicyError("실행 제한 작업이 이미 진행 중입니다.")
        try:
            prepared = self.backend.call("prepare_store")
            if Path(prepared["path"]).resolve() != self.store.path.resolve():
                raise PolicyError("백업 경로가 일치하지 않습니다.")
            with self.store.lock():
                yield
        finally:
            _PROCESS_LOCK.release()

    @staticmethod
    def _validate_machine(snapshot, state=None):
        if not snapshot["admin"]:
            raise PolicyError("관리자 권한으로 WinTuner를 실행하세요.")
        if not snapshot["supported"]:
            raise PolicyError("지원 조건을 충족하지 않습니다. Windows 버전·업데이트와 AppLocker 기능을 확인하세요.")
        if snapshot["managed"]:
            raise PolicyError("도메인 또는 MDM 관리 PC입니다. 첫 버전은 독립된 로컬 PC만 변경할 수 있습니다.")
        if signature_diff(snapshot):
            raise PolicyError("로컬 정책과 실제 적용 정책이 다릅니다. 외부 정책을 보존하며 중단합니다.")
        if state and snapshot["machine"] != state["machine"]:
            raise PolicyError("다른 PC에서 생성한 복원 기록입니다.")

    def status(self):
        snapshot = self.backend.snapshot()
        state = self.store.read()
        active = state and state.get("phase") != "restored"
        title, details = "차단 꺼짐", "설치파일 실행 제한이 꺼져 있습니다."
        if not snapshot["supported"]:
            title, details = "지원되지 않음", f"Windows 빌드 {snapshot['build']} / AppLocker 사용 조건을 확인하세요."
        elif snapshot["managed"]:
            title, details = "외부 관리 PC — 확인 제한", "도메인·MDM 정책은 이 화면에서 변경하지 않습니다."
        elif active:
            if state["machine"] != snapshot["machine"]:
                title, details = "복원 기록 불일치", "다른 PC의 복원 기록입니다."
            elif state["phase"] != "active":
                title, details = "부분 적용 — 복원 필요", "중단된 작업 기록이 있습니다. 이전 상태로 복원하세요."
            elif (signature_diff(snapshot) or
                  policy.signature(snapshot["local"], True) != policy.signature(state["last_policy"], True)):
                title, details = "정책 충돌", "외부 변경이 감지되었습니다. 정책을 덮어쓰지 않습니다."
            elif state["settings"].get("scope") != "machine" and not any(u["sid"] == state["settings"]["sid"] for u in snapshot["users"]):
                title, details = "적용 대상 확인 필요", "대상 계정이 삭제·비활성화되었거나 관리자 계정이 되었습니다."
            elif snapshot["service_status"] != "Running":
                title, details = "부분 적용 — 서비스 중지", "규칙은 있지만 AppLocker 서비스가 실행되지 않습니다."
            elif snapshot["service_start"] != 2:
                title, details = "부분 적용 — 시작 설정 변경", "재부팅 후에도 적용되도록 서비스 설정을 확인하세요."
            elif state["mode"] == "AuditOnly":
                title, details = "검사 모드 — 실제 차단 안 함", "대상 계정에서 업무 프로그램을 사용한 뒤 차단 예정 기록을 확인하세요."
            elif state["settings"].get("scope") == "machine":
                evidence = self.backend.verify_runtime(snapshot["effective"], True)
                if evidence.get("verified"):
                    title, details = "차단 켜짐", "EXE·COM 실행 차단을 확인했습니다. MSI는 차단 정책이 설정되어 있습니다."
                else:
                    title, details = "차단 확인 실패", evidence.get("details", "실제 실행 차단을 확인하지 못했습니다. 차단 끄기를 눌러 복원하세요.")
            else:
                title, details = "차단 중", "EXE·COM 및 Windows Installer 규칙 적용 확인. 실제 실행 검증은 대상 계정에서 진행하세요."
        elif policy.has_policy(snapshot["effective"]):
            title, details = "외부 AppLocker 정책 있음", "기존 정책을 보존합니다. 첫 버전에서는 함께 적용하지 않습니다."
        elif state and state.get("phase") == "restored" and state.get("settings", {}).get("scope") == "machine":
            evidence = self.backend.verify_runtime(snapshot["effective"], False)
            if not evidence.get("verified"):
                title, details = "해제 확인 실패", evidence.get("details", "실제 실행 허용 여부를 확인하지 못했습니다.")
        if state and state.get("service_restart_needed") and state["phase"] == "restored" and snapshot["service_status"] == "Running":
            details += " 원래 중지 상태였던 서비스의 종료는 Windows 재시작 후 반영됩니다."
        if active and state.get("phase") == "active" and state.get("settings", {}).get("scope") != "machine" and title in ("차단 중", "검사 모드 — 실제 차단 안 함"):
            details = "이전 버전의 사용자별 설정입니다. 차단 켜기를 누르면 PC 전체 설정으로 전환됩니다."
        enabled = title == "차단 켜짐"
        can_enable = (snapshot["supported"] and snapshot["admin"] and not snapshot["managed"]
                      and not signature_diff(snapshot) and not enabled
                      and (not policy.has_policy(snapshot["local"]) or bool(active and state.get("phase") == "active"
                          and policy.signature(snapshot["local"], True) == policy.signature(state["last_policy"], True))))
        can_enable = bool(can_enable and self.validation_mode and title != "해제 확인 실패")
        if not active and not self.validation_mode:
            details += " 별도 테스트 PC 검증이 끝날 때까지 차단 켜기는 잠겨 있습니다."
        return {"title": title, "details": details, "snapshot": snapshot, "state": state,
                "enabled": enabled, "can_enable": bool(can_enable),
                "restore_available": bool(active or title == "해제 확인 실패"), "backup_path": str(self.store.path / "state.json")}

    def add_files(self, paths):
        if len(paths) > 300:
            raise PolicyError("한 번에 최대 300개 프로그램을 등록할 수 있습니다.")
        return self.backend.hashes(paths)

    def _candidate(self, settings, mode):
        if settings.get("scope") == "machine":
            return policy.build_machine_policy([item["condition"] for item in settings["files"]])
        hashes = [item["condition"] for item in settings["files"]]
        # The packaged application remains usable by the selected user; all
        # administrators already retain access via the Everyone allow rule.
        if getattr(sys, "frozen", False):
            hashes.extend(item["condition"] for item in self.backend.hashes([sys.executable]))
        windows = self.backend.call("windows")["condition"]
        return policy.build_policy(settings["sid"], mode, windows, hashes)

    def enable(self):
        if not self.validation_mode:
            raise PolicyError("별도 테스트 PC의 차단·복구 검증을 완료하기 전에는 이 빌드에서 차단을 켤 수 없습니다.")
        # No folder scan or user approval list. Preserve the exact recovery tools
        # even when WinTuner itself is outside the standard installation folders.
        paths = [str(Path(sys.executable).resolve())]
        wub = Path(get_app_dir()) / "data/Wub/Wub_x64.exe"
        if wub.is_file():
            paths.append(str(wub.resolve()))
        files = self.backend.hashes(paths)
        return self.apply({"scope": "machine", "files": files, "recovery_paths": paths}, "Enabled")

    def apply(self, settings, mode, reviewed=False):
        if settings.get("scope") == "machine" and mode != "Enabled":
            raise PolicyError("PC 전체 차단에는 Enabled 모드만 사용할 수 있습니다.")
        if not self.validation_mode:
            raise PolicyError("검증이 완료되지 않은 빌드에서는 차단을 켤 수 없습니다.")
        with self._mutation():
            before = self.backend.snapshot()
            state = self.store.read()
            active = state and state.get("phase") != "restored"
            self._validate_machine(before, state)
            machine_scope = settings.get("scope") == "machine"
            if not machine_scope:
                selected = next((u for u in before["users"] if u["sid"] == settings["sid"]), None)
                if not selected:
                    raise PolicyError("활성화된 로컬 일반 사용자를 선택하세요. 관리자 계정에는 적용하지 않습니다.")
                settings = {"sid": selected["sid"], "name": selected["name"], "files": settings["files"]}
            candidate = self._candidate(settings, mode)
            if active:
                if state["phase"] != "active":
                    raise PolicyError("이전 작업이 중단되었습니다. 먼저 이전 상태로 복원하세요.")
                final_xml = policy.replace_owned(before["local"], state["last_policy"], candidate)
            else:
                if policy.has_policy(before["local"]):
                    raise PolicyError("기존 AppLocker 정책이 있습니다. 첫 버전에서는 외부 정책을 변경하지 않습니다.")
                final_xml = policy.replace_owned(before["local"], before["local"], candidate)
            if not machine_scope and mode == "Enabled" and (not reviewed or not active or
                    not policy.same_rules(state["last_policy"], candidate)):
                raise PolicyError("동일한 허용 목록으로 검사 모드를 먼저 적용하고 기록 확인 항목에 체크하세요.")
            if machine_scope:
                self.backend.call("preflight", xml=final_xml, paths=settings["recovery_paths"])
                self._verify_runtime(before["effective"], False)
            if not active:
                state = {"version": 1, "machine": before["machine"], "baseline": before,
                         "created": datetime.now(timezone.utc).isoformat()}
            # Write-ahead journal survives an application crash or interrupted power.
            state.update(phase="applying", previous_policy=before["local"], last_policy=final_xml,
                         settings=settings, mode=mode, audit_since=datetime.now(timezone.utc).isoformat())
            state["operation_id"] = str(uuid.uuid4())
            state["enforced_policy"] = final_xml
            state.pop("watchdog", None)
            state.pop("watchdog_disarmed", None)
            self.store.write(state)
            try:
                if machine_scope:
                    armed = self.backend.arm_watchdog(state)
                    if not armed.get("armed"):
                        raise PolicyError("자동 복구 장치를 준비하지 못해 차단을 적용하지 않았습니다.")
                    state["watchdog"] = armed
                    self.store.write(state)
                self.backend.service(2, run=True)
                fresh = self.backend.snapshot()
                if policy.signature(fresh["local"]) != policy.signature(before["local"]):
                    raise PolicyError("서비스 시작 중 정책이 변경되었습니다.")
                self._validate_machine(fresh, state)
                if machine_scope:
                    self.backend.check_watchdog(state)
                    fresh["_operation_id"] = state["operation_id"]
                self.backend.set_policy(final_xml, fresh)
                after = self.backend.snapshot()
                if (policy.signature(after["local"]) != policy.signature(final_xml) or
                        signature_diff(after) or after["service_status"] != "Running" or after["service_start"] != 2):
                    raise PolicyError("적용 결과가 요청한 정책·서비스 상태와 일치하지 않습니다.")
                if machine_scope:
                    state["runtime_evidence"] = self._verify_runtime(after["effective"], True)
                    self.backend.check_watchdog(state)
                state.update(phase="active", last_policy=after["local"])
                self.store.write(state)
                if machine_scope:
                    self.backend.check_watchdog(state)
                    self.backend.disarm_watchdog(state)
                    state["watchdog_disarmed"] = True
                    self.store.write(state)
            except Exception as exc:
                try:
                    self._restore_locked(state)
                except Exception as rollback:
                    raise PolicyError(f"적용 실패: {exc}\n자동 복원 미완료: {rollback}\n백업: {self.store.path}") from exc
                raise PolicyError(f"적용에 실패해 차단 정책을 복원했습니다: {exc}") from exc
        return self.status()

    def restore(self):
        with self._mutation():
            state = self.store.read()
            if not state:
                raise PolicyError("복원할 WinTuner 제한 기록이 없습니다.")
            self._restore_locked(state)
        return self.status()

    def _restore_locked(self, state):
        before = self.backend.snapshot()
        if not before["admin"] or before["machine"] != state["machine"]:
            raise PolicyError("이 PC의 관리자 권한과 복원 기록을 확인하세요.")
        baseline = state["baseline"]
        # A manual recovery may already have restored baseline without updating
        # the journal. Such a retry must be idempotent, including phase=active.
        expected = [state["last_policy"], baseline["local"]]
        expected += [state[key] for key in ("enforced_policy", "release_policy") if state.get(key)]
        if state["phase"] != "active":
            expected += [state.get("previous_policy", policy.EMPTY_POLICY)]
        expected += [policy.audit_policy(xml) for xml in list(expected)]
        match = next((xml for xml in expected if policy.signature(xml, True) == policy.signature(before["local"], True)), None)
        if match is None:
            raise PolicyError("정책에 외부 변경이 있어 자동 복원하지 않았습니다. 백업과 현재 정책을 비교해야 합니다.")
        # Disabling our rules does not require stopping or reconfiguring AppIDSvc.
        # Windows protects this service and rejects sc.exe start=demand even for
        # administrators. Keep its configuration instead of failing recovery.
        replacement = policy.replace_owned(before["local"], match, baseline["local"])
        state.setdefault("enforced_policy", state["last_policy"])
        state.update(phase="restoring", previous_policy=before["local"], last_policy=replacement)
        self.store.write(state)
        machine_scope = state.get("settings", {}).get("scope") == "machine"
        release = policy.replace_owned(before["local"], match,
                                       policy.audit_policy(state["enforced_policy"]))
        if machine_scope and policy.signature(before["local"], True) != policy.signature(baseline["local"], True):
            state["release_policy"] = release
            state["previous_policy"] = release
            self.store.write(state)
            self.backend.set_policy(release, before)
            before = self.backend.snapshot()
            if policy.signature(before["local"]) != policy.signature(release):
                raise PolicyError("차단 해제 정책 반영을 확인하지 못했습니다. 복원 기록을 유지합니다.")
            self._verify_runtime(before["effective"], False)
        if policy.signature(before["local"]) != policy.signature(replacement):
            self.backend.set_policy(replacement, before)
        check = self.backend.snapshot()
        if policy.signature(check["local"]) != policy.signature(replacement) or signature_diff(check):
            raise PolicyError("복원한 정책의 실제 적용을 확인하지 못했습니다.")
        if machine_scope:
            try:
                state["runtime_evidence"] = self._verify_runtime(check["effective"], False)
            except PolicyError:
                # If removing empty collections leaves enforcement behind, retain
                # an explicit non-enforcing policy instead of declaring success.
                if policy.has_policy(release):
                    self.backend.set_policy(release, check)
                    state["previous_policy"] = release
                    self.store.write(state)
                raise
            if state.get("watchdog"):
                try:
                    self.backend.disarm_watchdog(state)
                except Exception as exc:
                    state["watchdog_cleanup_error"] = str(exc)
        state.update(phase="restored", restored=datetime.now(timezone.utc).isoformat(),
                     service_restart_needed=False,
                     service_configuration_retained=(
                         check["service_start"] != baseline["service_start"] or
                         check["service_delayed"] != baseline["service_delayed"] or
                         check["service_status"] != baseline["service_status"]))
        self.store.write(state)

    def evaluate(self, path, sid):
        snapshot = self.backend.snapshot()
        if not snapshot["supported"] or snapshot["managed"]:
            raise PolicyError("이 PC에서는 적용 정책을 정확히 판정할 수 없습니다.")
        if sid != snapshot.get("operator_sid") and not any(u["sid"] == sid for u in snapshot["users"]):
            raise PolicyError("검사할 사용자 계정을 확인하세요.")
        result = self.backend.call("evaluate", path=path, sid=sid, xml=snapshot["effective"])
        result["service_status"] = snapshot["service_status"]
        root = policy.parse(snapshot["effective"])
        kind = "Msi" if Path(path).suffix.lower() in (".msi", ".msp", ".mst") else "Exe"
        collection = next((c for c in root if c.get("Type") == kind), None)
        result["mode"] = collection.get("EnforcementMode", "NotConfigured") if collection is not None else "NotConfigured"
        return result

    def events(self):
        state = self.store.read()
        if not state or state["phase"] != "active":
            raise PolicyError("검사 모드 또는 차단 모드를 먼저 적용하세요.")
        return self.backend.call("events", sid=state["settings"].get("sid"), since=state["audit_since"])["events"]


def signature_diff(snapshot):
    return policy.signature(snapshot["local"]) != policy.signature(snapshot["effective"])
