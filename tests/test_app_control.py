"""Policy and failure recovery tests; never change the host's AppLocker policy."""
import copy
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from wintuner.core import app_control_policy as policy
from wintuner.core.app_control import AppControl, PolicyError, StateStore

SID = "S-1-5-21-111-222-333-1001"
WINDOWS = '<FilePublisherCondition PublisherName="O=MICROSOFT CORPORATION, L=REDMOND, S=WASHINGTON, C=US" ProductName="MICROSOFT® WINDOWS® OPERATING SYSTEM" BinaryName="EXPLORER.EXE"><BinaryVersionRange LowSection="10.0.0.0" HighSection="10.0.0.0" /></FilePublisherCondition>'
HASH = '<FileHashCondition><FileHash Type="SHA256" Data="0x' + 'A' * 64 + '" SourceFileName="approved.exe" SourceFileLength="100" /></FileHashCondition>'
SETTINGS = {"sid": SID, "name": "PC\\user", "files": [{"path": "approved.exe", "condition": HASH}]}


class FakeBackend:
    def __init__(self, path):
        self.path = path
        self.data = {"supported": True, "admin": True, "managed": False, "build": "22631.5000",
                     "machine": "test-machine", "local": policy.EMPTY_POLICY, "effective": policy.EMPTY_POLICY,
                     "users": [{"sid": SID, "name": "PC\\user"}], "service_status": "Stopped",
                     "service_start": 3, "service_delayed": False}
        self.fail_write_once = False
        self.ignore_write_once = False
        self.fail_service_once = False
        self.writes = 0
        self.preflight_error = False
        self.operations = []
        self.runtime_override = None
        self.fail_block_verification = False
        self.runtime_unverified = False
        self.fail_watchdog_arm = False
        self.fail_watchdog_disarm_once = False
        self.fail_watchdog_check_at = None
        self.watchdog_checks = 0

    def call(self, action, **kwargs):
        if action == "prepare_store":
            return {"path": str(self.path)}
        if action == "windows":
            return {"condition": WINDOWS}
        if action == "preflight":
            if self.preflight_error:
                raise PolicyError("recovery denied")
            return {"ok": True}
        raise AssertionError(action)

    def hashes(self, paths):
        return [{"path": path, "condition": HASH} for path in paths]

    def snapshot(self):
        return copy.deepcopy(self.data)

    def service(self, start, delayed=False, run=False):
        self.operations.append(("service", start))
        if self.fail_service_once:
            self.fail_service_once = False
            raise PolicyError("service failure")
        self.data.update(service_start=start, service_delayed=delayed)
        if run:
            self.data["service_status"] = "Running"

    def set_policy(self, xml, before):
        self.operations.append(("policy", xml))
        self.writes += 1
        assert before["local"] == self.data["local"]
        assert before["effective"] == self.data["effective"]
        if self.fail_write_once:
            self.fail_write_once = False
            raise PolicyError("write failure")
        if self.ignore_write_once:
            self.ignore_write_once = False
            return
        self.data.update(local=xml, effective=xml)

    def verify_runtime(self, xml, expected_blocked):
        exe = policy.parse(self.data["effective"]).find("RuleCollection[@Type='Exe']")
        blocked = (exe is not None and exe.get("EnforcementMode") == "Enabled"
                   and self.data["service_status"] == "Running")
        outcome = self.runtime_override or ("blocked" if blocked else "allowed")
        if expected_blocked and self.fail_block_verification:
            outcome = "allowed"
        self.operations.append(("runtime", expected_blocked, outcome))
        return {"verified": not self.runtime_unverified and (outcome == "blocked") == expected_blocked,
                "outcome": outcome, "details": "Injected runtime outcome"}

    def arm_watchdog(self, state):
        self.operations.append(("arm", state["operation_id"]))
        journal = StateStore(self.path).read()
        assert journal["operation_id"] == state["operation_id"]
        assert journal["phase"] == "applying"
        if self.fail_watchdog_arm:
            raise PolicyError("watchdog arm failure")
        return {"armed": True, "operation_id": state["operation_id"],
                "deadline_utc": "2099-01-01T00:00:00Z",
                "result_path": str(self.path / "watchdog-result.json")}

    def disarm_watchdog(self, state):
        self.operations.append(("disarm", state.get("operation_id")))
        if self.fail_watchdog_disarm_once:
            self.fail_watchdog_disarm_once = False
            raise PolicyError("watchdog disarm failure")

    def check_watchdog(self, state):
        self.operations.append(("check_watchdog", state.get("operation_id")))
        self.watchdog_checks += 1
        if self.watchdog_checks == self.fail_watchdog_check_at:
            raise PolicyError("watchdog expired")
        return {"armed": True}


