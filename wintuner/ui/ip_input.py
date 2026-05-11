from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget


class IPInput(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._updating = False
        self._segments: list[QLineEdit] = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        for index in range(4):
            edit = QLineEdit(self)
            edit.setObjectName("IPSegment")
            edit.setAlignment(Qt.AlignCenter)
            edit.setFixedWidth(40)
            edit.setMinimumHeight(26)
            edit.setPlaceholderText("0")
            edit.installEventFilter(self)
            edit.textEdited.connect(lambda text, idx=index: self._on_text_edited(idx, text))
            self._segments.append(edit)
            layout.addWidget(edit)
            if index < 3:
                dot = QLabel(".", self)
                dot.setAlignment(Qt.AlignCenter)
                dot.setFixedWidth(6)
                layout.addWidget(dot)

        self.setMinimumWidth(190)
        self.setMinimumHeight(26)

    def get(self) -> str:
        parts = [edit.text().strip() for edit in self._segments]
        if not any(parts):
            return ""
        return ".".join(parts)

    def set(self, value: str) -> None:
        text = value.strip() if isinstance(value, str) else ""
        parts = text.split(".") if text else []
        self._updating = True
        try:
            for index, edit in enumerate(self._segments):
                part = parts[index] if index < len(parts) else ""
                edit.setText(self._clean_part(part))
        finally:
            self._updating = False

    def eventFilter(self, watched, event):
        if event.type() == QEvent.KeyPress and watched in self._segments:
            index = self._segments.index(watched)
            key = event.key()
            if key == Qt.Key_Period:
                self._focus_segment(min(index + 1, len(self._segments) - 1))
                return True
            if key == Qt.Key_Backspace and not watched.text() and index > 0:
                self._focus_segment(index - 1)
                return True
        return super().eventFilter(watched, event)

    def _on_text_edited(self, index: int, text: str) -> None:
        if self._updating:
            return

        if "." in text:
            self._apply_split_text(index, text)
            return

        cleaned = self._clean_part(text)
        edit = self._segments[index]
        if cleaned != text:
            self._updating = True
            try:
                edit.setText(cleaned)
            finally:
                self._updating = False

        if len(cleaned) >= 3 and index < len(self._segments) - 1:
            self._focus_segment(index + 1)

    def _apply_split_text(self, start_index: int, text: str) -> None:
        parts = text.split(".")
        self._updating = True
        try:
            for offset, part in enumerate(parts):
                index = start_index + offset
                if index >= len(self._segments):
                    break
                self._segments[index].setText(self._clean_part(part))
        finally:
            self._updating = False

        self._focus_segment(min(start_index + len(parts) - 1, len(self._segments) - 1))

    def _focus_segment(self, index: int) -> None:
        edit = self._segments[index]
        edit.setFocus()
        edit.selectAll()

    def _clean_part(self, value: str) -> str:
        return "".join(ch for ch in value if ch.isdigit())[:3]
