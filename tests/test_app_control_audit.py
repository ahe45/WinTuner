"""Crash-order regression checks with in-memory policies and a temporary journal."""
import tempfile
from pathlib import Path
import unittest

from tests.test_app_control import FakeBackend
from wintuner.core.app_control import AppControl, PolicyError, StateStore
from wintuner.core import app_control_policy as policy


class JournalObservingBackend(FakeBackend):
    def __init__(self, path):
        super().__init__(path)
        self.disarm_journals = []

    def disarm_watchdog(self, state):
        self.disarm_journals.append(StateStore(self.path).read())
        return super().disarm_watchdog(state)


class CrashOrderingTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="wintuner-journal-audit-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.backend = JournalObservingBackend(self.path)
        self.service = AppControl(self.backend, StateStore(self.path), validation_mode=True)

    def test_runtime_verified_active_journal_is_durable_before_watchdog_disarm(self):
        self.service.enable()
        self.assertTrue(self.backend.disarm_journals)
        first = self.backend.disarm_journals[0]
        self.assertEqual(first["phase"], "active")
        self.assertTrue(first["runtime_evidence"]["verified"])
        self.assertEqual(first["operation_id"], first["watchdog"]["operation_id"])

    def test_partial_arm_failure_cannot_start_service_or_enforce_policy(self):
        self.backend.fail_watchdog_arm = True
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertFalse(any(item[0] == "service" for item in self.backend.operations))
        self.assertFalse(any(item[0] == "policy" for item in self.backend.operations))
        self.assertEqual(policy.signature(self.backend.data["local"]), policy.signature(policy.EMPTY_POLICY))

    def test_last_lease_check_failure_after_verified_commit_rolls_back(self):
        self.backend.fail_watchdog_check_at = 3
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertEqual(policy.signature(self.backend.data["local"]), policy.signature(policy.EMPTY_POLICY))
        self.assertEqual(StateStore(self.path).read()["phase"], "restored")


if __name__ == "__main__":
    unittest.main()
