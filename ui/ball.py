from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from ui.winfx import strip_frame


class BallWindow(QWidget):
    """常驻置顶的圆形悬浮球。窗口严格等于圆的大小，外面没有任何投影/边框。

    左键：展开/收起面板；拖动：移动；右键：菜单。
    """

    clicked = Signal()
    menuRequested = Signal(QPoint)
    stateChanged = Signal(bool)      # True = 缩进边缘了，False = 展开

    # 兼容旧代码：不再有投影留白
    SHADOW = 0

    def __init__(
        self,
        diameter: int = 56,
        idle_hide_seconds: int = 12,
        peek_pixels: int = 6,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._diameter = max(36, int(diameter))
        self._paused = False
        self._busy = False
        self._hover = 0.0
        self._spin = 0.0
        self._pulse = 0.0
        self._press_pos: QPoint | None = None
        self._win_pos: QPoint | None = None
        self._dragging = False
        self._click_action = "展开"
        self.moved_callback = None

        # —— 自动缩边 ——
        self._peek = max(2, int(peek_pixels))
        self._idle_seconds = max(0, int(idle_hide_seconds))
        self._collapsed = False          # 现在是不是缩进去了
        self._held = False               # 面板开着时按住不许缩
        self._expanded_pos: QPoint | None = None   # 缩进去之前的位置

        self.setFixedSize(self._diameter, self._diameter)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"译球：左键{self._click_action} / 右键菜单")

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(160)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_value)

        self._pulse_anim = QVariantAnimation(self)
        self._pulse_anim.setDuration(420)
        self._pulse_anim.setStartValue(0.0)
        self._pulse_anim.setEndValue(1.0)
        self._pulse_anim.valueChanged.connect(self._on_pulse_value)

        self._spin_timer = QTimer(self)
        self._spin_timer.setInterval(40)
        self._spin_timer.timeout.connect(self._tick_spin)

        # 缩边/展开的滑动动画
        self._slide_anim = QPropertyAnimation(self, b"pos", self)
        self._slide_anim.setDuration(220)
        self._slide_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        # 闲置计时器：时间到了就把自己缩进屏幕边缘
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self.collapse)

    # ---------- auto hide ----------
    @property
    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_auto_hide(self, enabled: bool, seconds: int | None = None) -> None:
        """开关或调整闲置缩边。enabled=False 表示永不缩。"""
        if seconds is not None:
            self._idle_seconds = max(0, int(seconds))
        if not enabled:
            self._idle_seconds = 0
            self._idle_timer.stop()
            self.expand()
            return
        if self._idle_seconds <= 0:
            self._idle_seconds = 12
        self.note_activity()

    def note_activity(self) -> None:
        """有交互了：重新开始倒计时（缩着的时候不动，等它自己展开）。"""
        if self._idle_seconds <= 0 or self._held or self._collapsed:
            return
        self._idle_timer.start(self._idle_seconds * 1000)

    def hold(self, on: bool) -> None:
        """面板出现时锁住别缩，面板消失后重新计时。"""
        self._held = bool(on)
        if on:
            self._idle_timer.stop()
            self.expand()
        else:
            self.note_activity()

    def collapse(self) -> None:
        if self._idle_seconds <= 0 or self._held or self._collapsed:
            return

        screen = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        d = self._diameter
        target_x = (
            area.left() - d + self._peek
            if self.geometry().center().x() < area.center().x()
            else area.right() + 1 - self._peek
        )
        self._expanded_pos = self.pos()
        self._collapsed = True
        self._animate_to(QPoint(target_x, self.y()))
        self.setToolTip("译球：鼠标移上去就会出来")
        self.stateChanged.emit(True)

    def expand(self, animate: bool = True) -> None:
        if not self._collapsed:
            return
        self._collapsed = False
        target = self._expanded_pos if self._expanded_pos is not None else self.pos()
        if animate:
            self._animate_to(target)
        else:
            self._slide_anim.stop()
            self.move(target)
        self.setToolTip(f"译球：左键{self._click_action} / 右键菜单")
        self.note_activity()
        self.stateChanged.emit(False)

    def _animate_to(self, target: QPoint) -> None:
        self._slide_anim.stop()
        self._slide_anim.setStartValue(self.pos())
        self._slide_anim.setEndValue(target)
        self._slide_anim.start()

    # ---------- state ----------
    def set_click_action(self, action: str) -> None:
        """左键到底是「展开」还是「框选」，由主程序根据模式告诉我们。"""
        self._click_action = action or "展开"
        if not self._paused and not self._collapsed:
            self.setToolTip(f"译球：左键{self._click_action} / 右键菜单")

    def set_paused(self, paused: bool) -> None:
        self._paused = bool(paused)
        self.setToolTip(
            "译球已暂停：左键展开面板可重新开启"
            if paused
            else f"译球运行中：左键{self._click_action}"
        )
        self.update()

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        if busy:
            self.expand(animate=False)   # 开始翻译了，立刻回到正常位置，卡片才对得齐
            self._spin_timer.start()
        else:
            self._spin_timer.stop()
        self.update()

    def pulse(self) -> None:
        self.expand()
        self.note_activity()
        self._pulse_anim.stop()
        self._pulse_anim.start()

    def _tick_spin(self) -> None:
        self._spin = (self._spin + 14.0) % 360.0
        self.update()

    def _on_hover_value(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _on_pulse_value(self, value) -> None:
        self._pulse = float(value)
        self.update()

    # ---------- painting ----------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        d = float(min(self.width(), self.height()))
        scale = 1.0 - 0.03 * self._hover
        inset = d * (1.0 - scale) / 2.0
        body = QRectF(0.5 + inset, 0.5 + inset, d - 1.0 - inset * 2, d - 1.0 - inset * 2)
        center = body.center()
        radius = body.width() / 2.0

        # 请求中的旋转弧线（画在圆内）
        if self._busy:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 150), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(
                QRectF(center.x() - radius + 4, center.y() - radius + 4,
                       (radius - 4) * 2, (radius - 4) * 2),
                int(self._spin * 16),
                int(90 * 16),
            )

        # 球体
        gradient = QLinearGradient(body.topLeft(), body.bottomRight())
        if self._paused:
            gradient.setColorAt(0.0, QColor(96, 100, 112))
            gradient.setColorAt(1.0, QColor(58, 61, 70))
        else:
            gradient.setColorAt(0.0, QColor(104, 148, 255))
            gradient.setColorAt(0.55, QColor(122, 116, 252))
            gradient.setColorAt(1.0, QColor(152, 98, 248))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(body)

        # 顶部高光，让圆看起来有体积
        gloss = QLinearGradient(body.topLeft(), body.center())
        gloss.setColorAt(0.0, QColor(255, 255, 255, 58))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(gloss)
        painter.drawEllipse(body.adjusted(0, 0, 0, -body.height() * 0.42))

        # 细内描边：在圆里面，不是外面
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 46), 1.0))
        painter.drawEllipse(body.adjusted(0.5, 0.5, -0.5, -0.5))

        # 点击闪光
        if 0.0 < self._pulse < 1.0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, int(46 * (1.0 - self._pulse))))
            painter.drawEllipse(body)

        # 文字
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(int(d * 0.42))
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(255, 255, 255, 165 if self._paused else 246))
        painter.drawText(body, Qt.AlignmentFlag.AlignCenter, "译")

        # 状态点：绿=可用，灰=已暂停
        dot_r = max(3.0, d * 0.072)
        dot_center = QPointF(
            center.x() + radius * 0.62, center.y() + radius * 0.62
        )
        painter.setBrush(QColor(74, 222, 128) if not self._paused else QColor(160, 165, 178))
        painter.setPen(QPen(QColor(255, 255, 255, 120), 1.2))
        painter.drawEllipse(dot_center, dot_r, dot_r)

    # ---------- interaction ----------
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._collapsed:
            # 缩在边上时，点一下只是把它叫出来，不算点击
            self.expand()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._slide_anim.stop()
            self._press_pos = event.globalPosition().toPoint()
            self._win_pos = self.pos()
            self._dragging = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._press_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        current = event.globalPosition().toPoint()
        delta = current - self._press_pos
        if not self._dragging and (abs(delta.x()) > 4 or abs(delta.y()) > 4):
            self._dragging = True
        if self._dragging and self._win_pos is not None:
            self.move(self._clamp(self._win_pos + delta))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        was_dragging = self._dragging
        self._press_pos = None
        self._dragging = False
        if was_dragging:
            self.move(self._clamp(self.pos()))
            self._expanded_pos = self.pos()
            if callable(self.moved_callback):
                self.moved_callback(self.pos())
            self.note_activity()
        else:
            self.pulse()
            self.clicked.emit()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        self.expand()            # 右键前先滑出来，菜单才贴得住球
        self.menuRequested.emit(event.globalPos())

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        strip_frame(int(self.winId()))
        self._expanded_pos = self.pos()
        self.note_activity()

    def enterEvent(self, event) -> None:  # noqa: N802
        if self._collapsed:
            self.expand()          # 鼠标碰边上那一点点，就滑回来
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        self.note_activity()
        super().leaveEvent(event)

    # ---------- helpers ----------
    def anchor_rect(self) -> QRect:
        """球的精确屏幕矩形，用于面板定位。缩边时按「展开后的位置」算。"""
        if self._collapsed and self._expanded_pos is not None:
            return QRect(self._expanded_pos.x(), self._expanded_pos.y(),
                         self._diameter, self._diameter)
        return self.geometry()

    def _clamp(self, pos: QPoint) -> QPoint:
        screen = QApplication.screenAt(pos + QPoint(self._diameter // 2, self._diameter // 2))
        if screen is None:
            screen = QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left(), min(pos.x(), area.right() - self._diameter + 1))
        y = max(area.top(), min(pos.y(), area.bottom() - self._diameter + 1))
        return QPoint(x, y)
