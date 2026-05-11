from wintuner.ui.theme_palette import ThemeColors
from wintuner.ui.theme_style_tokens import ThemeStyleTokens


def foundation_styles(colors: ThemeColors, tokens: ThemeStyleTokens) -> str:
    return f"""
    QWidget#WinTunerRoot, QMainWindow#WinTunerRoot {{
        background-color: {tokens.root_bg};
    }}

    QWidget {{
        color: {colors.text};
        selection-background-color: {colors.accent};
        selection-color: {colors.selection_text};
        font-family: "Segoe UI", "Malgun Gothic";
        font-size: 9pt;
    }}

    QDialog, QMessageBox, QFileDialog {{
        background-color: {colors.window};
        color: {tokens.label_text};
    }}

    QGroupBox {{
        background-color: {tokens.pane};
        border: 1px solid {tokens.subtle_border};
        border-radius: 7px;
        margin-top: 17px;
        padding: 13px 10px 10px 10px;
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 10px;
        top: 0px;
        padding: 1px 9px 0px 9px;
        color: {colors.text};
        background-color: {tokens.pane};
        border: 1px solid {tokens.subtle_border};
        border-bottom: 1px solid {tokens.pane};
        border-top-left-radius: 5px;
        border-top-right-radius: 5px;
        font-weight: 600;
    }}

    QGroupBox::title:disabled {{
        color: {colors.disabled};
    }}

    QGroupBox#WubBox {{
        margin-top: 17px;
        padding: 2px;
    }}

    QGroupBox#WubBox::title {{
        left: 10px;
        padding: 1px 9px 0px 9px;
    }}

    QFrame#VerticalSectionDivider {{
        background-color: {tokens.divider};
        border: none;
        min-width: 1px;
        max-width: 1px;
    }}

    QWidget#FooterBar {{
        background-color: {tokens.pane};
        border: 1px solid {tokens.subtle_border};
        border-radius: 7px;
    }}

    QLabel, QCheckBox, QRadioButton {{
        background: transparent;
    }}

    QLabel:enabled {{
        color: {tokens.label_text};
    }}

    QCheckBox:enabled, QRadioButton:enabled {{
        color: {colors.text};
    }}

    QLabel#StatusLabel:enabled {{
        color: {tokens.label_text};
        font-weight: 500;
    }}

    QLabel:disabled, QLabel#StatusLabel:disabled,
    QCheckBox:disabled, QRadioButton:disabled {{
        color: {colors.disabled};
    }}

    QCheckBox, QRadioButton {{
        spacing: 8px;
        min-height: 23px;
    }}

    QRadioButton::indicator {{
        width: 18px;
        height: 18px;
        border: none;
        background: transparent;
        image: url("{tokens.radio_unchecked_icon}");
    }}

    QRadioButton::indicator:hover {{
        image: url("{tokens.radio_unchecked_icon}");
    }}

    QRadioButton::indicator:checked {{
        border: none;
        background: transparent;
        image: url("{tokens.radio_checked_icon}");
    }}

    QRadioButton::indicator:disabled {{
        image: url("{tokens.radio_disabled_icon}");
    }}

    QRadioButton::indicator:checked:disabled {{
        image: url("{tokens.radio_checked_icon}");
    }}

    QCheckBox::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 5px;
        border: 1px solid #7FA0BF;
        background-color: #F7FBFF;
    }}

    QCheckBox::indicator:hover {{
        background-color: rgba(80, 130, 180, 24);
        border-color: #6E91B2;
    }}

    QCheckBox::indicator:checked {{
        background-color: {colors.accent};
        border: 1px solid {colors.accent};
        image: url("{tokens.check_icon}");
    }}

    QCheckBox::indicator:checked:disabled {{
        background-color: {colors.accent};
        border-color: {colors.accent};
        image: url("{tokens.check_icon}");
    }}

    QCheckBox::indicator:disabled {{
        border-color: #AFC5DA;
        background-color: #F3F8FD;
    }}
    """
