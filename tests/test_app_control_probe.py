"""Failure-oriented runtime probe tests; no host policy or service writes."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from wintuner.core import app_control_probe as probe


SID = "S-1-5-21-111-222-333-1001"
XML = '<AppLockerPolicy Version="1" />'


class ProbeBackend:
    def __init__(self, decision="DeniedByDefault", event=None):
        self.sid = SID
        self.decision = decision
        self.event = event if event is not None else {"matched": True, "event_id": 8004, "record_id": 15}
        self.calls = []

    def snapshot(self):
        return {"operator_sid": self.sid}

    def call(self, action, **kwargs):
        self.calls.append((action, kwargs))
        if action == "evaluate":
            return {"decision": self.decision}
        if action == "probe_event":
            if isinstance(self.event, Exception):
                raise self.event
            if isinstance(self.event, list):
                return self.event.pop(0)
            return self.event
        raise AssertionError("unexpected mutation or backend action: " + action)


def denied(code=1260):
    error = OSError("simulated process creation failure")
    error.winerror = code
    return error


class RuntimeProbeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="WinTuner-probe-unit-")
        self.addCleanup(self.temporary.cleanup)
        self.source = Path(self.temporary.name) / "whoami.exe"
        self.source.write_bytes(b"MZ known harmless fixture; never actually executed")
        self.source_patch = patch.object(probe, "_source_path", return_value=self.source)
        self.source_mock = self.source_patch.start()
        self.addCleanup(self.source_patch.stop)
        self.platform_patch = patch.object(probe.sys, "platform", "win32")
        self.platform_patch.start()
        self.addCleanup(self.platform_patch.stop)
        self.sleep_patch = patch.object(probe.time, "sleep")
        self.sleep_patch.start()
        self.addCleanup(self.sleep_patch.stop)

    def verify(self, backend, expected, outcome):
        with patch.object(probe, "_run_file", side_effect=outcome) as run:
            result = probe.verify_runtime(backend, XML, expected)
        return result, run

    def test_block_requires_both_extensions_policy_denial_and_correlated_events(self):
        backend = ProbeBackend()
        result, run = self.verify(backend, True, denied())
        self.assertTrue(result["verified"])
        self.assertEqual(result["outcome"], "blocked")
        self.assertEqual(result["operator_sid"], SID)
        self.assertFalse(result["msi_runtime_verified"])
        self.assertEqual(run.call_count, 2)
        self.assertEqual({item["extension"] for item in result["probes"]}, {".exe", ".com"})
        self.assertTrue(all(item["event"]["record_id"] == 15 for item in result["probes"]))
        self.assertTrue(all(not Path(item["path"]).exists() for item in result["probes"]))
        for action, args in backend.calls:
            self.assertIn(action, ("evaluate", "probe_event"))
            self.assertEqual(args["sid"], SID)
            if action == "probe_event":
                self.assertIn("+00:00", args["since"])

    def test_generic_access_denied_is_unknown_not_success(self):
        backend = ProbeBackend()
        result, _ = self.verify(backend, True, denied(5))
        self.assertFalse(result["verified"])
        self.assertEqual(result["outcome"], "unknown")
        self.assertFalse(any(action == "probe_event" for action, _ in backend.calls))

    def test_policy_denial_without_correlated_event_is_unknown(self):
        for event in ({"matched": False}, {"matched": True, "event_id": 8003}, RuntimeError("log inaccessible")):
            with self.subTest(event=event):
                result, _ = self.verify(ProbeBackend(event=event), True, denied())
                self.assertFalse(result["verified"])
                self.assertEqual(result["outcome"], "unknown")

    def test_claimed_denial_but_actual_launch_allowed_fails_verification(self):
        result, _ = self.verify(ProbeBackend(), True, lambda _: subprocess.CompletedProcess([], 0))
        self.assertFalse(result["verified"])
        self.assertEqual(result["outcome"], "allowed")

    def test_event_delivery_delay_retries_same_path_and_time(self):
        delayed = [{"matched": False}, {"matched": True, "event_id": 8004, "record_id": 15}]
        backend = ProbeBackend(event=delayed * 2)
        result, _ = self.verify(backend, True, denied())
        self.assertTrue(result["verified"])
        events = [args for action, args in backend.calls if action == "probe_event"]
        self.assertEqual(len(events), 4)
        self.assertEqual(events[0], events[1])
        self.assertEqual(events[2], events[3])
        self.assertTrue(all(item["event_attempts"] == 2 for item in result["probes"]))

    def test_allowed_needs_both_processes_to_exit_successfully(self):
        backend = ProbeBackend(decision="AllowedByDefault")
        result, run = self.verify(backend, False, lambda _: subprocess.CompletedProcess([], 0, b"private name"))
        self.assertTrue(result["verified"])
        self.assertEqual(result["outcome"], "allowed")
        self.assertEqual(run.call_count, 2)
        self.assertNotIn("private name", str(result))
        self.assertFalse(any(action == "probe_event" for action, _ in backend.calls))

    def test_restore_still_blocked_is_not_verified(self):
        result, _ = self.verify(ProbeBackend(decision="Allowed"), False, denied())
        self.assertFalse(result["verified"])
        self.assertEqual(result["outcome"], "blocked")

    def test_audit_only_denied_prediction_with_actual_success_verifies_allowed(self):
        backend = ProbeBackend(decision="DeniedByDefault")
        result, run = self.verify(backend, False, lambda _: subprocess.CompletedProcess([], 0))
        self.assertTrue(result["verified"])
        self.assertEqual(result["outcome"], "allowed")
        self.assertEqual(run.call_count, 2)
        self.assertTrue(all(item["decision"] == "DeniedByDefault" for item in result["probes"]))

    def test_unknown_predicted_decision_does_not_launch_even_during_restore(self):
        result, run = self.verify(ProbeBackend(decision="error"), False, denied())
        self.assertFalse(result["verified"])
        run.assert_not_called()

    def test_nonzero_exit_and_timeout_are_unknown(self):
        for effect in (lambda _: subprocess.CompletedProcess([], 1), subprocess.TimeoutExpired("fixture", 10)):
            with self.subTest(effect=effect):
                result, _ = self.verify(ProbeBackend(decision="Allowed"), False, effect)
                self.assertFalse(result["verified"])
                self.assertEqual(result["outcome"], "unknown")

    def test_policy_decision_mismatch_never_executes(self):
        result, run = self.verify(ProbeBackend(decision="Allowed"), True, denied())
        self.assertFalse(result["verified"])
        self.assertEqual(result["outcome"], "unknown")
        run.assert_not_called()

    def test_one_extension_blocked_does_not_prove_both(self):
        result, _ = self.verify(ProbeBackend(), True, [denied(), subprocess.CompletedProcess([], 0)])
        self.assertFalse(result["verified"])
        self.assertEqual(result["outcome"], "unknown")

    def test_system_service_and_missing_identity_never_execute(self):
        for sid in ("S-1-5-18", "S-1-5-19", "S-1-5-20", "", "Everyone"):
            with self.subTest(sid=sid):
                backend = ProbeBackend()
                backend.sid = sid
                result, run = self.verify(backend, True, denied())
                self.assertFalse(result["verified"])
                run.assert_not_called()
                self.assertFalse(backend.calls)

    def test_missing_source_never_executes(self):
        self.source.unlink()
        result, run = self.verify(ProbeBackend(), True, denied())
        self.assertFalse(result["verified"])
        run.assert_not_called()

    def test_invalid_source_never_executes(self):
        self.source.write_bytes(b"not PE")
        result, run = self.verify(ProbeBackend(), True, denied())
        self.assertFalse(result["verified"])
        run.assert_not_called()

    def test_fresh_directory_each_time(self):
        first, _ = self.verify(ProbeBackend(), True, denied())
        second, _ = self.verify(ProbeBackend(), True, denied())
        self.assertNotEqual(Path(first["probes"][0]["path"]).parent, Path(second["probes"][0]["path"]).parent)

    def test_runner_does_not_use_shell_or_accept_arguments(self):
        with patch.object(probe.subprocess, "run") as run:
            probe._run_file(Path(self.temporary.name) / "runtime.exe")
        args, kwargs = run.call_args
        self.assertEqual(len(args[0]), 1)
        self.assertIs(kwargs["shell"], False)
        self.assertEqual(kwargs["timeout"], 10)
        self.assertEqual(kwargs["cwd"], self.temporary.name)


if __name__ == "__main__":
    unittest.main()
