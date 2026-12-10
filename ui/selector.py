"""全屏框选遮罩：拖一个矩形，选出要识别的屏幕区域。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget


class RegionSelector(QWidget):
    """半透明全屏遮罩，拖拽画框。

    坐标系说明：
        窗口铺满一块屏幕，鼠标位置是窗口内坐标；
        对外发出的 rect 会换算成「全局屏幕坐标」，方便后续截屏。
    """

    selected = Signal(QRect)     # 全局坐标（逻辑像素）
    cancelled = Signal()

    MIN_SIZE = 8                 # 小于这个尺寸当成误触，直接取消

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._origin: QPoint | None = None
        self._current: QPoint | None = None
        self._screen_geo: QRect | None = None

    # ------------------------------------------------------------------ 启动
    def start(self) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self._screen_geo = screen.geometry()
        self.setGeometry(self._screen_geo)
        self._origin = None
        self._current = None
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.update()

    def stop(self) -> None:
        self._origin = None
        self._current = None
        self.hide()

    # ------------------------------------------------------------------ 绘制
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 整屏压暗
        painter.fillRect(self.rect(), QColor(0, 0, 0, 110))

        selection = self._selection_rect()
        if selection is not None:
            # 把选区挖空（露出下面的真实画面）
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(selection, Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

            painter.setPen(QPen(QColor(96, 140, 255), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(selection.adjusted(1, 1, -1, -1))

            # 尺寸提示
            label = f"{selection.width()} × {selection.height()}"
            font = QFont("Microsoft YaHei UI")
            font.setPixelSize(13)
            painter.setFont(font)
            metrics = painter.fontMetrics()
            text_w = metrics.horizontalAdvance(label) + 14
            text_h = metrics.height() + 8
            x = min(selection.left(), self.width() - text_w - 4)
            y = selection.top() - text_h - 6
            if y < 0:
                y = selection.top() + 6
            box = QRectF(x, y, text_w, text_h)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(24, 26, 33, 225))
            painter.drawRoundedRect(box, 6, 6)
            painter.setPen(QColor(230, 235, 245))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        else:
            # 顶部操作提示
            hint = "拖拽框选要翻译的区域      Esc 取消"
            font = QFont("Microsoft YaHei UI")
            font.setPixelSize(16)
            painter.setFont(font)
            metrics = painter.fontMetrics()
            w = metrics.horizontalAdvance(hint) + 40
            box = QRectF((self.width() - w) / 2, 60, w, 40)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(20, 22, 28, 215))
            painter.drawRoundedRect(box, 10, 10)
            painter.setPen(QColor(235, 240, 250))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, hint)

    # ------------------------------------------------------------------ 交互
    def _selection_rect(self) -> QRect | None:
        if self._origin is None or self._current is None:
            return None
        return QRect(self._origin, self._current).normalized()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
            self._current = self._origin
            self.update()
        elif event.button() == Qt.MouseButton.RightButton:
            self._cancel()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._origin is not None:
            self._current = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton or self._origin is None:
            return
        selection = self._selection_rect()
        self._origin = None
        self._current = None

        if selection is None or selection.width() < self.MIN_SIZE or selection.height() < self.MIN_SIZE:
            self.stop()
            self.cancelled.emit()
            return

        global_rect = selection.translated(self._screen_geo.topLeft() if self._screen_geo else QPoint(0, 0))
        self.stop()
        self.selected.emit(global_rect)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        """切走窗口（比如 Alt+Tab）就当放弃，避免遮罩卡在屏幕上。"""
        super().focusOutEvent(event)
        if self.isVisible():
            self._cancel()

    def _cancel(self) -> None:
        self.stop()
        self.cancelled.emit()
