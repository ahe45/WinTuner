from wintuner.ui.theme_palette import ThemeColors
from wintuner.ui.theme_style_tokens import ThemeStyleTokens


def log_and_scroll_styles(colors: ThemeColors, tokens: ThemeStyleTokens) -> str:
    return f"""
    QTextEdit, QPlainTextEdit {{
        background-color: {tokens.control};
        color: {colors.text};
        font-family: "Cascadia Mono", "Consolas", "Malgun Gothic";
    }}

    QPlainTextEdit#LogText {{
        background-color: rgba(247, 251, 255, 236);
        color: #1F3348;
        font-size: 9pt;
        font-weight: 500;
    }}

    QPlainTextEdit#InlineLogText {{
        background-color: rgba(247, 251, 255, 236);
        color: #1F3348;
        font-size: 8pt;
        font-weight: 500;
        padding: 3px 38px 3px 6px;
        border-radius: 7px;
    }}

    QFrame {{
        color: {colors.border};
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 11px;
        margin: 1px;
    }}

    QScrollBar::handle:vertical {{
        background-color: {colors.border_strong};
        min-height: 28px;
        border-radius: 5px;
    }}

    QScrollBar::handle:vertical:hover {{
        background-color: {colors.text_muted};
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 11px;
        margin: 1px;
    }}

    QScrollBar::handle:horizontal {{
        background-color: {colors.border_strong};
        min-width: 28px;
        border-radius: 5px;
    }}

    QScrollBar::handle:horizontal:hover {{
        background-color: {colors.text_muted};
    }}

    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0;
        height: 0;
    }}
    """