class PolicyTests(unittest.TestCase):
    def test_target_deny_other_users_allowed(self):
        root = policy.parse(policy.build_policy(SID, "Enabled", WINDOWS, [HASH]))
        for kind in ("Exe", "Msi"):
            c = root.find(f"RuleCollection[@Type='{kind}']")
            self.assertEqual(c.get("EnforcementMode"), "Enabled")
            allow, deny = list(c)
            self.assertEqual((allow.get("Action"), allow.get("UserOrGroupSid")), ("Allow", "S-1-1-0"))
            self.assertEqual((deny.get("Action"), deny.get("UserOrGroupSid")), ("Deny", SID))
        self.assertIsNone(root.find("RuleCollection[@Type='Msi']/FilePathRule[@Action='Deny']/Exceptions"))

    def test_windows_exception_is_product_specific(self):
        root = policy.parse(policy.build_policy(SID, "AuditOnly", WINDOWS, []))
        c = root.find(".//Exceptions/FilePublisherCondition")
        self.assertNotEqual(c.get("ProductName"), "*")
        self.assertEqual(c.find("BinaryVersionRange").get("LowSection"), "0.0.0.0")
        self.assertIsNone(root.find(".//Exceptions/FilePathCondition"))

    def test_appx_retained_and_hashes_deduplicated(self):
        root = policy.parse(policy.build_policy(SID, "Enabled", WINDOWS, [HASH, HASH]))
        self.assertIsNotNone(root.find("RuleCollection[@Type='Appx']/FilePublisherRule"))
        self.assertEqual(len(root.findall(".//Exceptions/FileHashCondition")), 1)

    def test_invalid_target_and_publisher_rejected(self):
        for sid in ("S-1-1-0", "S-1-5-32-544", "not-a-sid"):
            with self.assertRaises(ValueError):
                policy.build_policy(sid, "Enabled", WINDOWS, [])
        with self.assertRaises(ValueError):
            policy.build_policy(SID, "Enabled", WINDOWS.replace("MICROSOFT CORPORATION", "OTHER"), [])

    def test_semantic_comparison_ignores_xml_format_and_empty_collections(self):
        self.assertEqual(policy.signature(policy.EMPTY_POLICY), policy.signature(
            '<AppLockerPolicy Version="1">\n<RuleCollection EnforcementMode="NotConfigured" Type="Exe" />\n</AppLockerPolicy>'))

    def test_same_rules_ignores_mode_but_not_hashes_or_target(self):
        audit = policy.build_policy(SID, "AuditOnly", WINDOWS, [HASH])
        self.assertTrue(policy.same_rules(audit, policy.build_policy(SID, "Enabled", WINDOWS, [HASH])))
        self.assertFalse(policy.same_rules(audit, policy.build_policy(SID, "Enabled", WINDOWS, [])))

    def test_restore_preserves_unrelated_collection(self):
        original = policy.build_policy(SID, "Enabled", WINDOWS, [])
        root = policy.parse(original)
        ET.SubElement(root, "RuleCollection", Type="Script", EnforcementMode="AuditOnly")
        current = ET.tostring(root, encoding="unicode")
        restored = policy.parse(policy.replace_owned(current, original, policy.EMPTY_POLICY))
        self.assertEqual([c.get("Type") for c in restored], ["Script"])

    def test_modified_managed_collection_is_not_overwritten(self):
        original = policy.build_policy(SID, "Enabled", WINDOWS, [])
        changed = original.replace('Action="Deny"', 'Action="Allow"')
        with self.assertRaises(ValueError):
            policy.replace_owned(changed, original, policy.EMPTY_POLICY)

    def test_audit_release_preserves_unrelated_collection_and_rule_contents(self):
        root = policy.parse(policy.build_machine_policy([HASH]))
        ET.SubElement(root, "RuleCollection", Type="Script", EnforcementMode="Enabled")
        original = ET.tostring(root, encoding="unicode")
        released = policy.audit_policy(original)
        self.assertTrue(policy.same_rules(original, released))
        actual = policy.parse(released)
        self.assertEqual(actual.find("RuleCollection[@Type='Script']").get("EnforcementMode"), "Enabled")
        for kind in policy.COLLECTIONS:
            self.assertEqual(actual.find(f"RuleCollection[@Type='{kind}']").get("EnforcementMode"), "AuditOnly")


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)
        self.backend = FakeBackend(self.path)
        self.store = StateStore(self.path)
        self.service = AppControl(self.backend, self.store, validation_mode=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_audit_enforce_restore_preserves_first_backup(self):
        first = self.backend.snapshot()
        result = self.service.apply(SETTINGS, "AuditOnly")
        self.assertIn("검사 모드", result["title"])
        created = self.store.read()["created"]
        self.service.apply(SETTINGS, "Enabled", reviewed=True)
        self.assertEqual(self.store.read()["baseline"], first)
        self.assertEqual(self.store.read()["created"], created)
        self.assertEqual(self.service.status()["title"], "차단 중")
        result = self.service.restore()
        self.assertEqual(policy.signature(self.backend.data["local"]), ())
        self.assertEqual(self.backend.data["service_start"], 2)
        self.assertFalse(result["state"]["service_restart_needed"])
        self.assertTrue(result["state"]["service_configuration_retained"])

    def test_enforce_requires_audit_and_review(self):
        with self.assertRaises(PolicyError):
            self.service.apply(SETTINGS, "Enabled", reviewed=True)
        self.assertEqual(self.backend.writes, 0)
        self.service.apply(SETTINGS, "AuditOnly")
        with self.assertRaises(PolicyError):
            self.service.apply(SETTINGS, "Enabled")
        changed = dict(SETTINGS, files=[])
        with self.assertRaises(PolicyError):
            self.service.apply(changed, "Enabled", reviewed=True)

    def test_failed_write_restores_and_keeps_backup(self):
        self.backend.fail_write_once = True
        with self.assertRaisesRegex(PolicyError, "write failure"):
            self.service.apply(SETTINGS, "AuditOnly")
        self.assertEqual(self.store.read()["phase"], "restored")
        self.assertEqual(self.backend.data["service_start"], 2)
        self.assertEqual(policy.signature(self.backend.data["local"]), ())

    def test_unverified_write_rolls_back(self):
        self.backend.ignore_write_once = True
        with self.assertRaises(PolicyError):
            self.service.apply(SETTINGS, "AuditOnly")
        self.assertEqual(self.store.read()["phase"], "restored")

    def test_service_failure_rolls_back(self):
        self.backend.fail_service_once = True
        with self.assertRaises(PolicyError):
            self.service.apply(SETTINGS, "AuditOnly")
        self.assertEqual(self.store.read()["phase"], "restored")

    def test_existing_policy_is_untouched(self):
        existing = policy.build_policy(SID, "Enabled", WINDOWS, [])
        self.backend.data.update(local=existing, effective=existing)
        with self.assertRaises(PolicyError):
            self.service.apply(SETTINGS, "AuditOnly")
        self.assertEqual(self.backend.writes, 0)
        self.assertIsNone(self.store.read())

    def test_external_edit_prevents_restore(self):
        self.service.apply(SETTINGS, "AuditOnly")
        changed = self.backend.data["local"].replace('Action="Deny"', 'Action="Allow"')
        self.backend.data.update(local=changed, effective=changed)
        with self.assertRaises(PolicyError):
            self.service.restore()
        self.assertEqual(self.backend.data["local"], changed)
        self.assertEqual(self.service.status()["title"], "정책 충돌")

    def test_interrupted_apply_can_restore_before_or_after_write(self):
        self.service.apply(SETTINGS, "AuditOnly")
        state = self.store.read()
        state["phase"] = "applying"
        self.store.write(state)
        self.assertIn("부분 적용", self.service.status()["title"])
        self.service.restore()
        self.assertEqual(self.store.read()["phase"], "restored")

    def test_interrupted_restore_can_be_retried(self):
        self.service.apply(SETTINGS, "AuditOnly")
        state = self.store.read()
        state.update(phase="restoring", previous_policy=state["last_policy"], last_policy=policy.EMPTY_POLICY)
        self.store.write(state)
        self.backend.data.update(local=policy.EMPTY_POLICY, effective=policy.EMPTY_POLICY)
        self.service.restore()
        self.assertEqual(self.store.read()["phase"], "restored")

    def test_unrelated_policy_survives_restore(self):
        self.service.apply(SETTINGS, "AuditOnly")
        root = policy.parse(self.backend.data["local"])
        ET.SubElement(root, "RuleCollection", Type="Script", EnforcementMode="AuditOnly")
        changed = ET.tostring(root, encoding="unicode")
        self.backend.data.update(local=changed, effective=changed)
        self.service.restore()
        self.assertIsNotNone(policy.parse(self.backend.data["local"]).find("RuleCollection[@Type='Script']"))

    def test_external_service_change_is_not_reset(self):
        self.service.apply(SETTINGS, "AuditOnly")
        self.backend.data.update(service_start=4)
        result = self.service.restore()
        self.assertEqual(self.backend.data["service_start"], 4)
        self.assertEqual(result["state"]["phase"], "restored")

    def test_missing_target_and_managed_device_fail_before_write(self):
        self.backend.data["users"] = []
        with self.assertRaises(PolicyError):
            self.service.apply(SETTINGS, "AuditOnly")
        self.backend.data["users"] = [{"sid": SID, "name": "PC\\user"}]
        self.backend.data["managed"] = True
        with self.assertRaises(PolicyError):
            self.service.apply(SETTINGS, "AuditOnly")
        self.assertEqual(self.backend.writes, 0)

    def test_stopped_service_is_not_reported_as_blocking(self):
        self.service.apply(SETTINGS, "AuditOnly")
        self.service.apply(SETTINGS, "Enabled", reviewed=True)
        self.backend.data["service_status"] = "Stopped"
        self.assertNotEqual(self.service.status()["title"], "차단 중")

    def test_foreign_machine_backup_is_rejected(self):
        self.service.apply(SETTINGS, "AuditOnly")
        self.backend.data["machine"] = "other-machine"
        with self.assertRaises(PolicyError):
            self.service.restore()

    def test_corrupt_backup_is_not_overwritten(self):
        (self.path / "state.json").write_text("broken", encoding="utf-8")
        with self.assertRaises(PolicyError):
            self.service.apply(SETTINGS, "AuditOnly")
        self.assertEqual((self.path / "state.json").read_text(), "broken")

    def test_machine_enable_works_with_only_administrator_accounts(self):
        self.backend.data["users"] = []
        status = self.service.enable()
        self.assertEqual(status["title"], "차단 켜짐")
        self.assertTrue(status["enabled"])
        self.assertFalse(status["can_enable"])
        self.assertEqual(status["state"]["settings"]["scope"], "machine")
        restored = self.service.restore()
        self.assertEqual(restored["title"], "차단 꺼짐")
        self.assertTrue(restored["can_enable"])

    def test_machine_rules_cover_everyone_without_admin_bypass(self):
        xml = policy.build_machine_policy([HASH, HASH])
        root = policy.parse(xml)
        for rule in root.findall(".//*[@UserOrGroupSid]"):
            self.assertEqual(rule.get("UserOrGroupSid"), "S-1-1-0")
        exe = root.find("RuleCollection[@Type='Exe']")
        self.assertFalse(any(c.get("Path") == "*" for c in exe.findall(".//FilePathCondition")))
        paths = {c.get("Path") for c in exe.findall("./FilePathRule/Conditions/FilePathCondition")}
        self.assertEqual(paths, {"%WINDIR%\\*", "%PROGRAMFILES%\\*"})
        self.assertEqual(len(exe.findall(".//FileHash")), 1)
        self.assertEqual(root.find("RuleCollection[@Type='Msi']/FilePathRule").get("Action"), "Deny")

    def test_machine_policy_requires_recovery_hash(self):
        with self.assertRaises(ValueError):
            policy.build_machine_policy([])

    def test_recovery_preflight_failure_prevents_all_changes(self):
        self.backend.preflight_error = True
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertEqual(self.backend.writes, 0)
        self.assertIsNone(self.store.read())
        self.assertEqual(self.backend.data["service_start"], 3)

    def test_legacy_policy_migrates_without_losing_original_backup(self):
        self.service.apply(SETTINGS, "AuditOnly")
        baseline = self.store.read()["baseline"]
        self.assertTrue(self.service.status()["can_enable"])
        self.service.enable()
        self.assertEqual(self.store.read()["baseline"], baseline)
        self.service.restore()
        self.assertEqual(policy.signature(self.backend.data["local"]), ())

    def test_machine_enable_failure_rolls_back(self):
        self.backend.fail_write_once = True
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertEqual(self.store.read()["phase"], "restored")

    def test_new_accounts_do_not_change_machine_status(self):
        self.service.enable()
        self.backend.data["users"] = [{"sid": "S-1-5-21-111-222-333-9999", "name": "new-user"}]
        self.assertTrue(self.service.status()["enabled"])

    def test_release_gate_prevents_enabling_before_isolated_validation(self):
        release = AppControl(self.backend, self.store)
        with self.assertRaises(PolicyError):
            release.enable()
        with self.assertRaises(PolicyError):
            release.apply({"scope": "machine", "files": [{"condition": HASH}],
                           "recovery_paths": ["approved.exe"]}, "Enabled")
        self.assertFalse(any(op[0] in ("service", "policy", "arm") for op in self.backend.operations))
        self.assertIsNone(self.store.read())

    def test_machine_apply_rejects_non_enforcement_modes_before_changes(self):
        settings = {"scope": "machine", "files": [{"condition": HASH}],
                    "recovery_paths": ["approved.exe"]}
        for mode in ("AuditOnly", "NotConfigured", "invalid"):
            with self.subTest(mode=mode):
                with self.assertRaises((ValueError, PolicyError)):
                    self.service.apply(settings, mode)
                self.assertIsNone(self.store.read())
                self.assertFalse(any(op[0] in ("service", "policy", "arm") for op in self.backend.operations))

    def test_runtime_mismatch_after_enable_automatically_restores(self):
        self.backend.fail_block_verification = True
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertEqual(self.store.read()["phase"], "restored")
        self.assertFalse(policy.has_policy(self.backend.data["local"]))

    def test_status_requires_current_runtime_evidence(self):
        self.service.enable()
        self.backend.runtime_override = "allowed"
        status = self.service.status()
        self.assertFalse(status["enabled"])
        self.assertNotEqual(status["title"], "차단 켜짐")
        self.assertTrue(status["restore_available"])

    def test_unverified_runtime_is_not_reported_blocked(self):
        self.service.enable()
        self.backend.runtime_unverified = True
        self.assertFalse(self.service.status()["enabled"])

    def test_restored_journal_with_new_runtime_failure_keeps_recovery_available(self):
        self.service.enable()
        self.service.restore()
        self.backend.runtime_override = "blocked"
        status = self.service.status()
        self.assertNotEqual(status["title"], "차단 꺼짐")
        self.assertTrue(status["restore_available"])
        self.assertFalse(status["can_enable"])
        with self.assertRaises(PolicyError):
            self.service.restore()
        self.assertEqual(self.store.read()["phase"], "restoring")
        self.backend.runtime_override = None
        self.service.restore()
        self.assertEqual(self.store.read()["phase"], "restored")

    def test_lingering_block_fallback_preserves_current_unrelated_policy(self):
        self.service.enable()
        root = policy.parse(policy.EMPTY_POLICY)
        ET.SubElement(root, "RuleCollection", Type="Script", EnforcementMode="Enabled")
        current = ET.tostring(root, encoding="unicode")
        self.backend.data.update(local=current, effective=current)
        self.backend.runtime_override = "blocked"
        with self.assertRaises(PolicyError):
            self.service.restore()
        script = policy.parse(self.backend.data["local"]).find("RuleCollection[@Type='Script']")
        self.assertIsNotNone(script)
        self.assertEqual(script.get("EnforcementMode"), "Enabled")

    def test_empty_xml_with_remaining_runtime_block_is_not_reported_restored(self):
        self.service.enable()
        baseline = copy.deepcopy(self.store.read()["baseline"])
        self.backend.data.update(local=policy.EMPTY_POLICY, effective=policy.EMPTY_POLICY)
        self.backend.runtime_override = "blocked"
        with self.assertRaises(PolicyError):
            self.service.restore()
        self.assertEqual(self.store.read()["phase"], "restoring")
        self.assertEqual(self.store.read()["baseline"], baseline)
        self.assertTrue(self.service.status()["restore_available"])
        self.assertTrue(any(op[0] == "policy" and policy.has_policy(op[1]) and all(
            c.get("EnforcementMode") == "AuditOnly" for c in policy.parse(op[1]) if c.get("Type") in policy.COLLECTIONS)
            for op in self.backend.operations), "Lingering enforcement requires an explicit AuditOnly release attempt")

    def test_watchdog_arm_failure_prevents_policy_and_service_changes(self):
        self.backend.fail_watchdog_arm = True
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertFalse(any(op[0] in ("service", "policy") for op in self.backend.operations))
        self.assertEqual(self.backend.data["service_start"], 3)

    def test_watchdog_disarm_failure_triggers_safe_rollback(self):
        self.backend.fail_watchdog_disarm_once = True
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertEqual(self.store.read()["phase"], "restored")
        self.assertFalse(policy.has_policy(self.backend.data["local"]))

    def test_watchdog_expiration_before_policy_write_never_enforces(self):
        self.backend.fail_watchdog_check_at = 1
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertFalse(any(op[0] == "policy" for op in self.backend.operations))
        self.assertEqual(self.store.read()["phase"], "restored")

    def test_watchdog_expiration_after_policy_write_rolls_back(self):
        self.backend.fail_watchdog_check_at = 2
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertEqual(self.store.read()["phase"], "restored")
        self.assertFalse(policy.has_policy(self.backend.data["local"]))

    def test_unverified_runtime_before_enable_prevents_every_mutation(self):
        self.backend.runtime_unverified = True
        with self.assertRaises(PolicyError):
            self.service.enable()
        self.assertIsNone(self.store.read())
        self.assertFalse(any(op[0] in ("arm", "service", "policy") for op in self.backend.operations))

    def test_watchdog_armed_before_mutations_and_disarmed_after_runtime_verification(self):
        self.service.enable()
        operations = self.backend.operations
        armed = next(i for i, op in enumerate(operations) if op[0] == "arm")
        mutation = next(i for i, op in enumerate(operations) if op[0] in ("service", "policy"))
        verified = next(i for i, op in enumerate(operations) if op == ("runtime", True, "blocked"))
        disarmed = next(i for i, op in enumerate(operations) if op[0] == "disarm")
        self.assertLess(armed, mutation)
        self.assertLess(verified, disarmed)

    def test_already_removed_policy_can_restore_active_journal_idempotently(self):
        self.service.enable()
        baseline = copy.deepcopy(self.store.read()["baseline"])
        self.backend.data.update(local=policy.EMPTY_POLICY, effective=policy.EMPTY_POLICY)
        self.service.restore()
        self.assertEqual(self.store.read()["phase"], "restored")
        self.assertEqual(self.store.read()["baseline"], baseline)

    def test_restore_verifies_audit_mode_before_removing_rules(self):
        self.service.enable()
        self.backend.operations.clear()
        self.service.restore()
        operations = self.backend.operations
        writes = [(i, op[1]) for i, op in enumerate(operations) if op[0] == "policy"]
        audit = next(i for i, xml in writes if policy.has_policy(xml) and all(
            c.get("EnforcementMode") == "AuditOnly" for c in policy.parse(xml) if c.get("Type") in policy.COLLECTIONS))
        removed = next(i for i, xml in writes if not policy.has_policy(xml))
        self.assertLess(audit, removed)
        self.assertIn(("runtime", False, "allowed"), operations[audit + 1:removed])
        self.assertIn(("runtime", False, "allowed"), operations[removed + 1:])


if __name__ == "__main__":
    unittest.main()
