from collections.abc import Callable
import os

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QColorDialog,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from wintuner.ui.widgets import PathComboBox, PositionedComboBox
from wintuner.ui.wallpaper_settings import (
    WALLPAPER_FIT_OPTIONS,
    WallpaperSettings,
    combo_data,
    normalize_ui_rgb,
    populate_wallpaper_fit_combo,
    qcolor_from_rgb,
    rgb_to_hex,
    wallpaper_fit_index,
)
from wintuner.ui.wallpaper_storage import store_wallpaper_image


def edit_wallpaper_settings(
    parent,
    settings: WallpaperSettings,
    store_image_fn: Callable[[str], str],
) -> WallpaperSettings | None:
    dialog = WallpaperSettingsDialog(parent, settings, store_image_fn)
    if dialog.exec() != QDialog.Accepted:
        return None
    return dialog.settings


class WallpaperSettingsDialog(QDialog):
    def __init__(self, parent, settings: WallpaperSettings, store_image_fn: Callable[[str], str]):
        super().__init__(parent)
        self._store_image_fn = store_image_fn
        self._settings = settings
        self._selected_picture_path = settings.image_path
        self._selected_solid_color = normalize_ui_rgb(settings.color)

        self.setWindowTitle("바탕화면 배경 설정")
        self.setFixedWidth(460)
        self._build_widgets()
        self._load_settings()
        self._connect_signals()
        self._update_swatch()
        self._update_visible()

    @property
    def settings(self) -> WallpaperSettings:
        return self._settings

    def _build_widgets(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        self.rb_solid = QRadioButton("단색", self)
        self.rb_picture = QRadioButton("사진", self)
        mode_row = QHBoxLayout()
        mode_row.addWidget(self.rb_solid)
        mode_row.addWidget(self.rb_picture)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)

        self.solid_panel = QWidget(self)
        self.solid_panel.setObjectName("WallpaperSolidPanel")
        solid_layout = QHBoxLayout(self.solid_panel)
        solid_layout.setContentsMargins(0, 0, 0, 0)
        solid_layout.setSpacing(8)
        solid_layout.addWidget(QLabel("컬러", self.solid_panel))
        self.swatch = QLabel(self.solid_panel)
        self.swatch.setFixedSize(26, 24)
        self.btn_pick_color = QPushButton("색상 선택", self.solid_panel)
        self.btn_pick_color.setObjectName("MiniButton")
        solid_layout.addWidget(self.swatch)
        solid_layout.addWidget(self.btn_pick_color)
        solid_layout.addStretch(1)
        layout.addWidget(self.solid_panel)

        self.picture_panel = QWidget(self)
        self.picture_panel.setObjectName("WallpaperPicturePanel")
        picture_layout = QVBoxLayout(self.picture_panel)
        picture_layout.setContentsMargins(0, 0, 0, 0)
        picture_layout.setSpacing(8)

        self.ent_picture = PathComboBox(self.picture_panel)
        self.ent_picture.set_placeholder_text("사진 파일 선택")
        self.ent_picture.setMinimumWidth(0)
        self.ent_picture.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        picture_layout.addWidget(self.ent_picture)

        fit_row = QHBoxLayout()
        fit_row.setContentsMargins(0, 0, 0, 0)
        fit_row.setSpacing(8)
        fit_row.addWidget(QLabel("표시 방식", self.picture_panel))
        self.cmb_fit = PositionedComboBox(self.picture_panel)
        populate_wallpaper_fit_combo(self.cmb_fit)
        self.cmb_fit.setFixedWidth(150)
        fit_row.addWidget(self.cmb_fit)
        fit_row.addStretch(1)
        picture_layout.addLayout(fit_row)
        layout.addWidget(self.picture_panel)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        self.btn_ok = QPushButton("확인", self)
        self.btn_cancel = QPushButton("취소", self)
        button_row.addWidget(self.btn_ok)
        button_row.addWidget(self.btn_cancel)
        layout.addLayout(button_row)

    def _load_settings(self) -> None:
        mode = self._settings.mode if self._settings.mode in ("solid", "picture") else "solid"
        self.rb_picture.setChecked(mode == "picture")
        self.rb_solid.setChecked(mode != "picture")
        self.ent_picture.setText(self._settings.image_path)
        self.cmb_fit.setCurrentIndex(wallpaper_fit_index(self.cmb_fit, self._settings.fit))

    def _connect_signals(self) -> None:
        self.btn_pick_color.clicked.connect(self._choose_color)
        self.rb_solid.toggled.connect(self._update_visible)
        self.rb_picture.toggled.connect(self._update_visible)
        self.ent_picture.clicked.connect(self._choose_picture)
        self.btn_ok.clicked.connect(self._accept_settings)
        self.btn_cancel.clicked.connect(self.reject)

    def _update_swatch(self) -> None:
        hex_color = rgb_to_hex(self._selected_solid_color)
        self.swatch.setStyleSheet(f"background-color: {hex_color}; border: 1px solid #AFC7DF; border-radius: 5px;")

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(
            qcolor_from_rgb(self._selected_solid_color),
            self,
            "바탕화면 색상 선택",
        )
        if not color.isValid():
            return
        self._selected_solid_color = f"{color.red()} {color.green()} {color.blue()}"
        self._update_swatch()
        self.rb_solid.setChecked(True)

    def _update_visible(self) -> None:
        self.solid_panel.setVisible(self.rb_solid.isChecked())
        self.picture_panel.setVisible(self.rb_picture.isChecked())
        QTimer.singleShot(0, self.adjustSize)

    def _choose_picture(self) -> None:
        start_dir = os.path.dirname(self._selected_picture_path) if self._selected_picture_path else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self,
            "바탕화면 사진 선택",
            start_dir,
            "이미지 파일 (*.jpg *.jpeg *.png *.bmp);;모든 파일 (*.*)",
        )
        if not path:
            return
        self._selected_picture_path = path
        self.ent_picture.setText(path)
        self.rb_picture.setChecked(True)

    def _accept_settings(self) -> None:
        picture_path = self.ent_picture.text().strip()
        if self.rb_picture.isChecked() and not picture_path:
            QMessageBox.warning(self, "바탕화면 배경 설정", "사진 파일을 선택하세요.")
            return

        if self.rb_picture.isChecked():
            try:
                stored_path = self._store_image_fn(picture_path)
            except Exception as exc:
                QMessageBox.warning(self, "바탕화면 배경 설정", f"사진 파일 저장 실패: {exc}")
                return
            self._settings = WallpaperSettings(
                mode="picture",
                color=self._settings.color,
                image_path=stored_path,
                fit=combo_data(self.cmb_fit, "fill"),
            )
        else:
            self._settings = WallpaperSettings(
                mode="solid",
                color=self._selected_solid_color,
                image_path=self._settings.image_path,
                fit=self._settings.fit,
            )

        self.accept()
