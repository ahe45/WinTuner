from dataclasses import dataclass


@dataclass(frozen=True)
class TaskSelection:
    do_scale: bool
    do_volume: bool
    do_toasts: bool
    do_power: bool
    do_power_mode: bool
    power_ac_mode: str
    power_dc_mode: str
    do_wallpaper: bool
    wallpaper_mode: str
    wallpaper_color: str
    wallpaper_image_path: str
    wallpaper_fit: str
    do_icons: bool
    do_chromium_autofill: bool
    do_chrome_autofill: bool
    do_taskbar: bool
    do_taskbar_unpin: bool
    do_restart_explorer: bool
    do_monitor_sched: bool
    monitor_start: str
    monitor_end: str
    monitor_delete_at: str
    do_eth: bool
    ip_mode: str
    adapter: str
    ip: str
    mask_or_prefix: str
    gateway: str
    dns1: str
    dns2: str
    do_wifi_forget: bool
    do_wifi_profile: bool
    wifi_ssid: str
    wifi_password: str
    do_copy1files: bool
    copy1_dest: str
    do_copy2files: bool
    copy2_dest: str

    @classmethod
    def from_legacy_args(cls, *args) -> "TaskSelection":
        return cls(*args)
