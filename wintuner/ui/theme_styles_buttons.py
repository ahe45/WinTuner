from wintuner.ui.theme_palette import ThemeColors
from wintuner.ui.theme_style_tokens import ThemeStyleTokens


def button_styles(colors: ThemeColors, tokens: ThemeStyleTokens) -> str:
    return f"""
    QPushButton {{
        background-color: {tokens.control};
        border: 1px solid {tokens.subtle_border};
        border-radius: 7px;
        padding: 5px 12px;
        min-height: 20px;
    }}

    QPushButton#MiniButton {{
        min-height: 24px;
        max-height: 24px;
        padding: 2px 8px;
        border-radius: 6px;
    }}

    QPushButton#ToggleButton {{
        min-width: 124px;
        font-weight: 600;
    }}

    QPushButton#ToggleButton:checked:enabled {{
        background-color: {colors.accent};
        border-color: {colors.accent};
        color: {colors.selection_text};
    }}

    QPushButton#ToggleButton:checked:enabled:hover {{
        background-color: {colors.accent_hover};
        border-color: {colors.accent_hover};
    }}

    QPushButton#ToggleButton:checked:enabled:pressed {{
        background-color: {colors.accent_pressed};
        border-color: {colors.accent_pressed};
    }}

    QPushButton#StepPlusButton, QPushButton#StepMinusButton {{
        min-width: 42px;
        max-width: 42px;
        min-height: 26px;
        max-height: 26px;
        padding: 0px;
        border-radius: 6px;
        font-weight: 600;
    }}

    QPushButton#StepPlusButton:enabled {{
        color: #0E5A2A;
        background-color: #E7F6EC;
        border-color: #70B985;
    }}

    QPushButton#StepPlusButton:enabled:hover {{
        background-color: #D7F0DF;
        border-color: #4FA267;
    }}

    QPushButton#StepPlusButton:enabled:pressed {{
        color: #08451E;
        background-color: #C8E8D2;
        border-color: #3F8D55;
    }}

    QPushButton#StepMinusButton:enabled {{
        color: #8A2C1D;
        background-color: #FCEBE7;
        border-color: #D79585;
    }}

    QPushButton#StepMinusButton:enabled:hover {{
        background-color: #F8DDD6;
        border-color: #C97866;
    }}

    QPushButton#StepMinusButton:enabled:pressed {{
        color: #6E2116;
        background-color: #F1CCC3;
        border-color: #B96050;
    }}

    QPushButton:hover {{
        background-color: {tokens.control_hover};
        border-color: {tokens.subtle_border};
    }}

    QPushButton:pressed {{
        background-color: {tokens.control_pressed};
        border-color: {tokens.subtle_border};
        color: {colors.text_muted};
        padding-top: 6px;
        padding-bottom: 4px;
    }}

    QPushButton:focus {{
        border-color: {colors.accent};
        background-color: {tokens.focus_ring};
    }}

    QPushButton:disabled {{
        color: {colors.disabled};
        background-color: {tokens.control_disabled};
        border-color: rgba(80, 130, 180, 18);
    }}

    QPushButton#AccentButton:enabled {{
        background-color: {colors.accent};
        border-color: {colors.accent};
        color: {colors.selection_text};
        font-weight: 600;
    }}

    QPushButton#AccentButton:enabled:hover {{
        background-color: {colors.accent_hover};
        border-color: {colors.accent_hover};
    }}

    QPushButton#AccentButton:enabled:pressed {{
        background-color: {colors.accent_pressed};
        border-color: {colors.accent_pressed};
    }}

    QPushButton#RefreshButton, QPushButton#IconButton {{
        min-width: 34px;
        max-width: 34px;
        min-height: 30px;
        max-height: 30px;
        padding: 0px;
        border-radius: 7px;
    }}

    QPushButton#WallpaperSettingsButton {{
        min-width: 34px;
        max-width: 34px;
        min-height: 34px;
        max-height: 34px;
        padding: 0px;
        border-radius: 8px;
        background-color: rgba(247, 251, 255, 230);
        border: 1px solid {tokens.subtle_border};
    }}

    QPushButton#WallpaperSettingsButton:hover {{
        background-color: {tokens.control_hover};
        border-color: {tokens.strong_border};
    }}

    QPushButton#WallpaperSettingsButton:pressed {{
        background-color: {tokens.control_pressed};
        border-color: {tokens.strong_border};
        padding: 0px;
    }}

    QPushButton#InlineLogButton {{
        min-width: 26px;
        max-width: 26px;
        min-height: 24px;
        max-height: 24px;
        padding: 0px;
        border-radius: 6px;
        background-color: rgba(247, 251, 255, 230);
    }}

    QProgressBar {{
        background-color: {tokens.control};
        border: 1px solid {tokens.subtle_border};
        border-radius: 7px;
        color: {tokens.label_text};
        min-height: 22px;
        max-height: 22px;
        text-align: center;
    }}

    QProgressBar::chunk {{
        background-color: {colors.accent};
        border-radius: 6px;
        margin: 1px;
    }}
    """
