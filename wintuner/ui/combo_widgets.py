from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QStyle,
    QStyleOptionComboBox,
    QStyleOptionViewItem,
    QStylePainter,
    QStyledItemDelegate,
)


class CenteredComboDelegate(QStyledItemDelegate):
    ROW_HEIGHT = 28

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignCenter

    def sizeHint(self, option, index) -> QSize:
        hint = super().sizeHint(option, index)
        hint.setHeight(self.ROW_HEIGHT)
        return hint

    def paint(self, painter, option, index) -> None:
        centered_option = QStyleOptionViewItem(option)
        self.initStyleOption(centered_option, index)
        centered_option.displayAlignment = Qt.AlignCenter
        centered_option.rect = QRect(option.rect.x(), option.rect.y(), option.rect.width(), self.ROW_HEIGHT)
        super().paint(painter, centered_option, index)


class PositionedComboBox(QComboBox):
    def showPopup(self) -> None:
        super().showPopup()
        self._disable_popup_autoscroll()
        self._position_popup()
        QTimer.singleShot(0, self._prepare_popup)

    def hidePopup(self) -> None:
        self._remove_popup_filters()
        super().hidePopup()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.MouseMove, QEvent.HoverMove) and self._is_popup_autoscroll_event(watched, event):
            return True
        return super().eventFilter(watched, event)

    def _prepare_popup(self) -> None:
        self._disable_popup_autoscroll()
        self._position_popup()

    def _position_popup(self) -> None:
        view = self.view()
        if not view:
            return

        popup = view.window()
        if not popup:
            return

        screen = QApplication.screenAt(self.mapToGlobal(self.rect().center())) or self.screen()
        if not screen:
            return

        available = screen.availableGeometry()
        below_left = self.mapToGlobal(self.rect().bottomLeft())
        above_left = self.mapToGlobal(self.rect().topLeft())
        space_below = available.bottom() - below_left.y()
        space_above = above_left.y() - available.top()

        self.setMaxVisibleItems(10)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if self.count() > 10 else Qt.ScrollBarAlwaysOff)

        row_height = max(view.sizeHintForRow(0), self.fontMetrics().height() + 12, 28)
        visible_rows = max(1, min(self.count(), 10))
        frame_height = 2
        desired_height = row_height * visible_rows + frame_height
        desired_width = max(self.width(), view.sizeHintForColumn(0) + 28)

        if space_below >= desired_height or space_below >= space_above:
            height = max(row_height + frame_height, min(desired_height, max(1, space_below)))
            top = below_left.y()
        else:
            height = max(row_height + frame_height, min(desired_height, max(1, space_above)))
            top = above_left.y() - height

        left = min(max(below_left.x(), available.left()), max(available.left(), available.right() - desired_width + 1))
        view.setMinimumHeight(height)
        view.setMaximumHeight(height)
        popup.setGeometry(QRect(left, top, desired_width, height))

    def _disable_popup_autoscroll(self) -> None:
        view = self.view()
        if not view:
            return

        view.setAutoScroll(False)
        view.setAutoScrollMargin(0)
        view.installEventFilter(self)
        view.viewport().installEventFilter(self)
        popup = view.window()
        if popup:
            popup.installEventFilter(self)

    def _remove_popup_filters(self) -> None:
        view = self.view()
        if not view:
            return

        for watched in (view, view.viewport(), view.window()):
            try:
                if watched:
                    watched.removeEventFilter(self)
            except RuntimeError:
                pass

    def _is_popup_autoscroll_event(self, watched, event) -> bool:
        view = self.view()
        if not view:
            return False

        popup = view.window()
        if watched is popup:
            view_rect = view.geometry()
            return not view_rect.contains(event.pos())

        if watched is view:
            return not view.rect().contains(event.pos())

        if watched is view.viewport():
            return not view.viewport().rect().contains(event.pos())

        return False


class CenteredComboBox(PositionedComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._center_delegate = CenteredComboDelegate(self)
        self.setItemDelegate(self._center_delegate)
        self.view().setItemDelegate(self._center_delegate)

    def paintEvent(self, event) -> None:
        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        current_text = option.currentText
        option.currentText = ""
        painter.drawComplexControl(QStyle.CC_ComboBox, option)

        if self.objectName() == "TimeCombo":
            text_rect = self.rect().adjusted(1, 0, -10, 0)
        else:
            text_rect = self.style().subControlRect(
                QStyle.CC_ComboBox,
                option,
                QStyle.SC_ComboBoxEditField,
                self,
            )
        text_group = QPalette.Normal if self.isEnabled() else QPalette.Disabled
        painter.setPen(option.palette.color(text_group, QPalette.Text))
        painter.drawText(text_rect, Qt.AlignCenter, current_text)


class PathComboBox(PositionedComboBox):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PathCombo")
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.lineEdit().setReadOnly(True)
        self.lineEdit().setPlaceholderText("폴더를 선택하세요")
        self.lineEdit().setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lineEdit().installEventFilter(self)
        self.setCursor(Qt.PointingHandCursor)
        self.lineEdit().setCursor(Qt.PointingHandCursor)

    def text(self) -> str:
        return self.lineEdit().text()

    def setText(self, text: str) -> None:
        self.lineEdit().setText(text.strip() if isinstance(text, str) else "")

    def set_placeholder_text(self, text: str) -> None:
        self.lineEdit().setPlaceholderText(text)

    def showPopup(self) -> None:
        if self.isEnabled():
            self.clicked.emit()

    def mousePressEvent(self, event) -> None:
        if self.isEnabled() and event.button() == Qt.LeftButton:
            event.accept()
            self.clicked.emit()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if self.isEnabled() and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            event.accept()
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def eventFilter(self, watched, event):
        if watched is self.lineEdit() and event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if self.isEnabled():
                self.clicked.emit()
                return True
        return super().eventFilter(watched, event)
