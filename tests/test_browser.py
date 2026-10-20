"""Browser profile tests use temporary directories, never the real profile."""
import os
import json
import base64
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from wintuner.core import browser


class BrowserProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.local = self.root / "local"
        app_patch = patch.object(browser, "get_app_dir", return_value=str(self.root))
        env_patch = patch.dict(os.environ, {"LOCALAPPDATA": str(self.local)})
        app_patch.start()
        env_patch.start()
        self.addCleanup(app_patch.stop)
        self.addCleanup(env_patch.stop)
        windows_patch = patch.object(browser, "_iron_windows", side_effect=lambda action, **kw: (
            {"exe": str(self.root / "iron.exe"), "desktop": str(self.root / "Desktop")}
            if action == "Inspect" else {"shortcut": str(self.root / "Desktop/온라인 논술채점 시스템.lnk")}
        ))
        self.windows = windows_patch.start()
        self.addCleanup(windows_patch.stop)

    def test_iron_overwrites_preferences_and_replaces_only_extensions(self):
        src = self.root / "data/sub/chromium"
        src.mkdir(parents=True)
        for name in ("CURRENT", "LOCK", "sample.log", "sample.tmp",
                     "sample.journal", "Cache/data", "Extensions/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/1.7_0/manifest.json"):
            file = src / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(name.encode())
        manifest = src / "Extensions/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/1.7_0/manifest.json"
        manifest.write_text(json.dumps({"name": "Example", "version": "1.7", "manifest_version": 2}))
        (src / "Preferences").write_text(json.dumps({
            "autofill": {"profile_enabled": False, "credit_card_enabled": False, "last_version_deduped": 120},
            "credentials_enable_service": False, "credentials_enable_autosignin": False,
            "profile": {"name": "template user"}, "extensions": {"settings": {"template": {}}},
            "protection": {"macs": {"template": "do not import"}},
        }))
        (src / "empty").mkdir()
        dst = Path(browser.get_chromium_default_dir())
        (dst / "obsolete/nested").mkdir(parents=True)
        (dst / "obsolete/nested/file").write_text("old")
        (dst / "Preferences").write_text(json.dumps({
            "autofill": {"profile_enabled": True, "existing_setting": "keep"},
            "profile": {"name": "existing user"}, "extensions": {"settings": {"existing": {"state": 1}}},
            "protection": {"macs": {"existing": "keep"}},
        }))
        saved = {}
        for name in ("Bookmarks", "History", "Cookies", "Login Data", "Secure Preferences",
                     "Cache/keep"):
            file = dst / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(("existing:" + name).encode())
            saved[name] = file.read_bytes()
        old_extension = dst / "Extensions/existing/manifest.json"
        old_extension.parent.mkdir(parents=True)
        old_extension.write_text("old extension")
        other = dst.parent / "Profile 1/keep"
        other.parent.mkdir()
        other.write_text("keep")

        self.assertTrue(browser.chromium_disable_autofill())
        self.assertEqual((dst / "Preferences").read_bytes(), (src / "Preferences").read_bytes())
        self.assertFalse(old_extension.exists())
        source_files = {p.relative_to(src / "Extensions") for p in (src / "Extensions").rglob("*") if p.is_file()}
        target_files = {p.relative_to(dst / "Extensions") for p in (dst / "Extensions").rglob("*") if p.is_file()}
        self.assertEqual(source_files, target_files)
        for name in source_files:
            self.assertEqual((src / "Extensions" / name).read_bytes(), (dst / "Extensions" / name).read_bytes())
        for name, content in saved.items():
            self.assertEqual((dst / name).read_bytes(), content)
        self.assertEqual((dst / "obsolete/nested/file").read_text(), "old")
        self.assertFalse((dst / "CURRENT").exists())
        self.assertTrue((dst / "Extensions/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa").is_dir())
        self.assertEqual(other.read_text(), "keep")
        stored = self.local / "WinTuner/IronExtensions/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/1.7_0/manifest.json"
        self.assertEqual(stored.read_bytes(), manifest.read_bytes())
        self.assertEqual(self.windows.call_args_list[-1].args, ("Shortcut",))

    def test_running_iron_aborts_before_deleting_profile(self):
        (self.root / "data/sub/chromium").mkdir(parents=True)
        (self.root / "data/sub/chromium/Preferences").write_text('{}')
        (self.root / "data/sub/chromium/Extensions").mkdir()
        dst = Path(browser.get_chromium_default_dir())
        dst.mkdir(parents=True)
        (dst / "keep").write_text("keep")
        self.windows.side_effect = RuntimeError("Iron is running")
        with self.assertRaisesRegex(RuntimeError, "Iron is running"):
            browser.chromium_disable_autofill()
        self.assertEqual((dst / "keep").read_text(), "keep")

    def test_invalid_extension_aborts_before_deleting_profile(self):
        extension = self.root / "data/sub/chromium/Extensions/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        extension.mkdir(parents=True)
        (self.root / "data/sub/chromium/Preferences").write_text('{}')
        dst = Path(browser.get_chromium_default_dir())
        dst.mkdir(parents=True)
        (dst / "keep").write_text("keep")
        with self.assertRaisesRegex(ValueError, "manifest.json"):
            browser.chromium_disable_autofill()
        self.assertEqual((dst / "keep").read_text(), "keep")

    def test_extension_version_selection_uses_numeric_order(self):
        src = self.root / "data/sub/chromium"
        for version in ("1.9", "1.10"):
            path = src / "Extensions/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" / version
            path.mkdir(parents=True)
            (path / "manifest.json").write_text(json.dumps({"version": version}))
        paths = browser._prepare_iron_extensions(src, Path(browser.get_chromium_default_dir()))
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0].name, "1.10")

    def test_shortcut_failure_keeps_profile(self):
        extension = self.root / "data/sub/chromium/Extensions/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/1.0"
        extension.mkdir(parents=True)
        (self.root / "data/sub/chromium/Preferences").write_text('{}')
        (extension / "manifest.json").write_text('{"version":"1.0"}')
        dst = Path(browser.get_chromium_default_dir())
        dst.mkdir(parents=True)
        (dst / "keep").write_text("keep")
        self.windows.side_effect = [{"exe": "iron.exe", "desktop": "Desktop"}, RuntimeError("shortcut failed")]
        with self.assertRaisesRegex(RuntimeError, "shortcut failed"):
            browser.chromium_disable_autofill()
        self.assertEqual((dst / "keep").read_text(), "keep")

    def test_new_profile_gets_complete_preferences_including_original_encoding(self):
        source = self.root / "data/sub/chromium"
        source.mkdir(parents=True)
        (source / "Extensions").mkdir()
        (source / "Preferences").write_bytes(b'\xef\xbb\xbf{"credentials_enable_service":false,"profile":{"name":"old"}}\r\n')
        self.assertTrue(browser.chromium_disable_autofill())
        target = Path(browser.get_chromium_default_dir())
        self.assertEqual((target / "Preferences").read_bytes(), (source / "Preferences").read_bytes())
        self.assertEqual({p.name for p in target.iterdir()}, {"Preferences", "Extensions"})

    def test_invalid_source_preferences_leave_profile_and_shortcuts_untouched(self):
        source = self.root / "data/sub/chromium"
        source.mkdir(parents=True)
        (source / "Extensions").mkdir()
        (source / "Preferences").write_text('broken template JSON')
        target = Path(browser.get_chromium_default_dir())
        target.mkdir(parents=True)
        (target / "Preferences").write_text('{"keep":true}')
        with self.assertRaises(json.JSONDecodeError):
            browser.chromium_disable_autofill()
        self.assertEqual((target / "Preferences").read_text(), '{"keep":true}')
        self.windows.assert_not_called()

    def test_missing_extensions_source_preserves_existing_data(self):
        source = self.root / "data/sub/chromium"
        source.mkdir(parents=True)
        (source / "Preferences").write_text('{}')
        target = Path(browser.get_chromium_default_dir())
        (target / "Extensions").mkdir(parents=True)
        (target / "Preferences").write_text('old preferences')
        (target / "Extensions/keep").write_text('keep')
        with self.assertRaises(FileNotFoundError):
            browser.chromium_disable_autofill()
        self.assertEqual((target / "Preferences").read_text(), 'old preferences')
        self.assertEqual((target / "Extensions/keep").read_text(), 'keep')
        self.windows.assert_not_called()

    def test_missing_iron_template_keeps_existing_profile(self):
        dst = Path(browser.get_chromium_default_dir())
        dst.mkdir(parents=True)
        (dst / "keep").write_text("keep")
        with self.assertRaises(FileNotFoundError):
            browser.chromium_disable_autofill()
        self.assertEqual((dst / "keep").read_text(), "keep")

    def test_chrome_still_merges_and_skips_volatile_files(self):
        src = self.root / "data/sub/chrome"
        src.mkdir(parents=True)
        (src / "Preferences").write_text("new")
        (src / "sample.log").write_text("skip")
        dst = Path(browser.get_chrome_default_dir())
        dst.mkdir(parents=True)
        (dst / "keep").write_text("keep")
        self.assertTrue(browser.chrome_disable_autofill())
        self.assertEqual((dst / "Preferences").read_text(), "new")
        self.assertEqual((dst / "keep").read_text(), "keep")
        self.assertFalse((dst / "sample.log").exists())


