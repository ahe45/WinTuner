from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout


class DetailLogDialog(QDialog):
    def __init__(self, parent, lines: list[str]):
        super().__init__(parent)
        self.setWindowTitle("상세 로그")
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.resize(720, 460)

        layout = QVBoxLayout(self)
        self.text = QPlainTextEdit(self)
        self.text.setObjectName("LogText")
        self.text.setReadOnly(True)
        self.text.setPlainText("\n".join(lines))
        layout.addWidget(self.text)

        close_row = QHBoxLayout()
        close_row.addStretch(1)
        close_btn = QPushButton("닫기", self)
        close_btn.clicked.connect(self.close)
        close_row.addWidget(close_btn)
        layout.addLayout(close_row)

    def append_log(self, text: str) -> None:
        self.text.appendPlainText(text)

    def clear_log(self) -> None:
        self.text.clear()


def show_completion_summary(parent, summary_text: str, width: int) -> None:
    dialog = QDialog(parent)
    dialog.setWindowTitle("작업 완료")
    dialog.setFixedWidth(width)

    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20, 16, 20, 14)
    layout.setSpacing(10)

    title = QLabel("작업이 완료되었습니다.", dialog)
    title.setWordWrap(False)
    title.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    summary = QLabel(summary_text, dialog)
    summary.setWordWrap(False)
    summary.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    button_row = QHBoxLayout()
    button_row.addStretch(1)
    ok_button = QPushButton("확인", dialog)
    ok_button.clicked.connect(dialog.accept)
    button_row.addWidget(ok_button)

    layout.addWidget(title)
    layout.addWidget(summary)
    layout.addLayout(button_row)
    dialog.exec()
