import threading
import traceback

from wintuner import core


def start_selected_tasks(window) -> None:
    if window.thread and window.thread.is_alive():
        return
    if window._selected_task_count() == 0:
        window._update_run_button_state()
        return

    window._clear_log()
    window._begin_progress()
    window._append_log("작업을 시작합니다..")
    window._set_running_controls_state(True)

    _save_preferences(window)

    need_reboot = window.chk_scale.isChecked()
    window.runner = core.TaskRunner(window._append_log, current_task_fn=window._set_current_task)
    selection = build_task_selection(window)

    def target() -> None:
        try:
            window.runner.run_selected(selection)
        except Exception as exc:
            window._append_log("치명적 오류: " + repr(exc))
            window._append_log(traceback.format_exc())
        finally:
            window.log_emitter.finished.emit(need_reboot)

    window.thread = threading.Thread(target=target, daemon=True)
    window.thread.start()


def build_task_selection(
    window,
    do_chromium: bool | None = None,
    do_chrome: bool | None = None,
    monitor_start: str | None = None,
    monitor_end: str | None = None,
    monitor_delete_at: str | None = None,
) -> core.TaskSelection:
    if do_chromium is None or do_chrome is None:
        do_chromium, do_chrome = window._current_browser_targets()
    if monitor_start is None:
        monitor_start = window._monitor_time_value(window.cmb_monitor_start_h, window.cmb_monitor_start_m)
    if monitor_end is None:
        monitor_end = window._monitor_time_value(window.cmb_monitor_end_h, window.cmb_monitor_end_m)
    if monitor_delete_at is None:
        monitor_delete_at = window._monitor_delete_at_value()

    return core.TaskSelection(
        do_scale=window.chk_scale.isChecked(),
        do_volume=window.chk_volume.isChecked(),
        do_toasts=window.chk_toasts.isChecked(),
        do_power=window.chk_power.isChecked(),
        do_power_mode=window.chk_power_mode.isChecked(),
        power_ac_mode=window._combo_data(window.cmb_power_ac, "performance"),
        power_dc_mode=window._combo_data(window.cmb_power_dc, "efficiency"),
        do_wallpaper=window.chk_wallpaper.isChecked(),
        wallpaper_mode=window._wallpaper_mode,
        wallpaper_color=window._wallpaper_color,
        wallpaper_image_path=window._wallpaper_image_path,
        wallpaper_fit=window._wallpaper_fit,
        do_icons=window.chk_icons.isChecked(),
        do_chromium_autofill=do_chromium,
        do_chrome_autofill=do_chrome,
        do_taskbar=window.chk_taskbar.isChecked(),
        do_taskbar_unpin=window.chk_taskbar_unpin.isChecked(),
        do_restart_explorer=window.chk_restart.isChecked(),
        do_monitor_sched=window.chk_monitor.isChecked(),
        monitor_start=monitor_start,
        monitor_end=monitor_end,
        monitor_delete_at=monitor_delete_at,
        do_eth=window.chk_eth.isChecked(),
        ip_mode="static" if window.rb_ip_static.isChecked() else "dhcp",
        adapter=window.cmb_adapter.currentText().strip(),
        ip=window.ip_ip.get(),
        mask_or_prefix=window.ip_mask.get(),
        gateway=window.ip_gw.get(),
        dns1=window.ip_dns1.get(),
        dns2=window.ip_dns2.get(),
        do_wifi_forget=window.chk_wifi_forget.isChecked(),
        do_wifi_profile=window.chk_wifi_profile.isChecked(),
        wifi_ssid=window.ent_wifi_ssid.text().strip(),
        wifi_password=window.ent_wifi_password.text(),
        do_copy1files=window.chk_copy1files.isChecked(),
        copy1_dest=window.ent_copy1_dest.text().strip(),
        do_copy2files=window.chk_copy2files.isChecked(),
        copy2_dest=window.ent_copy2_dest.text().strip(),
    )


def _save_preferences(window) -> None:
    try:
        window._save_ip_prefs_from_ui()
    except Exception:
        pass
    try:
        window._save_ui_prefs_from_ui()
    except Exception:
        pass
