from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from wintuner.ui.sections import (
    create_basic_section,
    create_browser_section,
    create_copy_section,
    create_footer,
    create_monitor_section,
    create_network_section,
    create_power_mode_section,
    create_progress_section,
    create_wifi_section,
    create_wub_section,
)


NETWORK_BOX_HEIGHT = 333
INLINE_LOG_PANEL_HEIGHT = 103
PROGRESS_BOX_HEIGHT = 213


def build_widgets(window) -> None:
    central = QWidget(window)
    window.setCentralWidget(central)

    root = QVBoxLayout(central)
    root.setContentsMargins(12, 12, 12, 12)
    root.setSpacing(10)
    top_row = QHBoxLayout()
    top_row.setSpacing(12)
    root.addLayout(top_row)

    window.first_col_panel = QWidget(window)
    window.second_col_panel = QWidget(window)
    window.third_col_panel = QWidget(window)

    left_col = QVBoxLayout(window.first_col_panel)
    right_col = QVBoxLayout(window.second_col_panel)
    third_col = QVBoxLayout(window.third_col_panel)
    left_col.setContentsMargins(0, 0, 0, 0)
    right_col.setContentsMargins(0, 0, 0, 0)
    third_col.setContentsMargins(0, 0, 0, 0)
    left_col.setSpacing(10)
    right_col.setSpacing(10)
    third_col.setSpacing(10)
    top_row.addWidget(window.first_col_panel, 4)
    top_row.addWidget(window.second_col_panel, 4)
    top_row.addWidget(window.third_col_panel, 5)

    wub_box = create_wub_section(window)

    basic_box = create_basic_section(window)
    left_col.addWidget(basic_box)

    power_mode_box = create_power_mode_section(window)
    left_col.addWidget(power_mode_box)

    browser_box = create_browser_section(window)

    copy_box = create_copy_section(window)
    left_col.addWidget(copy_box)

    left_col.addStretch(1)

    monitor_box = create_monitor_section(window)
    third_col.addWidget(monitor_box)
    third_col.addWidget(wub_box)
    net_box = create_network_section(window, NETWORK_BOX_HEIGHT)
    wifi_box = create_wifi_section(window)

    right_col.addWidget(net_box)
    right_col.addWidget(wifi_box)
    right_col.addWidget(browser_box)

    progress_box = create_progress_section(window, PROGRESS_BOX_HEIGHT, INLINE_LOG_PANEL_HEIGHT)
    third_col.addWidget(progress_box)

    footer = create_footer(window)
    root.addStretch(1)
    root.addWidget(footer)
