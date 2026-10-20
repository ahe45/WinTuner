"""No Wub is launched and no Windows Update settings are changed."""
import os
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QWidget

from wintuner.ui.wub_embed import WubEmbedController
from wintuner.ui.main_window import WinTunerWindow


class WubLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.parent = QWidget()
        self.host = QWidget(self.parent)
        self.status = QLabel(self.parent)
        self.log = Mock()
        self.controller = WubEmbedController(self.parent, self.host, self.status, self.log)
        self.addCleanup(self.cleanup_controller)

    def cleanup_controller(self):
        self.controller.proc = None
        self.app.aboutToQuit.disconnect(self.controller.shutdown)
        self.parent.close()

    def process(self):
        proc = Mock(pid=1234)
        proc.poll.return_value = None
        self.controller.proc = proc
        self.controller.hwnd = 99
        return proc

    def test_window_close_is_requested_and_shutdown_is_idempotent(self):
        proc = self.process()
        with patch("wintuner.ui.wub_winapi.request_close_window") as close:
            self.controller.shutdown()
            self.controller.shutdown()
        close.assert_called_once_with(99, 1234)
        proc.wait.assert_called_once()
        proc.terminate.assert_not_called()
        self.assertIsNone(self.controller.proc)

    def test_unresponsive_window_is_terminated_and_waited_for(self):
        proc = self.process()
        proc.wait.side_effect = [subprocess.TimeoutExpired("Wub", 1), 0]
        with patch("wintuner.ui.wub_winapi.request_close_window"):
            self.controller.shutdown()
        proc.terminate.assert_called_once()
        self.assertEqual(proc.wait.call_count, 2)

    def test_failed_window_close_still_falls_back_to_termination(self):
        proc = self.process()
        proc.wait.side_effect = [subprocess.TimeoutExpired("Wub", 1), 0]
        with patch("wintuner.ui.wub_winapi.request_close_window", side_effect=OSError("invalid window")):
            self.controller.shutdown()
        proc.terminate.assert_called_once()

    def test_final_kill_waits_for_process_exit(self):
        proc = self.process()
        proc.wait.side_effect = [subprocess.TimeoutExpired("Wub", 1), subprocess.TimeoutExpired("Wub", 1), 0]
        with patch("wintuner.ui.wub_winapi.request_close_window"):
            self.controller.shutdown()
        proc.kill.assert_called_once()
        self.assertEqual(proc.wait.call_count, 3)

    def test_application_quit_stops_process_and_delayed_launch_is_ignored(self):
        proc = self.process()
        with patch("wintuner.ui.wub_winapi.request_close_window"), \
             patch("wintuner.ui.wub_embed.subprocess.Popen") as launch:
            self.app.aboutToQuit.emit()
            self.controller.run()
        proc.wait.assert_called_once()
        launch.assert_not_called()

    def test_main_window_close_stops_controller(self):
        class MinimalWindow(WinTunerWindow):
            def __init__(self):
                QMainWindow.__init__(self)
                self.wub_controller = Mock()
        window = MinimalWindow()
        self.assertTrue(window.close())
        window.wub_controller.shutdown.assert_called_once()

    def test_external_launch_is_tracked_and_not_duplicated(self):
        self.controller.host = None
        proc = Mock(pid=1234)
        proc.poll.return_value = None
        with patch("wintuner.ui.wub_embed.subprocess.Popen", return_value=proc) as launch:
            self.controller.run()
            self.controller.run()
        launch.assert_called_once()
        self.assertIs(self.controller.proc, proc)

    def test_real_child_process_exits_and_unrelated_process_survives(self):
        owned = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        def reap(proc):
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)
        self.addCleanup(reap, owned)
        self.addCleanup(reap, unrelated)
        self.controller.proc = owned
        with patch.object(self.controller, "_find_window_by_pid", return_value=None):
            self.controller.shutdown()
        self.assertIsNotNone(owned.poll())
        self.assertIsNone(unrelated.poll())


if __name__ == "__main__":
    unittest.main()