@unittest.skipUnless(os.name == "nt", "Windows shortcut integration tests")
class IronShortcutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.desktop = self.root / "Desktop"
        self.common = self.root / "Public Desktop"
        self.desktop.mkdir()
        self.common.mkdir()
        self.iron = self.root / "iron.exe"
        self.iron.touch()
        self.other = self.root / "chrome.exe"
        self.other.touch()
        self.extension = self.root / "extension"
        self.extension.mkdir()
        (self.extension / "manifest.json").write_text('{}')

    def make_link(self, path, target):
        def quote(value):
            return "'" + str(value).replace("'", "''") + "'"
        script = ("$s=New-Object -ComObject WScript.Shell;$l=$s.CreateShortcut("
                  + quote(path) + ");$l.TargetPath=" + quote(target) + ";$l.Save()")
        encoded = base64.b64encode(script.encode("utf-16-le")).decode()
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                       check=True, capture_output=True)

    def apply(self):
        return browser._iron_windows(
            "Shortcut", exe=str(self.iron), desktop=str(self.desktop),
            common_desktop=str(self.common), paths=[str(self.extension)],
            shortcut_name=browser.IRON_SHORTCUT_NAME,
        )

    def test_unknown_names_and_public_links_are_removed_by_target(self):
        old = self.desktop / "random name.lnk"
        public = self.common / "another name.lnk"
        misleading = self.desktop / "Iron browser.lnk"
        self.make_link(old, self.iron)
        self.make_link(public, self.iron)
        self.make_link(misleading, self.other)
        nested = self.desktop / "folder"
        nested.mkdir()
        nested_link = nested / "keep.lnk"
        self.make_link(nested_link, self.iron)
        (self.desktop / "keep.txt").write_text("keep")
        result = self.apply()
        self.assertEqual(result["removed_shortcuts"], 2)
        self.assertFalse(old.exists())
        self.assertFalse(public.exists())
        self.assertTrue(misleading.exists())
        self.assertTrue(nested_link.exists())
        self.assertEqual((self.desktop / "keep.txt").read_text(), "keep")
        self.assertTrue((self.desktop / (browser.IRON_SHORTCUT_NAME + ".lnk")).exists())
        self.assertEqual(self.apply()["removed_shortcuts"], 0)

    def test_unrelated_link_with_requested_name_is_preserved(self):
        collision = self.desktop / (browser.IRON_SHORTCUT_NAME + ".lnk")
        self.make_link(collision, self.other)
        before = collision.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "another application"):
            self.apply()
        self.assertEqual(collision.read_bytes(), before)

    def test_iron_chrome_executable_is_distinguished_from_google_chrome(self):
        iron_folder = self.root / "SRWare Iron (64-Bit)"
        iron_folder.mkdir()
        self.iron = iron_folder / "chrome.exe"
        self.iron.touch()
        iron_link = self.desktop / "unknown browser name.lnk"
        google_link = self.common / "SRWare Iron (64-Bit).lnk"
        self.make_link(iron_link, self.iron)
        self.make_link(google_link, self.other)
        result = self.apply()
        self.assertEqual(result["removed_shortcuts"], 1)
        self.assertFalse(iron_link.exists())
        self.assertTrue(google_link.exists())
        shortcut = Path(result["shortcut"])
        quoted = str(shortcut).replace("'", "''")
        script = ("$s=New-Object -ComObject WScript.Shell;$l=$s.CreateShortcut('" + quoted
                  + "');@{target=$l.TargetPath;icon=$l.IconLocation;args=$l.Arguments;"
                  "working=$l.WorkingDirectory}|ConvertTo-Json -Compress")
        encoded = base64.b64encode(script.encode("utf-16-le")).decode()
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        data = json.loads(subprocess.check_output(
            [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            stderr=subprocess.PIPE,
        ))
        self.assertEqual(Path(data["target"]), self.iron)
        self.assertEqual(Path(data["working"]), iron_folder)
        self.assertEqual(data["icon"], ",0")
        self.assertEqual(data["args"], '--profile-directory=Default --load-extension="'
                         + str(self.extension) + '" --kiosk "http://192.168.0.251"')


if __name__ == "__main__":
    unittest.main()
