"""Policy recovery must not reconfigure the protected Windows service."""
import copy
import unittest
from unittest.mock import Mock

from wintuner.core.app_control import AppControl
from wintuner.core import app_control_policy as policy


ACTIVE_POLICY = '''<AppLockerPolicy Version="1">
<RuleCollection Type="Exe" EnforcementMode="Enabled">
<FilePathRule Id="98a8d76c-f8a6-5454-ad2f-0e2829defb80"
 Name="WinTuner: Windows programs" Description="Managed by WinTuner"
 UserOrGroupSid="S-1-1-0" Action="Allow">
<Conditions><FilePathCondition Path="%WINDIR%\\*" /></Conditions>
</FilePathRule></RuleCollection></AppLockerPolicy>'''


class ProtectedServiceRecoveryTests(unittest.TestCase):
    def recover(self, interrupted=False, start=2):
        baseline = {
            "machine": "test-machine", "admin": True, "supported": True,
            "managed": False, "local": policy.EMPTY_POLICY,
            "effective": policy.EMPTY_POLICY, "service_start": 3,
            "service_delayed": False, "service_status": "Stopped",
        }
        current = dict(baseline, local=ACTIVE_POLICY, effective=ACTIVE_POLICY,
                       service_start=start, service_status="Running")
        restored = dict(current, local=policy.EMPTY_POLICY,
                        effective=policy.EMPTY_POLICY)
        state = {
            "version": 1, "machine": "test-machine", "baseline": baseline,
            "phase": "active", "last_policy": ACTIVE_POLICY, "mode": "Enabled",
            "settings": {"scope": "machine", "files": []},
        }
        if interrupted:
            current = dict(restored)
            state.update(phase="restoring", last_policy=policy.EMPTY_POLICY,
                         previous_policy=ACTIVE_POLICY)
        saved_baseline = copy.deepcopy(baseline)
        backend = Mock()
        backend.snapshot.side_effect = lambda: copy.deepcopy(current)
        backend.set_policy.side_effect = lambda xml, before: current.update(local=xml, effective=xml)
        backend.verify_runtime.return_value = {"verified": True, "outcome": "allowed", "details": ""}
        backend.service.side_effect = PermissionError("Access is denied")
        store = Mock()
        writes = []
        store.write.side_effect = lambda value: writes.append(copy.deepcopy(value))

        AppControl(backend=backend, store=store)._restore_locked(state)

        backend.service.assert_not_called()
        self.assertEqual(policy.signature(current["local"]), policy.signature(policy.EMPTY_POLICY))
        backend.verify_runtime.assert_called()
        self.assertEqual(writes[-1]["phase"], "restored")
        self.assertTrue(writes[-1]["service_configuration_retained"])
        self.assertFalse(writes[-1]["service_restart_needed"])
        self.assertEqual(state["baseline"], saved_baseline)

    def test_restore_succeeds_without_service_reconfiguration(self):
        self.recover()

    def test_retry_after_previous_service_access_denied(self):
        self.recover(interrupted=True)

    def test_external_service_configuration_is_left_untouched(self):
        self.recover(start=4)


if __name__ == "__main__":
    unittest.main()
