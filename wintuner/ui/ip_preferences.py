from wintuner import core


def save_ip_prefs_from_ui(window) -> None:
    core.save_ip_prefs(
        window.cmb_adapter.currentText().strip(),
        window.ip_ip.get(),
        window.ip_mask.get(),
        window.ip_gw.get(),
        window.ip_dns1.get(),
        window.ip_dns2.get(),
    )


def load_ip_prefs_into_ui(window) -> None:
    prefs = core.load_ip_prefs()
    if not prefs:
        return

    saved_adapter = prefs.get("adapter") or ""
    if saved_adapter:
        idx = window.cmb_adapter.findText(saved_adapter)
        if idx >= 0:
            window.cmb_adapter.setCurrentIndex(idx)

    for widget, key in (
        (window.ip_ip, "ip"),
        (window.ip_mask, "mask"),
        (window.ip_gw, "gateway"),
        (window.ip_dns1, "dns1"),
        (window.ip_dns2, "dns2"),
    ):
        value = prefs.get(key) or ""
        if value:
            widget.set(value)
