from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QCheckBox, QGroupBox, QHBoxLayout, QPushButton, QVBoxLayout

from wintuner import core


def create_basic_section(window) -> QGroupBox:
    basic_box = QGroupBox("윈도우 기본 설정", window)
    window.basic_box = basic_box
    basic_box.setMinimumHeight(347)

    basic_layout = QVBoxLayout(basic_box)
    basic_layout.setSpacing(window.SECTION_ITEM_SPACING)

    window.chk_scale = QCheckBox("디스플레이 배율 100% (재부팅 필수)", basic_box)
    window.chk_volume = QCheckBox("마스터 볼륨 0 (음소거)", basic_box)
    window.chk_toasts = QCheckBox("전체 알림 끄기", basic_box)
    window.chk_power = QCheckBox("화면 자동 꺼짐 / 덮개 동작 끄기", basic_box)
    window.chk_wallpaper = QCheckBox("바탕화면 배경 설정", basic_box)
    window.chk_wallpaper.stateChanged.connect(window._update_wallpaper_widgets_state)

    window.btn_wallpaper_settings = QPushButton(basic_box)
    window.btn_wallpaper_settings.setObjectName("WallpaperSettingsButton")
    window.btn_wallpaper_settings.setToolTip("바탕화면 배경 추가 설정")
    window.btn_wallpaper_settings.setAccessibleName("바탕화면 배경 추가 설정")
    window.btn_wallpaper_settings.setIcon(QIcon(core.resource_path("wintuner/ui/assets/gear_light.svg")))
    window.btn_wallpaper_settings.setIconSize(QSize(18, 18))
    window.btn_wallpaper_settings.clicked.connect(window._show_wallpaper_settings_dialog)

    window.chk_icons = QCheckBox("바탕화면 기본 아이콘 숨김, 폴더 및 파일 삭제", basic_box)
    window.chk_taskbar = QCheckBox("작업표시줄 검색 / 뉴스(위젯) / 작업 보기 숨김", basic_box)
    window.chk_taskbar_unpin = QCheckBox("작업표시줄 바로가기 전부 삭제", basic_box)
    window.chk_restart = QCheckBox("윈도우 탐색기(Explorer) 재시작", basic_box)
    window.basic_checks = (
        window.chk_scale,
        window.chk_volume,
        window.chk_toasts,
        window.chk_power,
        window.chk_wallpaper,
        window.chk_icons,
        window.chk_taskbar,
        window.chk_taskbar_unpin,
        window.chk_restart,
    )
    for checkbox in window.basic_checks:
        checkbox.setChecked(True)

    first_basic_row = QHBoxLayout()
    first_basic_row.setContentsMargins(0, 0, 0, 0)
    window.btn_basic_select_all = QPushButton("전체 선택", basic_box)
    window.btn_basic_select_all.setObjectName("MiniButton")
    window.btn_basic_select_all.clicked.connect(window._select_basic_all)
    first_basic_row.addWidget(window.chk_scale)
    first_basic_row.addStretch(1)
    first_basic_row.addWidget(window.btn_basic_select_all)
    basic_layout.addLayout(first_basic_row)

    for checkbox in window.basic_checks[1:]:
        if checkbox is window.chk_wallpaper:
            wallpaper_row = QHBoxLayout()
            wallpaper_row.setContentsMargins(0, 0, 0, 0)
            wallpaper_row.addWidget(window.chk_wallpaper)
            wallpaper_row.addStretch(1)
            wallpaper_row.addWidget(window.btn_wallpaper_settings)
            basic_layout.addLayout(wallpaper_row)
        else:
            basic_layout.addWidget(checkbox)

    return basic_box
