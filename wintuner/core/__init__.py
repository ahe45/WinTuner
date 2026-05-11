from wintuner.core.admin import _is_windows_admin, _should_elevate, ensure_admin_or_relaunch
from wintuner.core.browser import chrome_disable_autofill, chromium_disable_autofill
from wintuner.core.browser import get_chrome_default_dir, get_chromium_default_dir
from wintuner.core.commands import run
from wintuner.core.defender import ensure_defender_exclusions
from wintuner.core.files import copy_copy1_folder_to, copy_copy2_folder_to, copy_copy_folder_to, copy_named_folder_to
from wintuner.core.monitor import (
    create_monitor_tasks,
    delete_monitor_tasks,
    is_monitor_tasks_enabled,
    schedule_monitor_tasks_auto_delete,
)
from wintuner.core.network import _prefix_to_mask, configure_dhcp_ip, configure_static_ip, enumerate_net_adapters
from wintuner.core.power import configure_power_mode
from wintuner.core.paths import app_base_dir, get_app_dir, is_frozen, resource_path, run_wub_exe
from wintuner.core.registry import set_reg_dword as _set_reg_dword
from wintuner.core.runner import TaskRunner
from wintuner.core.settings import load_ip_prefs, load_ui_prefs, save_ip_prefs, save_ui_prefs
from wintuner.core.task_selection import TaskSelection
from wintuner.core.tweaks import (
    configure_power_settings,
    disable_global_toasts,
    hide_desktop_icons,
    configure_wallpaper,
    restart_explorer,
    set_display_scale_100,
    set_master_volume_zero,
    set_wallpaper_to_solid_black,
    taskbar_hide_search_news_widgets_taskview_enforced,
    taskbar_tweaks,
    taskbar_unpin_all,
)
from wintuner.core.wifi import add_auto_connect_profile, delete_all_known_networks

_app_base_dir = app_base_dir
