from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QLineEdit


class LogEmitter(QObject):
    message = Signal(str)
    finished = Signal(bool)


class IPInput(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("192.168.0.1")
        self.setMinimumWidth(210)
        self.setMinimumHeight(26)

    def get(self) -> str:
        value = self.text().strip()
        return value if value else ""

    def set(self, value: str) -> None:
        self.setText(value.strip() if isinstance(value, str) else "")
