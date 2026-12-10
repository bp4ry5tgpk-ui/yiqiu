from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.winfx import strip_frame

MARGIN = 6          # 窗口里给卡片留的极小余量
CARD_RADIUS = 18


def _font(size: int, bold: bool = False) -> QFont:
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return font


class PanelWindow(QWidget):
    """从悬浮球旁边展开的译文卡片。无投影、无窗口淡入，避免破坏逐像素透明。"""

    copyRequested = Signal()
    closeRequested = Signal()
    pauseToggled = Signal()
    modeToggleRequested = Signal()
    visibilityChanged = Signal(bool)

    def __init__(
        self,
        anchor_provider: Callable[[], QRect],
        width: int = 430,
        max_height: int = 520,
        auto_hide_seconds: int = 30,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._anchor_provider = anchor_provider
        self._w = max(340, int(width))
        self._max_h = max(220, int(max_height))
        self._auto_hide = max(0, int(auto_hide_seconds))
        self._inner_w = self._w - 2 * MARGIN - 36
        self._paused = False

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

        self._build()
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide_animated)

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        root.setSpacing(0)

        self.card = QFrame(self)
        self.card.setObjectName("card")
        self.card.setFixedWidth(self._w - 2 * MARGIN)
        self.card.setStyleSheet(
            """
            QFrame#card {
                background-color: rgba(23, 25, 32, 248);
                border: 1px solid rgba(255, 255, 255, 20);
                border-radius: %dpx;
            }
            QLabel#title   { color: #8A93A8; background: transparent; }
            QLabel#status  { color: #5F6779; background: transparent; }
            QLabel#source  { color: #798196; background: transparent; }
            QLabel#result  { color: #F2F4FA; background: transparent; }
            QLabel#hint    { color: #596070; background: transparent; }
            QPushButton {
                border: none; border-radius: 8px; padding: 3px 9px;
                color: #A3ABBE; background: transparent;
            }
            QPushButton:hover { background: rgba(255, 255, 255, 18); color: #FFFFFF; }
            QPushButton:pressed { background: rgba(255, 255, 255, 30); }
            QPushButton#mode {
                background: rgba(96, 140, 255, 40);
                border: 1px solid rgba(120, 150, 255, 90);
                border-radius: 11px; padding: 0px 10px;
                color: #AFC3FF;
            }
            QPushButton#mode:hover {
                background: rgba(96, 140, 255, 70);
                color: #FFFFFF;
            }
            QPushButton#mode[region="true"] {
                background: rgba(255, 176, 92, 45);
                border: 1px solid rgba(255, 176, 92, 110);
                color: #FFC98A;
            }
            """ % CARD_RADIUS
        )
        root.addWidget(self.card, 0, Qt.AlignmentFlag.AlignTop)

        inner = QVBoxLayout(self.card)
        inner.setContentsMargins(18, 13, 18, 11)
        inner.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.title = QLabel("译球")
        self.title.setObjectName("title")
        self.title.setFont(_font(12, True))
        self.status = QLabel("待命")
        self.status.setObjectName("status")
        self.status.setFont(_font(11))
        self.copy_btn = QPushButton("复制")
        self.copy_btn.setFont(_font(12))
        self.copy_btn.setFixedHeight(22)
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._on_copy)
        self.mode_btn = QPushButton("划词")
        self.mode_btn.setObjectName("mode")
        self.mode_btn.setFont(_font(11))
        self.mode_btn.setFixedHeight(22)
        self.mode_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_btn.setToolTip("点击切换：划词 ⇄ 框选（切换后单击悬浮球的行为会变）")
        self.mode_btn.clicked.connect(self.modeToggleRequested.emit)
        self.close_btn = QPushButton("✕")
        self.close_btn.setFont(_font(12))
        self.close_btn.setFixedHeight(22)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.closeRequested.emit)

        head.addWidget(self.title)
        head.addWidget(self.status)
        head.addStretch(1)
        head.addWidget(self.mode_btn)
        head.addWidget(self.copy_btn)
        head.addWidget(self.close_btn)
        inner.addLayout(head)

        self.source = QLabel("")
        self.source.setObjectName("source")
        self.source.setFont(_font(12))
        self.source.setWordWrap(True)
        self.source.setFixedWidth(self._inner_w)
        inner.addWidget(self.source)

        self.divider = QFrame()
        self.divider.setFrameShape(QFrame.Shape.HLine)
        self.divider.setFixedHeight(1)
        self.divider.setStyleSheet("color: rgba(255,255,255,22); background: transparent;")
        inner.addWidget(self.divider)

        self.result = QLabel("")
        self.result.setObjectName("result")
        self.result.setFont(_font(16))
        self.result.setWordWrap(True)
        self.result.setFixedWidth(self._inner_w)
        inner.addWidget(self.result)

        foot = QHBoxLayout()
        foot.setSpacing(6)
        self.pause_btn = QPushButton("暂停翻译")
        self.pause_btn.setFont(_font(11))
        self.pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_btn.clicked.connect(self.pauseToggled.emit)
        self.hint = QLabel("")
        self.hint.setObjectName("hint")
        self.hint.setFont(_font(11))
        self.shortcut_btn = QPushButton("▸ 快捷方式")
        self.shortcut_btn.setFont(_font(11))
        self.shortcut_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.shortcut_btn.setToolTip("展开 / 收起快捷键说明")
        self.shortcut_btn.clicked.connect(self._on_shortcuts_toggle)
        foot.addWidget(self.pause_btn)
        foot.addStretch(1)
        foot.addWidget(self.hint)
        foot.addWidget(self.shortcut_btn)
        inner.addLayout(foot)

        self._shortcuts_open = False
        self.shortcut_box = QWidget(self.card)
        self.shortcut_grid = QGridLayout(self.shortcut_box)
        self.shortcut_grid.setContentsMargins(0, 4, 0, 2)
        self.shortcut_grid.setHorizontalSpacing(10)
        self.shortcut_grid.setVerticalSpacing(3)
        self.shortcut_box.setVisible(False)
        inner.addWidget(self.shortcut_box)

        self.setFixedWidth(self._w)

    # ------------------------------------------------------------- content
    def set_paused(self, paused: bool) -> None:
        self._paused = bool(paused)
        self.pause_btn.setText("继续翻译" if paused else "暂停翻译")
        self.status.setText("已暂停" if paused else "待命")

    def set_mode(self, mode: str) -> None:
        """mode 只有两种：text（划词）/ region（框选）。"""
        region = mode == "region"
        self.mode_btn.setText("框选" if region else "划词")
        self.mode_btn.setProperty("region", "true" if region else "false")
        self.mode_btn.style().unpolish(self.mode_btn)
        self.mode_btn.style().polish(self.mode_btn)
        self.mode_btn.update()

    def set_shortcuts(self, text_combo: str, region_combo: str) -> None:
        """由主程序把当前配置里的快捷键传进来，避免写死。"""
        rows = [
            (text_combo, "划词：选中文字后取词"),
            (region_combo, "框选：拖框识别屏幕文字"),
            ("左键球", "展开面板 / 开始框选（看模式）"),
            ("右键球", "暂停、更换 Key、退出"),
            ("Esc", "取消框选"),
        ]
        # 清空旧行
        while self.shortcut_grid.count():
            item = self.shortcut_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for row, (key, desc) in enumerate(rows):
            key_label = QLabel(key)
            key_label.setFont(_font(11))
            key_label.setStyleSheet("color: #A9B2C6; background: transparent;")
            desc_label = QLabel(desc)
            desc_label.setFont(_font(11))
            desc_label.setStyleSheet("color: #7A8296; background: transparent;")
            self.shortcut_grid.addWidget(key_label, row, 0)
            self.shortcut_grid.addWidget(desc_label, row, 1)
        self.shortcut_grid.setColumnStretch(1, 1)
        self.shortcut_box.adjustSize()

    def _on_shortcuts_toggle(self) -> None:
        self._shortcuts_open = not getattr(self, "_shortcuts_open", False)
        self.shortcut_btn.setText(("▾ " if self._shortcuts_open else "▸ ") + "快捷方式")
        self._refresh()

    def flash_copied(self) -> None:
        self.copy_btn.setText("已复制")
        QTimer.singleShot(1200, lambda: self.copy_btn.setText("复制"))

    def show_welcome(self) -> None:
        self.source.setText("")
        self._set_result(
            "选中网页上的文字，点旁边的小图标；或按 Alt+S 框选屏幕上的任意区域。", "muted"
        )
        self.status.setText("待命")
        self.hint.setText("Alt+Q 划词 · Alt+S 框选")
        self._refresh()

    def show_loading(self, source: str) -> None:
        self.source.setText(self._shorten(source))
        self._set_result("翻译中…", "muted")
        self.status.setText("请求中")
        self.hint.setText("")
        self._refresh()

    def show_result(self, source: str, translation: str, elapsed_ms: float) -> None:
        self.source.setText(self._shorten(source))
        self._set_result(translation, "normal")
        self.status.setText("已完成")
        self.hint.setText("取自缓存" if elapsed_ms < 0.5 else f"{elapsed_ms:.0f} ms")
        self._refresh()

    def show_error(self, source: str, message: str) -> None:
        self.source.setText(self._shorten(source))
        self._set_result(message, "error")
        self.status.setText("失败")
        self.hint.setText("")
        self._refresh()

    def show_notice(self, source: str, message: str) -> None:
        """不是错误，只是没必要翻译（比如框到的本来就是中文）。"""
        self.source.setText(self._shorten(source))
        self._set_result(message, "muted")
        self.status.setText("提示")
        self.hint.setText("")
        self._refresh()

    # ------------------------------------------------------------ internal
    @staticmethod
    def _shorten(text: str, limit: int = 160) -> str:
        text = " ".join((text or "").split())
        return text if len(text) <= limit else text[: limit - 1] + "…"

    def _set_result(self, text: str, kind: str) -> None:
        color = {"normal": "#F2F4FA", "muted": "#8B92A4", "error": "#FF9B9B"}[kind]
        self.result.setStyleSheet(f"color: {color}; background: transparent;")
        self.result.setText(text)

    def _label_height(self, label: QLabel, max_lines: int) -> int:
        text = label.text()
        if not text:
            return 0
        fm = label.fontMetrics()
        rect = fm.boundingRect(
            QRect(0, 0, self._inner_w, 6000), int(Qt.TextFlag.TextWordWrap), text
        )
        line_h = fm.lineSpacing()
        lines = max(1, min(max_lines, int(round(rect.height() / max(1, line_h)))))
        return lines * line_h + 2

    def _relayout(self) -> None:
        for label, max_lines in ((self.source, 3), (self.result, 16)):
            height = self._label_height(label, max_lines)
            label.setVisible(height > 0)
            if height > 0:
                label.setFixedHeight(height)
        self.divider.setVisible(self.source.isVisible() and self.result.isVisible())

        self.shortcut_box.setVisible(self._shortcuts_open)
        if self._shortcuts_open:
            self.shortcut_box.adjustSize()
            self.shortcut_box.setFixedHeight(self.shortcut_box.sizeHint().height())
        else:
            self.shortcut_box.setFixedHeight(0)

        self.card.layout().activate()
        height = max(112, min(self.card.layout().sizeHint().height(), self._max_h))
        self.card.setFixedHeight(height)
        self.setFixedSize(self._w, height + 2 * MARGIN)

    def _place(self) -> QPoint:
        anchor = self._anchor_provider()
        screen = QApplication.screenAt(anchor.center()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        w, h = self.width(), self.height()
        gap = 8

        candidates = [
            QRect(anchor.right() + gap, anchor.center().y() - h // 2, w, h),
            QRect(anchor.left() - gap - w, anchor.center().y() - h // 2, w, h),
            QRect(anchor.center().x() - w // 2, anchor.bottom() + gap, w, h),
            QRect(anchor.center().x() - w // 2, anchor.top() - gap - h, w, h),
        ]
        target = next((c for c in candidates if area.contains(c)), None)
        if target is None:
            first = candidates[0]
            x = max(area.left(), min(first.x(), area.right() - w))
            y = max(area.top(), min(first.y(), area.bottom() - h))
            target = QRect(x, y, w, h)
        return target.topLeft()

    def _refresh(self) -> None:
        self._relayout()
        target = self._place()
        self.show()
        self.raise_()
        self.move(target)
        self._restart_timer()

    def _restart_timer(self) -> None:
        if self._auto_hide > 0:
            self._hide_timer.start(self._auto_hide * 1000)

    def hide_animated(self) -> None:
        self._hide_timer.stop()
        self.hide()

    # -------------------------------------------------------------- events
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        strip_frame(int(self.winId()))
        self.visibilityChanged.emit(True)

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self.visibilityChanged.emit(False)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hide_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._restart_timer()
        super().leaveEvent(event)

    def _on_copy(self) -> None:
        QApplication.clipboard().setText(self.result.text())
        self.flash_copied()
        self.copyRequested.emit()
