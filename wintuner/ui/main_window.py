from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QMainWindow,
    QComboBox,
)

from wintuner import core
from wintuner.ui.preferences import (
    load_ip_prefs_into_ui,
    load_ui_prefs_into_ui,
    save_ip_prefs_from_ui,
    save_ui_prefs_from_ui,
)
from wintuner.ui.run_flow import build_task_selection, start_selected_tasks
from wintuner.ui.widgets import LogEmitter
from wintuner.ui import window_actions, window_layout, window_progress, window_state


class WinTunerWindow(QMainWindow):
    COMPACT_WIDTH = 1250
    WINDOW_HEIGHT = 720
    SECTION_ITEM_SPACING = 5

    def __init__(self):
        super().__init__()
        self.runner = None
        self.thread = None
        self.log_emitter = LogEmitter()
        self.log_emitter.message.connect(self._append_log_ui)
        self.log_emitter.current_task.connect(self._set_current_task_ui)
        self.log_emitter.finished.connect(self._finalize_after_run)
        self._log_lines = []
        self._log_dialog = None
        self._progress = window_progress.create_progress_state()
        self._current_task_text = "대기 중"
        self._wallpaper_mode = "solid"
        self._wallpaper_color = "0 0 0"
        self._wallpaper_image_path = ""
        self._wallpaper_fit = "fill"

        self.setWindowTitle("WinTuner - Windows 설정 도구 (유플러스시스템)")
        self.setObjectName("WinTunerRoot")
        self.setFixedSize(self.COMPACT_WIDTH, self.WINDOW_HEIGHT)

        self._build_widgets()
        self._refresh_adapters()
        self._load_ip_prefs_into_ui()
        self._load_ui_prefs_into_ui()
        self._refresh_dependent_widget_states()
        self._refresh_monitor_status(sync_checkbox=True)
        self._connect_progress_triggers()
        self._update_progress_total()
        QTimer.singleShot(300, self._on_run_wub)
        QTimer.singleShot(200, self._apply_defender_exclusion)

    def _build_widgets(self):
        window_layout.build_widgets(self)

    def _append_log(self, text):
        window_progress.append_log(self, text)

    def _set_current_task(self, text):
        window_progress.set_current_task(self, text)

    def _set_current_task_ui(self, text):
        window_progress.set_current_task_ui(self, text)

    def _append_log_ui(self, text):
        window_progress.append_log_ui(self, text)

    def _clear_log(self):
        window_progress.clear_log(self)

    def _show_log_dialog(self):
        window_progress.show_log_dialog(self)

    def _clear_log_dialog_refs(self, *args):
        window_progress.clear_log_dialog_refs(self, *args)

    def _connect_progress_triggers(self):
        window_progress.connect_progress_triggers(self)

    def _progress_task_checkboxes(self):
        return window_state.progress_task_checkboxes(self)

    def _selected_task_count(self) -> int:
        return window_state.selected_task_count(self)

    def _update_progress_total(self, *args):
        window_progress.update_progress_total(self)

    def _update_run_button_state(self):
        window_state.update_run_button_state(self)

    def _run_locked_widgets(self):
        return window_state.run_locked_widgets(self)

    def _set_running_controls_state(self, running: bool):
        window_state.set_running_controls_state(self, running)

    def _refresh_dependent_widget_states(self):
        window_state.refresh_dependent_widget_states(self)

    def _begin_progress(self):
        window_progress.begin_progress(self)

    def _advance_progress(self, text: str):
        window_progress.advance_progress(self, text)

    def _finish_progress(self):
        window_progress.finish_progress(self)

    def _apply_progress_display(self):
        window_progress.apply_progress_display(self)

    def _progress_summary_text(self) -> str:
        return window_progress.progress_summary_text(self)

    def _show_completion_summary(self):
        window_progress.show_completion_summary_dialog(self)

    def _on_run_wub(self):
        self.wub_controller.run()

    def closeEvent(self, event):
        super().closeEvent(event)
        if event.isAccepted():
            self.wub_controller.shutdown()

    def eventFilter(self, obj, event):
        if hasattr(self, "wub_controller") and self.wub_controller.handle_event_filter(obj, event):
            return True
        return super().eventFilter(obj, event)

    def _refresh_adapters(self):
        window_actions.refresh_adapters(self)

    def _populate_power_mode_combo(self, combo: QComboBox, default_mode: str):
        window_actions.populate_power_mode_combo(combo, default_mode)

    def _combo_data(self, combo: QComboBox, fallback: str = "") -> str:
        return window_actions.combo_data(combo, fallback)

    def _wallpaper_mode_label(self) -> str:
        return window_actions.wallpaper_mode_label(self)

    def _update_wallpaper_widgets_state(self):
        window_actions.update_wallpaper_widgets_state(self)

    def _show_wallpaper_settings_dialog(self):
        window_actions.show_wallpaper_settings_dialog(self)

    def _style_time_combo(self, combo: QComboBox):
        window_actions.style_time_combo(combo)

    def _set_widgets_enabled(self, enabled: bool, *widgets):
        window_state.set_widgets_enabled(enabled, *widgets)

    def _all_task_checkboxes(self):
        return window_state.all_task_checkboxes(self)

    def _current_browser_targets(self) -> tuple[bool, bool]:
        return window_state.current_browser_targets(self)

    def _monitor_time_value(self, hour_combo: QComboBox, minute_combo: QComboBox) -> str:
        return window_state.monitor_time_value(hour_combo, minute_combo)

    def _monitor_delete_at_value(self) -> str:
        return window_state.monitor_delete_at_value(self)

    def _choose_copy_dest(self, target_edit):
        window_actions.choose_copy_dest(self, target_edit)

    def _bump_ip_last(self, ip_widget, delta: int):
        window_actions.bump_ip_last(ip_widget, delta)

    def _update_browser_widgets_state(self):
        window_state.update_browser_widgets_state(self)

    def _on_toggle_browser_enable(self):
        self._update_browser_widgets_state()
        if self.chk_browser_enable.isChecked():
            self._append_log("[브라우저 설정] 브라우저 설정 적용: 사용")
        else:
            self._append_log("[브라우저 설정] 브라우저 설정 적용: 해제")

    def _on_change_browser_mode(self):
        if self.rb_browser_iron.isChecked():
            self._append_log("[브라우저 설정] Iron 설정 반영 및 확장 자동 로드 선택")
        elif self.rb_browser_chrome.isChecked():
            self._append_log("[브라우저 설정] 크롬 자동완성 끄기 선택")

    def _update_power_mode_widgets_state(self):
        window_state.update_power_mode_widgets_state(self)

    def _on_toggle_power_mode(self):
        self._update_power_mode_widgets_state()
        if self.chk_power_mode.isChecked():
            self._append_log("[전원 모드] 배터리 성능 모드 설정: 사용")
        else:
            self._append_log("[전원 모드] 배터리 성능 모드 설정: 해제")

    def _on_change_power_mode(self):
        if not hasattr(self, "cmb_power_ac") or not hasattr(self, "cmb_power_dc"):
            return
        ac_text = self.cmb_power_ac.currentText()
        dc_text = self.cmb_power_dc.currentText()
        self._append_log(f"[전원 모드] 전원 사용 시: {ac_text}, 배터리 사용 시: {dc_text}")

    def _update_ip_widgets_state(self):
        window_state.update_ip_widgets_state(self)

    def _on_toggle_eth(self):
        self._update_ip_widgets_state()
        if self.chk_eth.isChecked():
            self._append_log("[IP 설정] 네트워크 어댑터 적용: 사용")
        else:
            self._append_log("[IP 설정] 네트워크 어댑터 적용: 해제")

    def _on_change_ip_mode(self):
        self._update_ip_widgets_state()
        if self.rb_ip_static.isChecked():
            self._append_log("[IP 설정] 모드 전환: 수동 IP 설정")
        else:
            self._append_log("[IP 설정] 모드 전환: 자동 IP 설정(자동으로 IP 주소 받기)")

    def _update_wifi_widgets_state(self):
        window_state.update_wifi_widgets_state(self)

    def _update_monitor_delete_days(self):
        window_actions.update_monitor_delete_days(self)

    def _on_toggle_monitor(self):
        self._update_monitor_widgets_state()
        if self.chk_monitor.isChecked():
            self._append_log("[화면 설정] 화면 꺼짐 스케줄 적용: 사용")
        else:
            self._append_log("[화면 설정] 화면 꺼짐 스케줄 적용: 해제")

    def _update_monitor_widgets_state(self):
        window_state.update_monitor_widgets_state(self)

    def _update_copy_widgets_state(self):
        window_state.update_copy_widgets_state(self)

    def _apply_defender_exclusion(self):
        window_actions.apply_defender_exclusion(self)

    def _select_all(self):
        for chk in self._all_task_checkboxes():
            chk.setChecked(True)
        self._refresh_dependent_widget_states()

    def _select_basic_all(self):
        for chk in self.basic_checks:
            chk.setChecked(True)

    def _clear_all(self):
        for chk in self._all_task_checkboxes():
            chk.setChecked(False)
        self._refresh_dependent_widget_states()

    def _save_ip_prefs_from_ui(self):
        save_ip_prefs_from_ui(self)

    def _load_ip_prefs_into_ui(self):
        load_ip_prefs_into_ui(self)

    def _save_ui_prefs_from_ui(self):
        save_ui_prefs_from_ui(self)

    def _load_ui_prefs_into_ui(self):
        load_ui_prefs_into_ui(self)

    def _refresh_monitor_status(self, sync_checkbox: bool = True):
        window_actions.refresh_monitor_status(self, sync_checkbox)

    def _on_delete_monitor_schedule(self):
        window_actions.delete_monitor_schedule(self)

    def _on_run(self):
        start_selected_tasks(self)

    def _build_task_selection(
        self,
        do_chromium: bool,
        do_chrome: bool,
        monitor_start: str,
        monitor_end: str,
        monitor_delete_at: str,
    ) -> core.TaskSelection:
        return build_task_selection(self, do_chromium, do_chrome, monitor_start, monitor_end, monitor_delete_at)

    def _finalize_after_run(self, need_reboot: bool):
        self.thread = None
        self.runner = None
        self._set_running_controls_state(False)
        self._append_log("작업이 완료되었습니다.")
        self._finish_progress()
        self._refresh_monitor_status(sync_checkbox=False)
        if not need_reboot:
            self._show_completion_summary()
        self._prompt_reboot(need_reboot)

    def _on_stop(self):
        if self.runner:
            self.runner.stop()
        self.btn_stop.setEnabled(False)
        self._set_current_task_ui("중지 요청됨")
        self._append_log("중지 요청됨. 현재 실행 중인 작업이 끝나면 중지됩니다.")

    def _reboot_now(self):
        window_actions.reboot_now(self)

    def _prompt_reboot(self, need_reboot: bool):
        window_actions.prompt_reboot(self, need_reboot)
