from wintuner import core
from wintuner.ui.ui_preference_loader import load_ui_pref_values
from wintuner.ui.ui_preference_saver import collect_ui_prefs


def save_ui_prefs_from_ui(window) -> None:
    checks = collect_ui_prefs(window, core.load_ui_prefs() or {})
    core.save_ui_prefs(checks)


def load_ui_prefs_into_ui(window) -> None:
    checks = core.load_ui_prefs()
    if checks:
        load_ui_pref_values(window, checks)
