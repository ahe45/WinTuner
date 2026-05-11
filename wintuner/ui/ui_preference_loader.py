from wintuner.ui.wallpaper import WALLPAPER_FIT_OPTIONS


CHECKBOX_PREFS = (
    ("scale", "chk_scale"),
    ("volume", "chk_volume"),
    ("toasts", "chk_toasts"),
    ("power", "chk_power"),
    ("power_mode_enable", "chk_power_mode"),
    ("wallpaper", "chk_wallpaper"),
    ("icons", "chk_icons"),
    ("taskbar", "chk_taskbar"),
    ("taskbar_unpin", "chk_taskbar_unpin"),
    ("copy1files", "chk_copy1files"),
    ("copy2files", "chk_copy2files"),
    ("restart", "chk_restart"),
    ("eth", "chk_eth"),
    ("wifi_forget", "chk_wifi_forget"),
    ("wifi_profile", "chk_wifi_profile"),
    ("monitor_sched", "chk_monitor"),
    ("browser_enable", "chk_browser_enable"),
)


def load_ui_pref_values(window, checks: dict) -> None:
    _load_checkbox_prefs(window, checks)
    _load_browser_mode(window, checks)
    _load_copy_prefs(window, checks)
    _load_ip_mode(window, checks)
    _load_power_mode(window, checks)
    _load_wifi_prefs(window, checks)
    _load_wallpaper_prefs(window, checks)
    _load_monitor_prefs(window, checks)
    window._refresh_dependent_widget_states()


def _load_checkbox_prefs(window, checks: dict) -> None:
    for key, attr in CHECKBOX_PREFS:
        if key in checks:
            getattr(window, attr).setChecked(bool(checks[key]))


def _load_browser_mode(window, checks: dict) -> None:
    mode = checks.get("browser_mode")
    if isinstance(mode, str) and mode in ("iron", "chrome"):
        if mode == "iron":
            window.rb_browser_iron.setChecked(True)
        else:
            window.rb_browser_chrome.setChecked(True)
        return

    if checks.get("chromium"):
        window.rb_browser_iron.setChecked(True)
        window.chk_browser_enable.setChecked(True)
    elif checks.get("chrome"):
        window.rb_browser_chrome.setChecked(True)
        window.chk_browser_enable.setChecked(True)


def _load_copy_prefs(window, checks: dict) -> None:
    if "copy1files" not in checks and "copyfiles" in checks:
        window.chk_copy1files.setChecked(bool(checks.get("copyfiles")))

    copy1_dest = checks.get("copy1_dest", checks.get("copy_dest"))
    if isinstance(copy1_dest, str):
        window.ent_copy1_dest.setText(copy1_dest)

    copy2_dest = checks.get("copy2_dest")
    if isinstance(copy2_dest, str):
        window.ent_copy2_dest.setText(copy2_dest)


def _load_ip_mode(window, checks: dict) -> None:
    mode = checks.get("ip_mode")
    if isinstance(mode, str) and mode in ("static", "dhcp"):
        if mode == "static":
            window.rb_ip_static.setChecked(True)
        else:
            window.rb_ip_dhcp.setChecked(True)


def _load_power_mode(window, checks: dict) -> None:
    power_ac = checks.get("power_mode_ac")
    if isinstance(power_ac, str):
        idx = window.cmb_power_ac.findData(power_ac)
        if idx >= 0:
            window.cmb_power_ac.setCurrentIndex(idx)

    power_dc = checks.get("power_mode_dc")
    if isinstance(power_dc, str):
        idx = window.cmb_power_dc.findData(power_dc)
        if idx >= 0:
            window.cmb_power_dc.setCurrentIndex(idx)


def _load_wifi_prefs(window, checks: dict) -> None:
    wifi_ssid = checks.get("wifi_ssid")
    if isinstance(wifi_ssid, str):
        window.ent_wifi_ssid.setText(wifi_ssid)

    wifi_password = checks.get("wifi_password")
    if isinstance(wifi_password, str):
        window.ent_wifi_password.setText(wifi_password)


def _load_wallpaper_prefs(window, checks: dict) -> None:
    wallpaper_mode = checks.get("wallpaper_mode")
    if isinstance(wallpaper_mode, str) and wallpaper_mode in ("solid", "picture"):
        window._wallpaper_mode = wallpaper_mode

    wallpaper_color = checks.get("wallpaper_color")
    if isinstance(wallpaper_color, str) and wallpaper_color:
        window._wallpaper_color = wallpaper_color

    wallpaper_image = checks.get("wallpaper_image")
    if isinstance(wallpaper_image, str):
        window._wallpaper_image_path = wallpaper_image

    wallpaper_fit = checks.get("wallpaper_fit")
    valid_wallpaper_fits = {value for _label, value in WALLPAPER_FIT_OPTIONS}
    if isinstance(wallpaper_fit, str) and wallpaper_fit in valid_wallpaper_fits:
        window._wallpaper_fit = wallpaper_fit


def _load_monitor_prefs(window, checks: dict) -> None:
    monitor_start = checks.get("monitor_start", "")
    if isinstance(monitor_start, str) and ":" in monitor_start:
        hour, minute = monitor_start.split(":", 1)
        window.cmb_monitor_start_h.setCurrentText(f"{int(hour):02d}")
        window.cmb_monitor_start_m.setCurrentText(f"{int(minute):02d}")

    monitor_end = checks.get("monitor_end", "")
    if isinstance(monitor_end, str) and ":" in monitor_end:
        hour, minute = monitor_end.split(":", 1)
        window.cmb_monitor_end_h.setCurrentText(f"{int(hour):02d}")
        window.cmb_monitor_end_m.setCurrentText(f"{int(minute):02d}")

    monitor_delete_at = checks.get("monitor_delete_at", "")
    if not isinstance(monitor_delete_at, str):
        return

    date_part = monitor_delete_at.split(" ", 1)[0]
    if date_part.count("-") != 2:
        return

    year, month, day = date_part.split("-", 2)
    window.cmb_monitor_del_year.setCurrentText(year)
    window.cmb_monitor_del_month.setCurrentText(month)
    window._update_monitor_delete_days()
    window.cmb_monitor_del_day.setCurrentText(day)
