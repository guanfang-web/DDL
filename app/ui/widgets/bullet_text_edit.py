from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QPlainTextEdit, QWidget


class BulletGutter(QWidget):
    def __init__(self, editor: "BulletTextEdit") -> None:
        super().__init__(editor)
        self.editor = editor
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def sizeHint(self) -> QSize:  # noqa: D401, N802
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self.editor.paint_bullet_gutter(event)


class BulletTextEdit(QPlainTextEdit):
    def __init__(self) -> None:
        super().__init__()
        self._gutter = BulletGutter(self)
        self._accent_color = QColor("#4cc9f0")
        self._glow = QGraphicsDropShadowEffect(self)
        self._glow.setBlurRadius(18)
        self._glow.setOffset(0, 0)
        self._glow.setEnabled(False)
        self.setGraphicsEffect(self._glow)
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        self.updateRequest.connect(self._update_gutter_area)
        self.blockCountChanged.connect(self._update_gutter_width)
        self._update_gutter_width(0)

    @staticmethod
    def gutter_width() -> int:
        return 22

    def _update_gutter_width(self, _: int) -> None:
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def set_accent_color(self, color: str) -> None:
        self._accent_color = QColor(color)
        glow = QColor(self._accent_color)
        glow.setAlpha(150)
        self._glow.setColor(glow)
        self._gutter.update()

    def _update_gutter_area(self, rect, dy: int) -> None:
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_gutter_width(0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        rect = self.contentsRect()
        self._gutter.setGeometry(QRect(rect.left(), rect.top(), self.gutter_width(), rect.height()))

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._glow.setEnabled(True)
        self._gutter.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self._glow.setEnabled(False)
        self._gutter.update()

    def paint_bullet_gutter(self, event) -> None:
        painter = QPainter(self._gutter)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(event.rect(), QColor(8, 15, 30, 0))

        accent = QColor(self._accent_color)
        line_color = QColor(accent)
        line_color.setAlpha(120 if not self.isReadOnly() else 72)
        painter.setPen(line_color)
        line_x = self.gutter_width() // 2 + 1
        painter.drawLine(line_x, max(8, event.rect().top()), line_x, event.rect().bottom())

        block = self.firstVisibleBlock()
        offset = self.contentOffset()
        outer_color = QColor("#07111f")
        inner_color = QColor(accent if not self.isReadOnly() else "#5b728f")
        while block.isValid():
            rect = self.blockBoundingGeometry(block).translated(offset).toRect()
            if rect.top() > event.rect().bottom():
                break
            if rect.bottom() >= event.rect().top():
                y = rect.top() + min(rect.height() // 2, self.fontMetrics().height() // 2 + 1)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(outer_color)
                painter.drawEllipse(line_x - 5, y - 5, 10, 10)
                painter.setBrush(inner_color)
                painter.drawEllipse(line_x - 3, y - 3, 6, 6)
            block = block.next()
        painter.end()
