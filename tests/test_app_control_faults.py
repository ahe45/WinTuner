"""Crash/failure recovery contracts; all policy and service operations are fakes.

The filesystem tests use an isolated temporary directory. No test in this module
imports or invokes the Windows AppLocker backend.
"""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from wintuner.core.app_control import AppControl, PolicyError, StateStore
from wintuner.core import app_control_policy as policy


ACTIVE_POLICY = '''<AppLockerPolicy Version="1">
<RuleCollection Type="Exe" EnforcementMode="Enabled">
<FilePathRule Id="98a8d76c-f8a6-5454-ad2f-0e2829defb80"
 Name="WinTuner: Windows programs" Description="Managed by WinTuner"
 UserOrGroupSid="S-1-1-0" Action="Allow">
<Conditions><FilePathCondition Path="%WINDIR%\\*" /></Conditions>
</FilePathRule></RuleCollection></AppLockerPolicy>'''


class RecoveryBackend:
    """Model successful persistence independently from effective policy reads."""

    def __init__(self, path, baseline):
        self.path = path
        self.data = dict(baseline, local=ACTIVE_POLICY, effective=ACTIVE_POLICY,
                         service_start=2, service_status="Running")
        self.writes = []
        self.fail_write = False
        self.ignore_write = False
        self.stale_effective = False
        self.fail_verification_read = False
        self._verification_read_pending = False

    def call(self, action, **kwargs):
        if action != "prepare_store":
            raise AssertionError(f"Unexpected backend action: {action}")
        return {"path": str(self.path)}

    def snapshot(self):
        if self._verification_read_pending:
            self._verification_read_pending = False
            raise PolicyError("Injected post-write read failure")
        return copy.deepcopy(self.data)

    def service(self, *args, **kwargs):
        raise AssertionError("Recovery must never reconfigure AppIDSvc")

    def set_policy(self, xml, before):
        if before["local"] != self.data["local"] or before["effective"] != self.data["effective"]:
            raise PolicyError("Concurrent policy change")
        self.writes.append(xml)
        if self.fail_write:
            self.fail_write = False
            raise PolicyError("Injected policy write failure")
        if self.ignore_write:
            return
        self.data["local"] = xml
        if not self.stale_effective:
            self.data["effective"] = xml
        if self.fail_verification_read:
            self.fail_verification_read = False
            self._verification_read_pending = True

    def verify_runtime(self, xml, expected_blocked):
        exe = policy.parse(self.data["effective"]).find("RuleCollection[@Type='Exe']")
        blocked = exe is not None and exe.get("EnforcementMode") == "Enabled"
        return {"verified": blocked == expected_blocked,
                "outcome": "blocked" if blocked else "allowed", "details": "Fake runtime"}

    def disarm_watchdog(self, state):
        pass


class RecoveryJournalFaultTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name)
        self.store = StateStore(self.path)
        self.baseline = {
            "machine": "test-machine", "admin": True, "supported": True,
            "managed": False, "build": "22631.5000", "users": [],
            "local": policy.EMPTY_POLICY, "effective": policy.EMPTY_POLICY,
            "service_start": 3, "service_delayed": False,
            "service_status": "Stopped",
        }
        self.initial = {
            "version": 1, "machine": "test-machine", "baseline": self.baseline,
            "phase": "active", "last_policy": ACTIVE_POLICY, "mode": "Enabled",
            "settings": {"scope": "machine", "files": []},
        }
        self.store.write(self.initial)
        self.backend = RecoveryBackend(self.path, self.baseline)
        self.app = AppControl(self.backend, self.store)

    def assert_backup_preserved(self, phase):
        saved = self.store.read()
        self.assertEqual(saved["baseline"], self.baseline)
        self.assertEqual(saved["phase"], phase)
        return saved

    def test_failed_write_ahead_journal_prevents_policy_mutation(self):
        with patch.object(self.store, "write", side_effect=OSError("Disk full")):
            with self.assertRaisesRegex(OSError, "Disk full"):
                self.app.restore()
        self.assertEqual(self.backend.writes, [])
        self.assertEqual(self.backend.data["local"], ACTIVE_POLICY)
        self.assert_backup_preserved("active")

    def test_failed_policy_write_keeps_retryable_journal_and_first_backup(self):
        self.backend.fail_write = True
        with self.assertRaisesRegex(PolicyError, "policy write failure"):
            self.app.restore()
        self.assert_backup_preserved("restoring")
        self.app.restore()
        self.assert_backup_preserved("restored")
        self.assertFalse(policy.has_policy(self.backend.data["local"]))

    def test_successful_write_with_failed_read_is_not_reported_restored(self):
        self.backend.fail_verification_read = True
        with self.assertRaisesRegex(PolicyError, "post-write read failure"):
            self.app.restore()
        self.assertTrue(self.backend.writes)
        self.assert_backup_preserved("restoring")
        self.app.restore()
        self.assert_backup_preserved("restored")

    def test_ignored_policy_write_cannot_commit_restored_state(self):
        self.backend.ignore_write = True
        with self.assertRaises(PolicyError):
            self.app.restore()
        self.assert_backup_preserved("restoring")
        self.assertEqual(self.backend.data["local"], ACTIVE_POLICY)

    def test_stale_effective_policy_cannot_commit_restored_state(self):
        self.backend.stale_effective = True
        with self.assertRaises(PolicyError):
            self.app.restore()
        self.assert_backup_preserved("restoring")
        self.assertNotEqual(policy.signature(self.backend.data["local"]),
                            policy.signature(self.backend.data["effective"]))
        self.assertTrue(policy.has_policy(self.backend.data["effective"]))

    def test_final_journal_commit_failure_is_retryable_after_policy_removed(self):
        actual_write = self.store.write

        def fail_final_commit(state):
            if state["phase"] == "restored":
                raise OSError("Injected final journal failure")
            actual_write(state)

        with patch.object(self.store, "write", side_effect=fail_final_commit):
            with self.assertRaisesRegex(OSError, "final journal failure"):
                self.app.restore()
        self.assert_backup_preserved("restoring")
        self.app.restore()
        self.assert_backup_preserved("restored")

    def test_intervening_foreign_policy_is_preserved_during_retry(self):
        self.backend.fail_write = True
        with self.assertRaises(PolicyError):
            self.app.restore()
        foreign = ACTIVE_POLICY.replace("%WINDIR%", "%SYSTEM32%")
        self.backend.data.update(local=foreign, effective=foreign)
        count = len(self.backend.writes)
        with self.assertRaises(PolicyError):
            self.app.restore()
        self.assertEqual(len(self.backend.writes), count)
        self.assertEqual(self.backend.data["local"], foreign)
        self.assert_backup_preserved("restoring")

    def test_unreadable_backup_prevents_recovery_write(self):
        with patch.object(Path, "read_text", side_effect=PermissionError("Access denied")):
            with self.assertRaisesRegex(PolicyError, "복원 기록"):
                self.app.restore()
        self.assertEqual(self.backend.writes, [])
        self.assert_backup_preserved("active")


class BackupStorageFaultTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name)
        self.store = StateStore(self.path)

    def test_only_missing_file_means_no_backup(self):
        self.assertIsNone(self.store.read())
        with patch.object(Path, "read_text", side_effect=PermissionError("Access denied")):
            with self.assertRaises(PolicyError):
                self.store.read()

    def test_partial_pending_write_does_not_replace_completed_backup(self):
        state = {"version": 1, "machine": "test", "baseline": {"local": policy.EMPTY_POLICY}}
        self.store.write(state)
        pending = dict(state, phase="restoring")
        with patch("wintuner.core.app_control.os.replace", side_effect=PermissionError("File locked")):
            with self.assertRaises(PermissionError):
                self.store.write(pending)
        self.assertEqual(self.store.read(), state)
        self.assertTrue((self.path / "state.pending.json").is_file())

    def test_corrupt_backup_is_not_treated_as_off(self):
        for value in ("not json", "{}", "[]", "null", "false",
                      '{"version": 1, "machine": "test", "baseline": [1]}',
                      '{"version": 2, "machine": "test", "baseline": {"x": 1}}'):
            with self.subTest(value=value):
                (self.path / "state.json").write_text(value, encoding="utf-8")
                with self.assertRaises(PolicyError):
                    self.store.read()
                self.assertEqual((self.path / "state.json").read_text(encoding="utf-8"), value)


if __name__ == "__main__":
    unittest.main()
