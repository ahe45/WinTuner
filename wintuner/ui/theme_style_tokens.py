from dataclasses import dataclass
from pathlib import Path

from wintuner.ui.theme_palette import ThemeColors


@dataclass(frozen=True)
class ThemeStyleTokens:
    focus_ring: str
    check_icon: str
    radio_checked_icon: str
    radio_unchecked_icon: str
    radio_disabled_icon: str
    spin_up_icon: str
    spin_down_icon: str
    folder_icon: str
    root_bg: str
    pane: str
    control: str
    control_hover: str
    control_pressed: str
    control_disabled: str
    label_text: str
    subtle_border: str
    strong_border: str
    divider: str


def make_style_tokens(colors: ThemeColors) -> ThemeStyleTokens:
    return ThemeStyleTokens(
        focus_ring=_rgba(colors.accent, 44),
        check_icon=_asset_url("check_light.svg"),
        radio_checked_icon=_asset_url("radio_checked_light.svg"),
        radio_unchecked_icon=_asset_url("radio_unchecked_light.svg"),
        radio_disabled_icon=_asset_url("radio_disabled_light.svg"),
        spin_up_icon=_asset_url("chevron_up_light.svg"),
        spin_down_icon=_asset_url("chevron_down_light.svg"),
        folder_icon=_asset_url("folder_light.svg"),
        root_bg="rgba(238, 247, 255, 224)",
        pane="rgba(249, 252, 255, 214)",
        control="rgba(247, 251, 255, 218)",
        control_hover="rgba(232, 244, 255, 226)",
        control_pressed="rgba(219, 235, 250, 210)",
        control_disabled="rgba(240, 247, 253, 220)",
        label_text="#000000",
        subtle_border="rgba(80, 130, 180, 70)",
        strong_border="rgba(72, 112, 154, 118)",
        divider="rgba(80, 130, 180, 28)",
    )


def _rgba(hex_color: str, alpha: int) -> str:
    hex_value = hex_color.lstrip("#")
    if len(hex_value) != 6:
        return f"rgba(0, 103, 192, {alpha})"
    red = int(hex_value[0:2], 16)
    green = int(hex_value[2:4], 16)
    blue = int(hex_value[4:6], 16)
    return f"rgba({red}, {green}, {blue}, {alpha})"


def _asset_url(filename: str) -> str:
    return str((Path(__file__).resolve().parent / "assets" / filename)).replace("\\", "/")
