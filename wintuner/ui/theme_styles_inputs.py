from wintuner.ui.theme_palette import ThemeColors
from wintuner.ui.theme_style_tokens import ThemeStyleTokens


def input_styles(colors: ThemeColors, tokens: ThemeStyleTokens) -> str:
    return f"""
    QLineEdit, QSpinBox, QComboBox, QTextEdit, QPlainTextEdit, QListWidget, QTableWidget {{
        background-color: {tokens.control};
        border: 1px solid {tokens.subtle_border};
        border-radius: 7px;
        border-bottom: 1px solid {tokens.strong_border};
        color: {colors.text};
        padding: 4px 6px;
    }}

    QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled,
    QTextEdit:disabled, QPlainTextEdit:disabled, QListWidget:disabled, QTableWidget:disabled {{
        color: {colors.disabled};
        background-color: {tokens.control_disabled};
        border-color: rgba(80, 130, 180, 56);
    }}

    QLineEdit:read-only {{
        color: {colors.text_muted};
        background-color: rgba(244, 250, 255, 170);
    }}

    QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus,
    QListWidget:focus, QTableWidget:focus {{
        background-color: rgba(232, 244, 255, 170);
        border: 1px solid {tokens.subtle_border};
        border-bottom: 2px solid {colors.accent};
    }}

    QComboBox {{
        padding-right: 22px;
        combobox-popup: 0;
    }}

    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 18px;
        border: none;
        background: transparent;
        margin: 1px 3px 1px 0px;
    }}

    QComboBox::drop-down:hover, QComboBox::drop-down:pressed {{
        border: none;
        background: transparent;
    }}

    QComboBox::down-arrow {{
        image: url("{tokens.spin_down_icon}");
        width: 8px;
        height: 8px;
    }}

    QComboBox#TimeCombo {{
        color: {colors.text};
        padding-left: 0px;
        padding-right: 10px;
    }}

    QComboBox#TimeCombo::drop-down {{
        width: 10px;
        margin: 1px 1px 1px 0px;
    }}

    QComboBox#TimeCombo::down-arrow {{
        width: 6px;
        height: 6px;
    }}

    QComboBox#TimeCombo QLineEdit:read-only {{
        color: {colors.text};
        background: transparent;
        border: none;
        padding: 0px;
    }}

    QComboBox#PathCombo QLineEdit:read-only {{
        color: {colors.text};
        background: transparent;
        border: none;
        padding: 0px;
    }}

    QComboBox#PathCombo {{
        padding-right: 30px;
    }}

    QComboBox#PathCombo::drop-down {{
        width: 26px;
        margin: 1px 3px 1px 0px;
    }}

    QComboBox#PathCombo::down-arrow {{
        image: url("{tokens.folder_icon}");
        width: 16px;
        height: 16px;
    }}

    QLineEdit#IPSegment {{
        padding: 2px 2px;
        border-radius: 6px;
    }}

    QSpinBox {{
        padding-right: 23px;
    }}

    QSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 19px;
        margin: 1px 1px 0px 0px;
        border-left: 1px solid rgba(80, 130, 180, 30);
        border-top-right-radius: 6px;
        background-color: rgba(236, 247, 255, 118);
    }}

    QSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 19px;
        margin: 0px 1px 1px 0px;
        border-left: 1px solid rgba(80, 130, 180, 30);
        border-bottom-right-radius: 6px;
        background-color: rgba(236, 247, 255, 118);
    }}

    QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
        background-color: {tokens.control_hover};
    }}

    QSpinBox::up-arrow {{
        image: url("{tokens.spin_up_icon}");
        width: 8px;
        height: 8px;
    }}

    QSpinBox::down-arrow {{
        image: url("{tokens.spin_down_icon}");
        width: 8px;
        height: 8px;
    }}

    QComboBox QAbstractItemView {{
        background-color: rgba(248, 252, 255, 244);
        border: 1px solid {tokens.subtle_border};
        border-radius: 7px;
        color: {colors.text};
        selection-background-color: {colors.accent};
        selection-color: {colors.selection_text};
        outline: 0;
    }}

    QComboBox QAbstractItemView QScrollBar::add-line,
    QComboBox QAbstractItemView QScrollBar::sub-line {{
        width: 0px;
        height: 0px;
        border: none;
        background: transparent;
    }}

    QComboBox QAbstractItemView QScrollBar::add-page,
    QComboBox QAbstractItemView QScrollBar::sub-page {{
        background: transparent;
    }}

    QComboBox QAbstractItemView::item {{
        color: {colors.text};
        min-height: 28px;
        padding: 0px 6px;
    }}

    QComboBox QAbstractItemView::item:hover,
    QComboBox QAbstractItemView::item:selected {{
        color: {colors.selection_text};
        background-color: {colors.accent};
        min-height: 28px;
        padding: 0px 6px;
    }}
    """
