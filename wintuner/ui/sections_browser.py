from PySide6.QtWidgets import QCheckBox, QGroupBox, QHBoxLayout, QRadioButton, QVBoxLayout


def create_browser_section(window) -> QGroupBox:
    browser_box = QGroupBox("브라우저 설정", window)
    window.browser_box = browser_box

    browser_layout = QVBoxLayout(browser_box)
    browser_layout.setSpacing(window.SECTION_ITEM_SPACING)
    window.chk_browser_enable = QCheckBox("브라우저 설정 적용", browser_box)
    window.chk_browser_enable.setChecked(True)
    window.chk_browser_enable.stateChanged.connect(window._on_toggle_browser_enable)
    browser_layout.addWidget(window.chk_browser_enable)

    browser_row = QHBoxLayout()
    window.rb_browser_iron = QRadioButton("Iron (Chromium)", browser_box)
    window.rb_browser_iron.setToolTip(
        "Iron 종료 후 적용하세요. Preferences를 덮어쓰고 Default\\Extensions를 전체 교체합니다. "
        "기존 바탕화면 Iron 바로가기를 정리하고 온라인 논술채점 시스템 바로가기를 만듭니다. 이 바로가기로 실행하면 "
        "확장을 로드하고 http://192.168.0.251에 키오스크 모드로 접속합니다."
    )
    window.rb_browser_chrome = QRadioButton("Chrome", browser_box)
    window.rb_browser_iron.setChecked(True)
    window.rb_browser_iron.toggled.connect(window._on_change_browser_mode)
    window.rb_browser_chrome.toggled.connect(window._on_change_browser_mode)
    browser_row.addWidget(window.rb_browser_iron)
    browser_row.addWidget(window.rb_browser_chrome)
    browser_layout.addLayout(browser_row)
    return browser_box
