from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox

from wintuner.ui.widgets import PathComboBox


def create_copy_section(window) -> QGroupBox:
    copy_box = QGroupBox("파일 복사하기", window)
    window.copy_box = copy_box

    copy_layout = QGridLayout(copy_box)
    copy_layout.setHorizontalSpacing(8)
    copy_layout.setVerticalSpacing(window.SECTION_ITEM_SPACING)
    copy_layout.setColumnStretch(1, 1)

    window.chk_copy1files = QCheckBox("복사1", copy_box)
    window.chk_copy2files = QCheckBox("복사2", copy_box)
    window.chk_copy1files.setChecked(True)
    window.chk_copy2files.setChecked(True)
    window.chk_copy1files.stateChanged.connect(window._update_copy_widgets_state)
    window.chk_copy2files.stateChanged.connect(window._update_copy_widgets_state)

    window.ent_copy1_dest = PathComboBox(copy_box)
    window.ent_copy1_dest.set_placeholder_text("복사1 대상 폴더 선택")
    window.ent_copy1_dest.clicked.connect(lambda: window._choose_copy_dest(window.ent_copy1_dest))
    copy_layout.addWidget(window.chk_copy1files, 0, 0)
    copy_layout.addWidget(window.ent_copy1_dest, 0, 1)

    window.ent_copy2_dest = PathComboBox(copy_box)
    window.ent_copy2_dest.set_placeholder_text("복사2 대상 폴더 선택")
    window.ent_copy2_dest.clicked.connect(lambda: window._choose_copy_dest(window.ent_copy2_dest))
    copy_layout.addWidget(window.chk_copy2files, 1, 0)
    copy_layout.addWidget(window.ent_copy2_dest, 1, 1)
    return copy_box
