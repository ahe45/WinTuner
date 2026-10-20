"""Separate-PC harness boundary tests. All native mutations are mocked."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from wintuner import app_control_selftest as harness
from wintuner.core import app_control_policy as policy


SID = "S-1-5-21-111-222-333-1001"
EMPTY = policy.EMPTY_POLICY
OWNED = '<AppLockerPolicy Version="1"><RuleCollection Type="Exe" EnforcementMode="Enabled"><FilePathRule Id="11111111-1111-1111-1111-111111111111" Name="WinTuner: test" Description="Managed by WinTuner" UserOrGroupSid="S-1-1-0" Action="Allow"><Conditions><FilePathCondition Path="*" /></Conditions></FilePathRule></RuleCollection></AppLockerPolicy>'


class FakeStore:
    def __init__(self, path):
        self.path = path
        self.state = None

    def read(self):
        return copy.deepcopy(self.state)


class FakeBackend:
    def __init__(self):
        self.data = {"machine": "test-pc", "build": "26200.9445", "admin": True,
                     "supported": True, "managed": False, "operator_sid": SID,
                     "local": EMPTY, "effective": EMPTY, "service_status": "Stopped",
                     "service_start": 3, "service_delayed": False}
        self.event = {"matched": True, "event_id": 8007, "record_id": 22}
        self.runtime = []

    def snapshot(self):
        return copy.deepcopy(self.data)

    def verify_runtime(self, xml, blocked):
        self.runtime.append(blocked)
        return {"verified": True, "outcome": "blocked" if blocked else "allowed", "probes": []}

    def call(self, action, **kwargs):
        if action == "probe_event":
            return self.event
        raise AssertionError("unexpected native action: " + action)


class FakeService:
    def __init__(self, folder):
        self.backend = FakeBackend()
        self.store = FakeStore(folder)
        self.enable_calls = 0
        self.restore_calls = 0
        self.enable_error = None
        self.restore_error = None

    def enable(self):
        self.enable_calls += 1
        self.store.state = {"machine": "test-pc", "phase": "active", "operation_id": "first-operation"}
        self.backend.data.update(local=OWNED, effective=OWNED, service_start=2, service_status="Running")
        if self.enable_error:
            raise self.enable_error
        return {"enabled": True}

    def restore(self):
        self.restore_calls += 1
        if self.restore_error:
            raise self.restore_error
        self.store.state["phase"] = "restored"
        self.backend.data.update(local=EMPTY, effective=EMPTY)
        return {"enabled": False}


class SelfTestHarnessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="WinTuner-harness-unit-")
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.exe = self.folder / "WinTuner.exe"
        self.exe.write_bytes(b"never execute this mocked fixture")
        self.msi = self.folder / "app-control-test.msi"
        self.msi.write_bytes(b"never install this mocked fixture")
        self.service = FakeService(self.folder)
        self.context = harness.TestContext(self.exe, harness._sha256(self.exe), self.msi,
                                          harness._sha256(self.msi), self.service.backend.snapshot(),
                                          harness._machine_sha256("test-pc"))

    @staticmethod
    def msi_result(context, stage):
        return {"returncode": 1625 if stage == "blocked" else 0, "since": "2026-09-09T10:00:00+00:00"}

    def suite(self, *, msi=None, recovery=None, crash=None, run_crash=False):
        with patch.object(harness, "_guard", return_value=self.context), \
             patch.object(harness, "_run_msi", side_effect=msi or self.msi_result), \
             patch.object(harness, "_verify_recovery_exe", side_effect=recovery or (lambda _: {"ok": True})), \
             patch.object(harness, "_crash_test", side_effect=crash or (lambda *args: {"watchdog": {"status": "recovered"}})), \
             patch.object(harness.time, "sleep"):
            return harness.run_suite(self.service, run_crash=run_crash)

    def test_success_checks_off_on_off_and_reports_untested_coverage(self):
        result = self.suite()
        self.assertTrue(result["ok"])
        self.assertEqual(self.service.enable_calls, 1)
        self.assertEqual(self.service.restore_calls, 1)
        self.assertTrue(result["cleanup"]["restored"])
        self.assertTrue(result["cleanup"]["service_configuration_retained"])
        self.assertEqual(result["coverage"]["exe_com"], "passed")
        self.assertEqual(result["coverage"]["msi"], "passed")
        self.assertEqual(result["coverage"]["reboot"], "not_tested")
        self.assertEqual(result["coverage"]["standard_user"], "not_tested")
        self.assertEqual(result["coverage"]["new_user"], "not_tested")
        self.assertTrue(json.loads(self.context.result_path.read_text(encoding="utf-8"))["ok"])

    def test_baseline_msi_failure_never_enables_policy(self):
        result = self.suite(msi=lambda *args: {"returncode": 1603})
        self.assertFalse(result["ok"])
        self.assertEqual(self.service.enable_calls, 0)
        self.assertEqual(self.service.restore_calls, 0)

    def test_msi_running_while_blocked_fails_and_restores(self):
        result = self.suite(msi=lambda *args: {"returncode": 0})
        self.assertFalse(result["ok"])
        self.assertEqual(self.service.restore_calls, 1)
        self.assertTrue(result["cleanup"]["restored"])
        self.assertEqual(result["coverage"]["msi"], "not_tested")

    def test_unrelated_msi_denial_event_is_not_accepted(self):
        self.service.backend.event = {"matched": True, "event_id": 8004}
        result = self.suite()
        self.assertFalse(result["ok"])
        self.assertEqual(self.service.restore_calls, 1)

    def test_recovery_exe_failure_always_attempts_restore(self):
        result = self.suite(recovery=Mock(side_effect=RuntimeError("recovery failed")))
        self.assertFalse(result["ok"])
        self.assertEqual(self.service.restore_calls, 1)

    def test_partial_enable_failure_restores_owned_state(self):
        self.service.enable_error = RuntimeError("partial write")
        result = self.suite()
        self.assertFalse(result["ok"])
        self.assertEqual(self.service.restore_calls, 1)
        self.assertTrue(result["cleanup"]["restored"])

    def test_cleanup_failure_cannot_report_success(self):
        self.service.restore_error = RuntimeError("restore blocked")
        result = self.suite()
        self.assertFalse(result["ok"])
        self.assertFalse(result["cleanup"]["restored"])
        self.assertTrue(any("restore blocked" in error for error in result["errors"]))

    def test_crash_test_is_explicitly_covered_only_when_selected_and_passed(self):
        crash = Mock(return_value={"watchdog": {"status": "recovered"}})
        result = self.suite(crash=crash, run_crash=True)
        self.assertTrue(result["ok"])
        crash.assert_called_once()
        self.assertEqual(result["coverage"]["crash_recovery"], "passed")

    def test_guard_failure_never_runs_msi_or_policy_mutation(self):
        with patch.object(harness, "_guard", side_effect=harness.SelfTestError("source PC refused")), \
             patch.object(harness, "_run_msi") as msi:
            result = harness.run_suite(self.service)
        self.assertFalse(result["ok"])
        msi.assert_not_called()
        self.assertEqual(self.service.enable_calls, 0)
        self.assertEqual(self.service.restore_calls, 0)
        self.assertFalse(self.context.result_path.exists())

    def test_failing_progress_callback_cannot_skip_restoration(self):
        with patch.object(harness, "_guard", return_value=self.context), \
             patch.object(harness, "_run_msi", side_effect=lambda *args: {"returncode": 0}), \
             patch.object(harness.time, "sleep"):
            result = harness.run_suite(self.service, progress=Mock(side_effect=RuntimeError("UI callback failed")), run_crash=False)
        self.assertFalse(result["ok"])
        self.assertEqual(self.service.restore_calls, 1)
        self.assertTrue(result["cleanup"]["restored"])
        self.assertTrue(result["log_errors"])

    def manifest(self, **updates):
        resources = self.folder / "resources"
        resources.mkdir(exist_ok=True)
        data = {"blocked_machine_sha256": harness._machine_sha256("source-pc"),
                "fixture_sha256": harness._sha256(self.msi), "fixture_relative_path": self.msi.name}
        data.update(updates)
        (resources / "app-control-test-build.json").write_text(json.dumps(data), encoding="utf-8")

    def guarded(self):
        with patch.object(harness.sys, "frozen", True, create=True), \
             patch.object(harness.sys, "_MEIPASS", str(self.folder), create=True), \
             patch.object(harness.sys, "executable", str(self.exe)):
            return harness._guard(self.service)

    def test_unfrozen_guard_rejects_before_snapshot(self):
        with patch.object(harness.sys, "frozen", False, create=True), \
             patch.object(self.service.backend, "snapshot") as snapshot:
            with self.assertRaises(harness.SelfTestError):
                harness._guard(self.service)
            snapshot.assert_not_called()

    def test_source_machine_hash_guard_is_case_normalized(self):
        self.manifest(blocked_machine_sha256=harness._machine_sha256(" TEST-PC "))
        with self.assertRaisesRegex(harness.SelfTestError, "작업 PC"):
            self.guarded()
        self.assertEqual(self.service.enable_calls, 0)

    def test_fixture_tampering_and_path_override_rejected(self):
        self.manifest(fixture_sha256="0" * 64)
        with self.assertRaises(harness.SelfTestError):
            self.guarded()
        self.manifest(fixture_relative_path="../other.msi")
        with self.assertRaises(harness.SelfTestError):
            self.guarded()

    def test_external_policy_unmanaged_admin_requirements(self):
        self.manifest()
        for changes in ({"admin": False}, {"managed": True}, {"supported": False},
                        {"local": OWNED, "effective": OWNED}, {"effective": OWNED}):
            with self.subTest(changes=changes):
                self.service.backend.data = {**self.context.snapshot, **changes}
                with self.assertRaises(harness.SelfTestError):
                    self.guarded()

    def test_previous_active_state_rejected_before_new_test(self):
        self.manifest()
        self.service.store.state = {"machine": "test-pc", "phase": "active"}
        with self.assertRaises(harness.SelfTestError):
            self.guarded()

    def test_valid_guard_returns_fixed_fixture(self):
        self.manifest()
        result = self.guarded()
        self.assertEqual(result.fixture, self.msi)
        self.assertEqual(result.machine_sha256, self.context.machine_sha256)

    def test_changed_msi_never_starts_process(self):
        self.msi.write_bytes(b"changed")
        with patch.object(harness.subprocess, "run") as run:
            with self.assertRaises(harness.SelfTestError):
                harness._run_msi(self.context, "before")
            run.assert_not_called()

    def test_changed_executable_never_starts_child(self):
        self.exe.write_bytes(b"changed")
        with patch.object(harness.subprocess, "Popen") as popen:
            with self.assertRaises(harness.SelfTestError):
                harness._crash_test(self.service, self.context, lambda _: None)
            popen.assert_not_called()

    def test_crash_exit_only_after_blocked_proof_and_before_disarm(self):
        backend = harness.CrashProbeBackend()
        backend.context = self.context
        state = {"phase": "active", "mode": "Enabled", "operation_id": "id",
                 "runtime_evidence": {"verified": True, "outcome": "blocked"}}
        with patch.object(harness.os, "_exit", side_effect=SystemExit(79)) as exit_call, \
             patch.object(backend, "call") as call:
            with self.assertRaises(SystemExit) as error:
                backend.disarm_watchdog(state)
            self.assertEqual(error.exception.code, 79)
            exit_call.assert_called_once_with(79)
            call.assert_not_called()
        state["phase"] = "restoring"
        with patch.object(harness.os, "_exit") as exit_call, patch.object(backend, "call") as call:
            backend.disarm_watchdog(state)
            exit_call.assert_not_called()
            call.assert_called_once_with("watchdog_disarm", operation_id="id")

    def test_real_enable_commits_active_state_before_intentional_crash(self):
        from tests.test_app_control import FakeBackend as CoreFakeBackend
        from wintuner.core.app_control import AppControl, StateStore

        simulated = CoreFakeBackend(self.folder)
        backend = harness.CrashProbeBackend()
        backend.context = self.context
        # All native capabilities are replaced; the actual transaction/journal
        # ordering and CrashProbeBackend.disarm_watchdog remain under test.
        for method in ("call", "snapshot", "service", "set_policy", "hashes", "verify_runtime", "arm_watchdog", "check_watchdog"):
            setattr(backend, method, getattr(simulated, method))
        store = StateStore(self.folder)
        service = AppControl(backend=backend, store=store, validation_mode=True)
        with patch.object(harness.os, "_exit", side_effect=SystemExit(79)) as exit_call:
            with self.assertRaises(SystemExit) as error:
                service.enable()
            self.assertEqual(error.exception.code, 79)
            exit_call.assert_called_once_with(79)
        journal = store.read()
        self.assertEqual(journal["phase"], "active")
        self.assertTrue(journal["runtime_evidence"]["verified"])
        self.assertEqual(journal["runtime_evidence"]["outcome"], "blocked")
        self.assertFalse(journal.get("watchdog_disarmed", False))
        self.assertFalse(any(action[0] == "disarm" for action in simulated.operations))

    def test_read_only_guard_proof_distinguishes_source_refusal_from_bad_manifest(self):
        output = self.folder / "guard-result.json"
        with patch.object(harness, "AppControl", return_value=self.service), \
             patch.object(harness, "_guard", side_effect=harness.SourceHostRefused("source refused")), \
             patch.object(harness, "_run_msi") as msi:
            self.assertEqual(harness.verify_selftest_guard(output), 0)
            msi.assert_not_called()
        self.assertTrue(json.loads(output.read_text(encoding="utf-8"))["source_host_refused"])
        self.assertEqual(self.service.enable_calls, 0)
        self.assertEqual(self.service.restore_calls, 0)
        with patch.object(harness, "AppControl", return_value=self.service), \
             patch.object(harness, "_guard", side_effect=harness.SelfTestError("bad manifest")):
            self.assertEqual(harness.verify_selftest_guard(output), 2)
        self.assertFalse(json.loads(output.read_text(encoding="utf-8"))["ok"])

    def test_release_without_test_tools_refuses_before_native_actions(self):
        with patch.object(harness.sys, "frozen", True, create=True), \
             patch.object(harness.sys, "_MEIPASS", str(self.folder), create=True):
            with self.assertRaises(harness.SelfTestUnavailable):
                harness._guard(self.service)
        output = self.folder / "guard-result.json"
        with patch.object(harness, "AppControl", return_value=self.service), \
             patch.object(harness, "_guard", side_effect=harness.SelfTestUnavailable("not bundled")), \
             patch.object(harness, "_run_msi") as msi:
            self.assertEqual(harness.verify_selftest_guard(output), 0)
            msi.assert_not_called()
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertTrue(result["test_tools_unavailable"])
        self.assertTrue(result["policy_unchanged"])
        self.assertTrue(result["service_unchanged"])
        self.assertEqual(self.service.enable_calls, 0)
        self.assertEqual(self.service.restore_calls, 0)

    def test_watchdog_result_must_match_operation_and_runtime_allow(self):
        operation = "11111111-2222-3333-4444-555555555555"
        result_path = self.folder / ("watchdog-" + operation + "-result.json")
        self.service.store.state = {"machine": "test-pc", "operation_id": operation,
                                    "watchdog": {"result_path": str(result_path)}}
        result_path.write_text(json.dumps({"operation_id": "different", "status": "recovered"}), encoding="utf-8")
        with self.assertRaises(harness.SelfTestError):
            harness._wait_for_watchdog(self.service, self.context, "previous", lambda _: None)
        result_path.write_text(json.dumps({"operation_id": operation, "status": "recovered"}), encoding="utf-8")
        result = harness._wait_for_watchdog(self.service, self.context, "previous", lambda _: None)
        self.assertTrue(result["runtime"]["verified"])
        self.assertFalse(self.service.backend.runtime[-1])


if __name__ == "__main__":
    unittest.main()
