"""Read-only native validation of the watchdog protocol; never registers tasks."""
import json
import base64
import os
from pathlib import Path
import subprocess
import unittest
import xml.etree.ElementTree as ET

from wintuner.core import app_control_policy as policy


SCRIPT = Path(__file__).resolve().parents[1] / "wintuner/core/app_control_watchdog.ps1"
POWERSHELL = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
ID = "ac81ab21-2b65-4a72-9c9b-b700b209c282"
HASH = '<FileHashCondition><FileHash Type="SHA256" Data="0x' + "A" * 64 + '" SourceFileName="fixture.exe" SourceFileLength="1" /></FileHashCondition>'


def audit_copy(xml):
    root = policy.parse(xml)
    for collection in root:
        if collection.get("Type") in policy.COLLECTIONS:
            collection.set("EnforcementMode", "AuditOnly")
    return ET.tostring(root, encoding="unicode")


@unittest.skipUnless(os.name == "nt" and POWERSHELL.is_file(), "Windows PowerShell is required")
class WatchdogProtocolTests(unittest.TestCase):
    def payload(self):
        expected = policy.build_machine_policy([HASH])
        return dict(operation_id=ID, expected_xml=expected,
                    release_xml=audit_copy(expected), deadline_seconds=120)

    def validate(self, payload, action="Arm"):
        # ValidateOnly returns before elevation, directory/ACL, task, policy,
        # registry or service operations. Input fixtures remain in memory.
        result = subprocess.run(
            [str(POWERSHELL), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(SCRIPT), "-Action", action, "-ValidateOnly"],
            input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            capture_output=True, timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.assertFalse(result.stderr, result.stderr.decode(errors="replace"))
        parsed = json.loads(result.stdout.decode("utf-8-sig"))
        self.assertEqual(result.returncode == 0, parsed["ok"], parsed)
        return parsed

    def test_current_machine_policy_can_arm_with_explicit_audit_release(self):
        result = self.validate(self.payload())
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["result"]["valid"])

    def test_semantically_equal_release_ignores_element_attribute_order_and_formatting(self):
        payload = self.payload()
        root = ET.fromstring(payload["release_xml"])
        for node in root.iter():
            node.attrib = dict(reversed(list(node.attrib.items())))
            node[:] = reversed(list(node))
        ET.indent(root)
        payload["release_xml"] = ET.tostring(root, encoding="unicode")
        result = self.validate(payload)
        self.assertTrue(result["ok"], result)

    def test_enabled_or_empty_release_is_rejected(self):
        for release in (self.payload()["expected_xml"], policy.EMPTY_POLICY):
            with self.subTest(release=release[:50]):
                payload = self.payload()
                payload["release_xml"] = release
                result = self.validate(payload)
                self.assertFalse(result["ok"])
                self.assertIn("AuditOnly", result["error"])

    def test_changed_rules_are_not_accepted_as_release(self):
        payload = self.payload()
        payload["release_xml"] = payload["release_xml"].replace("%WINDIR%", "%OSDRIVE%")
        result = self.validate(payload)
        self.assertFalse(result["ok"])
        self.assertIn("same owned rules", result["error"])

    def test_foreign_controlled_rules_are_rejected_even_when_release_matches(self):
        payload = self.payload()
        payload["expected_xml"] = payload["expected_xml"].replace("WinTuner: Windows programs", "External Windows rule")
        payload["release_xml"] = audit_copy(payload["expected_xml"])
        result = self.validate(payload)
        self.assertFalse(result["ok"])
        self.assertIn("not owned", result["error"])

    def test_unrelated_collection_differences_do_not_change_owned_signature(self):
        payload = self.payload()
        root = ET.fromstring(payload["release_xml"])
        ET.SubElement(root, "RuleCollection", Type="Script", EnforcementMode="Enabled")
        payload["release_xml"] = ET.tostring(root, encoding="unicode")
        result = self.validate(payload)
        self.assertTrue(result["ok"], result)

    def test_duplicate_collections_and_dtd_are_rejected(self):
        for xml in (
            '<AppLockerPolicy Version="1"><RuleCollection Type="Exe"/><RuleCollection Type="Exe"/></AppLockerPolicy>',
            '<!DOCTYPE AppLockerPolicy [<!ENTITY x SYSTEM "file:///C:/Windows/win.ini">]><AppLockerPolicy Version="1">&x;</AppLockerPolicy>',
        ):
            with self.subTest(xml=xml[:60]):
                payload = self.payload()
                payload["expected_xml"] = xml
                self.assertFalse(self.validate(payload)["ok"])

    def test_paths_ids_and_deadlines_cannot_escape_fixed_recovery_contract(self):
        for update in (
            dict(operation_id="../../other"),
            dict(operation_id=ID + '" -Command evil'),
            dict(store_path=r"C:\Users\Public\Watchdog"),
            dict(deadline_seconds=29),
            dict(deadline_seconds=301),
        ):
            with self.subTest(update=update):
                payload = self.payload()
                payload.update(update)
                self.assertFalse(self.validate(payload)["ok"])

    def test_default_deadline_and_disarm_recover_input_are_validated_without_mutation(self):
        payload = self.payload()
        del payload["deadline_seconds"]
        self.assertTrue(self.validate(payload)["ok"])
        for action in ("Disarm", "Recover"):
            with self.subTest(action=action):
                self.assertTrue(self.validate(dict(operation_id=ID), action)["ok"])

    def classify_generation(self, state, machine="fixture-machine"):
        # Execute only the pure classification function selected from the PS AST.
        # The production script's action dispatch, file reads, registry access,
        # and scheduled-task/policy commands are never invoked by this test.
        source = str(SCRIPT).replace("'", "''")
        command = f"""
$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$ast=[Management.Automation.Language.Parser]::ParseFile('{source}',[ref]$null,[ref]$null)
$function=$ast.Find({{param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Classify-Generation'}},$true)
. ([scriptblock]::Create($function.Extent.Text))
$request=[Console]::In.ReadToEnd() | ConvertFrom-Json
try {{
    $result=Classify-Generation $request.state $request.id $request.machine 'fixture-machine'
    @{{ok=$true;status=$result.status}} | ConvertTo-Json -Compress
}} catch {{ @{{ok=$false;error=$_.Exception.Message}} | ConvertTo-Json -Compress }}
"""
        result = subprocess.run(
            [str(POWERSHELL), "-NoProfile", "-NonInteractive", "-EncodedCommand",
             base64.b64encode(command.encode("utf-16-le")).decode("ascii")],
            input=json.dumps(dict(state=state, id=ID, machine=machine)).encode(),
            capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        return json.loads(result.stdout.decode("utf-8-sig"))

    def test_old_or_missing_generation_cannot_release_a_new_identical_policy(self):
        for state in (None, dict(version=1, machine="fixture-machine", phase="active",
                                 operation_id="another-operation")):
            with self.subTest(state=state):
                self.assertEqual(self.classify_generation(state), dict(ok=True, status="superseded"))

    def test_same_generation_remains_recoverable_after_durable_active_commit(self):
        for phase in ("applying", "active", "restoring", "restored"):
            with self.subTest(phase=phase):
                result = self.classify_generation(dict(version=1, machine="fixture-machine",
                                                       phase=phase, operation_id=ID))
                self.assertEqual(result, dict(ok=True, status="current"))

    def test_invalid_or_foreign_generation_cannot_authorize_recovery(self):
        for update in (dict(version=2), dict(machine="another-machine"), dict(phase="unknown")):
            with self.subTest(update=update):
                state = dict(version=1, machine="fixture-machine", phase="active", operation_id=ID)
                state.update(update)
                self.assertFalse(self.classify_generation(state)["ok"])


if __name__ == "__main__":
    unittest.main()
