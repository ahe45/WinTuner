def progress_task_checkboxes(window):
    return (
        window.chk_scale,
        window.chk_volume,
        window.chk_toasts,
        window.chk_power,
        window.chk_wallpaper,
        window.chk_icons,
        window.chk_taskbar,
        window.chk_taskbar_unpin,
        window.chk_restart,
        window.chk_power_mode,
        window.chk_copy1files,
        window.chk_copy2files,
        window.chk_eth,
        window.chk_wifi_forget,
        window.chk_wifi_profile,
        window.chk_browser_enable,
        window.chk_monitor,
    )


def all_task_checkboxes(window):
    return (
        window.chk_scale,
        window.chk_volume,
        window.chk_toasts,
        window.chk_power,
        window.chk_power_mode,
        window.chk_wallpaper,
        window.chk_icons,
        window.chk_taskbar,
        window.chk_taskbar_unpin,
        window.chk_copy1files,
        window.chk_copy2files,
        window.chk_restart,
        window.chk_eth,
        window.chk_wifi_forget,
        window.chk_wifi_profile,
        window.chk_monitor,
        window.chk_browser_enable,
    )


def selected_task_count(window) -> int:
    return sum(1 for checkbox in progress_task_checkboxes(window) if checkbox.isChecked())


def update_run_button_state(window) -> None:
    if not hasattr(window, "btn_run"):
        return
    is_running = bool(window.thread and window.thread.is_alive())
    window.btn_run.setEnabled((not is_running) and selected_task_count(window) > 0)


def run_locked_widgets(window):
    names = (
        "basic_box",
        "power_mode_box",
        "browser_box",
        "copy_box",
        "app_control_box",
        "monitor_box",
        "wub_box",
        "net_box",
        "wifi_box",
        "btn_select_all",
        "btn_clear_all",
        "btn_run",
        "btn_inline_log_detail",
    )
    return [getattr(window, name) for name in names if hasattr(window, name)]


def set_running_controls_state(window, running: bool) -> None:
    enabled = not running
    for widget in run_locked_widgets(window):
        widget.setEnabled(enabled)

    window.btn_stop.setEnabled(running)
    if running:
        window.btn_run.setEnabled(False)
        return

    refresh_dependent_widget_states(window)
    update_run_button_state(window)


def refresh_dependent_widget_states(window) -> None:
    update_ip_widgets_state(window)
    update_browser_widgets_state(window)
    update_copy_widgets_state(window)
    update_power_mode_widgets_state(window)
    window._update_wallpaper_widgets_state()
    update_wifi_widgets_state(window)
    update_monitor_widgets_state(window)


def set_widgets_enabled(enabled: bool, *widgets) -> None:
    for widget in widgets:
        widget.setEnabled(enabled)


def current_browser_targets(window) -> tuple[bool, bool]:
    browser_enabled = window.chk_browser_enable.isChecked()
    browser_mode = "iron" if window.rb_browser_iron.isChecked() else "chrome"
    return browser_enabled and browser_mode == "iron", browser_enabled and browser_mode == "chrome"


def monitor_time_value(hour_combo, minute_combo) -> str:
    hour = hour_combo.currentText()
    minute = minute_combo.currentText()
    if not (hour and minute):
        return ""
    return f"{hour}:{minute}"


def monitor_delete_at_value(window) -> str:
    year = window.cmb_monitor_del_year.currentText()
    month = window.cmb_monitor_del_month.currentText()
    day = window.cmb_monitor_del_day.currentText()
    if not (year and month and day):
        return ""
    return f"{year}-{month}-{day} 00:00"


def update_browser_widgets_state(window) -> None:
    enabled = window.chk_browser_enable.isChecked()
    set_widgets_enabled(enabled, window.rb_browser_iron, window.rb_browser_chrome)


def update_power_mode_widgets_state(window) -> None:
    enabled = window.chk_power_mode.isChecked()
    set_widgets_enabled(
        enabled,
        window.lbl_power_ac,
        window.lbl_power_dc,
        window.cmb_power_ac,
        window.cmb_power_dc,
    )


def update_ip_widgets_state(window) -> None:
    eth_on = window.chk_eth.isChecked()
    is_static = window.rb_ip_static.isChecked()
    rb_state = eth_on
    ip_state = eth_on and is_static

    set_widgets_enabled(rb_state, window.rb_ip_static, window.rb_ip_dhcp)
    set_widgets_enabled(eth_on, window.cmb_adapter, window.btn_adapter_refresh, window.lbl_adapter)
    set_widgets_enabled(
        ip_state,
        window.lbl_ip,
        window.lbl_mask,
        window.lbl_gw,
        window.lbl_dns1,
        window.lbl_dns2,
        window.ip_ip,
        window.ip_mask,
        window.ip_gw,
        window.ip_dns1,
        window.ip_dns2,
        window.btn_ip_plus,
        window.btn_ip_minus,
    )


def update_wifi_widgets_state(window) -> None:
    enabled = window.chk_wifi_profile.isChecked()
    set_widgets_enabled(
        enabled,
        window.lbl_wifi_ssid,
        window.lbl_wifi_password,
        window.ent_wifi_ssid,
        window.ent_wifi_password,
    )


def update_monitor_widgets_state(window) -> None:
    enabled = window.chk_monitor.isChecked()
    set_widgets_enabled(
        enabled,
        window.lbl_monitor_apply_time,
        window.lbl_monitor_start_h,
        window.lbl_monitor_start_m,
        window.lbl_monitor_end_h,
        window.lbl_monitor_end_m,
        window.lbl_monitor_delete,
        window.lbl_monitor_delete_y,
        window.lbl_monitor_delete_m,
        window.lbl_monitor_delete_d,
        window.cmb_monitor_start_h,
        window.cmb_monitor_start_m,
        window.cmb_monitor_end_h,
        window.cmb_monitor_end_m,
        window.cmb_monitor_del_year,
        window.cmb_monitor_del_month,
        window.cmb_monitor_del_day,
    )


def update_copy_widgets_state(window) -> None:
    copy1_enabled = window.chk_copy1files.isChecked()
    copy2_enabled = window.chk_copy2files.isChecked()
    set_widgets_enabled(copy1_enabled, window.ent_copy1_dest)
    set_widgets_enabled(copy2_enabled, window.ent_copy2_dest)
