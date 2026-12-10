"""截取屏幕上的一块区域。"""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QPixmap


def grab_region(rect: QRect) -> QPixmap:
    """按全局逻辑坐标截一块屏幕。

    QScreen.grabWindow 接收的是「该屏幕内的逻辑像素」，
    返回的 QPixmap 会带上 devicePixelRatio（高分屏下是 1.25 / 1.5 等）。
    """
    if rect.width() <= 0 or rect.height() <= 0:
        raise ValueError("选框为空")

    screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
    geometry = screen.geometry()
    local = rect.translated(-geometry.topLeft())

    pixmap = screen.grabWindow(
        0, local.x(), local.y(), local.width(), local.height()
    )
    if pixmap.isNull():
        raise RuntimeError("截屏失败")
    return pixmap
