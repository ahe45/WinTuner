import calendar
import os
import subprocess
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox

from wintuner import core
from wintuner.ui.wallpaper import WallpaperSettings, edit_wallpaper_settings, store_wallpaper_image


def refresh_adapters(window) -> None:
    names = core.enumerate_net_adapters()
    if not names:
        names = ["Ethernet", "Wi-Fi"]
    window.cmb_adapter.clear()
    window.cmb_adapter.addItems(names)
    prefer = next(
        (name for name in names if name.lower().startswith(("ethernet", "이더넷")) or name.lower().startswith(("wi-fi", "wifi"))),
        names[0],
    )
    idx = window.cmb_adapter.findText(prefer)
    if idx >= 0:
        window.cmb_adapter.setCurrentIndex(idx)


def populate_power_mode_combo(combo, default_mode: str) -> None:
    combo.addItem("균형", "balanced")
    combo.addItem("고성능", "performance")
    combo.addItem("절약", "efficiency")
    idx = combo.findData(default_mode)
    if idx >= 0:
        combo.setCurrentIndex(idx)


def combo_data(combo, fallback: str = "") -> str:
    data = combo.currentData()
    return data if isinstance(data, str) and data else fallback


def wallpaper_mode_label(window) -> str:
    return {
        "solid": "단색",
        "picture": "사진",
    }.get(window._wallpaper_mode, "단색")


def update_wallpaper_widgets_state(window) -> None:
    if not hasattr(window, "btn_wallpaper_settings"):
        return
    window.btn_wallpaper_settings.setEnabled(True)
    window.btn_wallpaper_settings.setToolTip(f"바탕화면 배경 추가 설정\n현재 배경 설정: {wallpaper_mode_label(window)}")


def show_wallpaper_settings_dialog(window) -> None:
    current = WallpaperSettings(
        mode=window._wallpaper_mode,
        color=window._wallpaper_color,
        image_path=window._wallpaper_image_path,
        fit=window._wallpaper_fit,
    )
    updated = edit_wallpaper_settings(window, current, lambda path: store_wallpaper_image(path, core.get_app_dir()))
    if updated is None:
        return

    window._wallpaper_mode = updated.mode
    window._wallpaper_color = updated.color
    window._wallpaper_image_path = updated.image_path
    window._wallpaper_fit = updated.fit
    update_wallpaper_widgets_state(window)
    window._append_log(f"[배경 설정] 바탕화면 배경: {wallpaper_mode_label(window)}")


def style_time_combo(combo) -> None:
    combo.setObjectName("TimeCombo")
    combo.view().setStyleSheet(
        """
        QListView {
            color: #202020;
            background-color: #F8FCFF;
            border: 1px solid rgba(80, 130, 180, 70);
            outline: 0;
        }
        QListView::item {
            color: #202020;
            min-height: 20px;
            padding: 2px 6px;
        }
        QListView::item:selected {
            color: #FFFFFF;
            background-color: #0078D4;
        }
        """
    )
    alignment = Qt.AlignCenter
    for index in range(combo.count()):
        combo.setItemData(index, alignment, Qt.ItemDataRole.TextAlignmentRole)


def choose_copy_dest(window, target_edit) -> None:
    try:
        initial = target_edit.text().strip() or core.get_app_dir()
        path = QFileDialog.getExistingDirectory(window, "복사 대상 폴더 선택", initial)
        if path:
            target_edit.setText(path)
    except Exception as exc:
        QMessageBox.warning(window, "경로 선택 오류", str(exc))


def bump_ip_last(ip_widget, delta: int) -> None:
    try:
        ip_str = ip_widget.get().strip()
    except Exception:
        return

    parts = ip_str.split(".")
    if len(parts) != 4:
        return

    try:
        last = int(parts[-1])
    except ValueError:
        return

    last = max(0, min(255, last + delta))
    parts[-1] = str(last)
    ip_widget.set(".".join(parts))


def update_monitor_delete_days(window) -> None:
    try:
        year = int(window.cmb_monitor_del_year.currentText())
        month = int(window.cmb_monitor_del_month.currentText())
    except Exception:
        return

    _, last_day = calendar.monthrange(year, month)
    days = [f"{day:02d}" for day in range(1, last_day + 1)]
    current = window.cmb_monitor_del_day.currentText()
    window.cmb_monitor_del_day.clear()
    window.cmb_monitor_del_day.addItems(days)
    style_time_combo(window.cmb_monitor_del_day)
    if current in days:
        window.cmb_monitor_del_day.setCurrentText(current)
    elif days:
        window.cmb_monitor_del_day.setCurrentText(days[-1])


def apply_defender_exclusion(window) -> None:
    try:
        app_dir = core.get_app_dir()
        exe_path = sys.executable if getattr(sys, "frozen", False) else os.path.join(core.app_base_dir(), "main.py")
        ok, msg = core.ensure_defender_exclusions(exe_path, app_dir, include_folder=False)
        if ok:
            window._append_log("[OK] Defender 예외 등록 완료")
        else:
            window._append_log(f"[WARN] Defender 예외 등록 실패: {msg}")
    except Exception as exc:
        window._append_log(f"[WARN] Defender 예외 처리 중 예외: {exc}")


def refresh_monitor_status(window, sync_checkbox: bool = True) -> None:
    try:
        enabled = core.is_monitor_tasks_enabled()
    except Exception:
        enabled = None

    if sync_checkbox:
        if enabled is True:
            window.chk_monitor.setChecked(True)
        elif enabled is False:
            window.chk_monitor.setChecked(False)

    if enabled is True:
        text = "현재 상태 : 가동 중(스케줄러 등록됨)"
    elif enabled is False:
        text = "현재 상태 : 꺼짐 (스케줄러 없음)"
    else:
        text = "현재 상태 : 확인 실패 (스케줄러 쿼리 오류)"
    window.lbl_monitor_status.setText(text)
    window.btn_monitor_delete.setEnabled(enabled is True)


def delete_monitor_schedule(window) -> None:
    try:
        core.delete_monitor_tasks()
        window._append_log("[OK] 화면 꺼짐 스케줄러 작업을 삭제했습니다.")
    except Exception as exc:
        window._append_log(f"[WARN] 화면 꺼짐 스케줄러 작업 삭제 실패: {exc}")

    refresh_monitor_status(window, sync_checkbox=False)


def reboot_now(window) -> None:
    window._append_log("재부팅을 진행합니다..")
    try:
        subprocess.run(["shutdown", "/r", "/t", "0"], check=False)
    except Exception as exc:
        window._append_log(f"[WARN] 재부팅 명령 실패: {exc}")


def prompt_reboot(window, need_reboot: bool) -> None:
    if not need_reboot:
        return
    result = QMessageBox.question(
        window,
        "재부팅",
        "설정을 완료하기 위하여 재부팅을 진행합니다.\n\n" + window._progress_summary_text(),
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No,
    )
    if result == QMessageBox.Yes:
        reboot_now(window)
