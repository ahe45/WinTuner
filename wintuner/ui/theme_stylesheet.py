from wintuner.ui.theme_palette import ThemeColors
from wintuner.ui.theme_style_tokens import make_style_tokens
from wintuner.ui.theme_styles_buttons import button_styles
from wintuner.ui.theme_styles_foundation import foundation_styles
from wintuner.ui.theme_styles_inputs import input_styles
from wintuner.ui.theme_styles_logs import log_and_scroll_styles


def make_stylesheet(colors: ThemeColors) -> str:
    tokens = make_style_tokens(colors)
    return "\n".join(
        (
            foundation_styles(colors, tokens),
            button_styles(colors, tokens),
            input_styles(colors, tokens),
            log_and_scroll_styles(colors, tokens),
        )
    )
