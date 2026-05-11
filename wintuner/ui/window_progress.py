from wintuner.ui.dialogs import DetailLogDialog, show_completion_summary
from wintuner.ui.progress import ProgressState, is_task_result_log


COMPLETION_DIALOG_WIDTH = 392


def create_progress_state() -> ProgressState:
    return ProgressState()


def append_log(window, text) -> None:
    window.log_emitter.message.emit(text)


def set_current_task(window, text) -> None:
    window.log_emitter.current_task.emit(text)


def set_current_task_ui(window, text) -> None:
    clean_text = (text or "").strip() or "대기 중"
    window._current_task_text = clean_text
    window.lbl_current_task.setText(f"현재 작업 : {clean_text}")


def append_log_ui(window, text) -> None:
    window._log_lines.append(text)
    if hasattr(window, "inline_log"):
        window.inline_log.appendPlainText(text)
    if window._log_dialog is not None:
        window._log_dialog.append_log(text)
    if window._progress.running and is_task_result_log(text):
        window._advance_progress(text)


def clear_log(window) -> None:
    window._log_lines.clear()
    if hasattr(window, "inline_log"):
        window.inline_log.clear()
    if window._log_dialog is not None:
        window._log_dialog.clear_log()


def show_log_dialog(window) -> None:
    if window._log_dialog is not None:
        window._log_dialog.raise_()
        window._log_dialog.activateWindow()
        return

    dialog = DetailLogDialog(window, window._log_lines)
    window._log_dialog = dialog
    dialog.finished.connect(window._clear_log_dialog_refs)
    dialog.show()


def clear_log_dialog_refs(window, *_args) -> None:
    window._log_dialog = None


def connect_progress_triggers(window) -> None:
    for checkbox in window._progress_task_checkboxes():
        checkbox.stateChanged.connect(window._update_progress_total)


def update_progress_total(window) -> None:
    window._progress.update_total(window._selected_task_count())
    apply_progress_display(window)
    window._update_run_button_state()


def begin_progress(window) -> None:
    window._progress.begin(window._selected_task_count())
    set_current_task_ui(window, "준비 중")
    apply_progress_display(window)


def advance_progress(window, text: str) -> None:
    window._progress.advance(text)
    apply_progress_display(window)


def finish_progress(window) -> None:
    window._progress.finish()
    set_current_task_ui(window, "완료")
    apply_progress_display(window)


def apply_progress_display(window) -> None:
    total = window._progress.total
    done = min(window._progress.done, total)
    maximum = max(total, 1)
    window.progress_bar.setRange(0, maximum)
    window.progress_bar.setValue(done)
    window.progress_bar.setFormat(f"{done} / {total}")


def progress_summary_text(window) -> str:
    return window._progress.summary_text()


def show_completion_summary_dialog(window) -> None:
    show_completion_summary(window, progress_summary_text(window), COMPLETION_DIALOG_WIDTH)
