def collect_ui_prefs(window, existing: dict | None = None) -> dict:
    checks = dict(existing or {})
    checks.update(
        {
            "scale": window.chk_scale.isChecked(),
            "volume": window.chk_volume.isChecked(),
            "toasts": window.chk_toasts.isChecked(),
            "power": window.chk_power.isChecked(),
            "power_mode_enable": window.chk_power_mode.isChecked(),
            "wallpaper": window.chk_wallpaper.isChecked(),
            "wallpaper_mode": window._wallpaper_mode,
            "wallpaper_color": window._wallpaper_color,
            "wallpaper_image": window._wallpaper_image_path,
            "wallpaper_fit": window._wallpaper_fit,
            "icons": window.chk_icons.isChecked(),
            "taskbar": window.chk_taskbar.isChecked(),
            "taskbar_unpin": window.chk_taskbar_unpin.isChecked(),
            "copy1files": window.chk_copy1files.isChecked(),
            "copy2files": window.chk_copy2files.isChecked(),
            "restart": window.chk_restart.isChecked(),
            "eth": window.chk_eth.isChecked(),
            "wifi_forget": window.chk_wifi_forget.isChecked(),
            "wifi_profile": window.chk_wifi_profile.isChecked(),
            "wifi_ssid": window.ent_wifi_ssid.text().strip(),
            "wifi_password": window.ent_wifi_password.text(),
            "monitor_sched": window.chk_monitor.isChecked(),
            "browser_enable": window.chk_browser_enable.isChecked(),
        }
    )
    checks.pop("wifi_hidden", None)

    if window.rb_browser_iron.isChecked():
        checks["browser_mode"] = "iron"
    elif window.rb_browser_chrome.isChecked():
        checks["browser_mode"] = "chrome"

    checks["chromium"] = checks.get("browser_enable") and checks.get("browser_mode") == "iron"
    checks["chrome"] = checks.get("browser_enable") and checks.get("browser_mode") == "chrome"
    checks["copy1_dest"] = window.ent_copy1_dest.text().strip()
    checks["copy2_dest"] = window.ent_copy2_dest.text().strip()

    checks["ip_mode"] = "static" if window.rb_ip_static.isChecked() else "dhcp"
    checks["power_mode_ac"] = window._combo_data(window.cmb_power_ac, "performance")
    checks["power_mode_dc"] = window._combo_data(window.cmb_power_dc, "efficiency")

    checks["monitor_start"] = window._monitor_time_value(window.cmb_monitor_start_h, window.cmb_monitor_start_m)
    checks["monitor_end"] = window._monitor_time_value(window.cmb_monitor_end_h, window.cmb_monitor_end_m)
    checks["monitor_delete_at"] = window._monitor_delete_at_value()
    return checks
