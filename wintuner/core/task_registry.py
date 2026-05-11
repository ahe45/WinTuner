from collections.abc import Callable

from . import browser, files, network, power, tweaks, wifi


TaskFunc = Callable[..., object]


TASKS: dict[str, TaskFunc] = {
    "set_display_scale_100": tweaks.set_display_scale_100,
    "set_master_volume_zero": tweaks.set_master_volume_zero,
    "disable_global_toasts": tweaks.disable_global_toasts,
    "configure_power_settings": tweaks.configure_power_settings,
    "set_wallpaper_to_solid_black": tweaks.set_wallpaper_to_solid_black,
    "hide_desktop_icons": tweaks.hide_desktop_icons,
    "taskbar_tweaks": tweaks.taskbar_tweaks,
    "taskbar_unpin_all": tweaks.taskbar_unpin_all,
    "restart_explorer": tweaks.restart_explorer,
    "chromium_disable_autofill": browser.chromium_disable_autofill,
    "chrome_disable_autofill": browser.chrome_disable_autofill,
    "configure_static_ip": network.configure_static_ip,
    "configure_dhcp_ip": network.configure_dhcp_ip,
    "configure_power_mode": power.configure_power_mode,
    "delete_all_known_networks": wifi.delete_all_known_networks,
    "add_auto_connect_profile": wifi.add_auto_connect_profile,
    "copy_copy_folder_to": files.copy_copy_folder_to,
    "copy_copy1_folder_to": files.copy_copy1_folder_to,
    "copy_copy2_folder_to": files.copy_copy2_folder_to,
}
