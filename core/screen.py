"""截取屏幕上的一块区域。"""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QPixmap


def grab_region(rect: QRect) -> QPixmap:
    """按全局逻辑坐标截一块屏幕（实时抓屏）。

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


def grab_full_screen() -> QPixmap:
    """把光标所在的那块屏幕整张拍下来（用于「先拍后裁」）。"""
    from PySide6.QtGui import QCursor

    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    pixmap = screen.grabWindow(0)
    if pixmap.isNull():
        raise RuntimeError("整屏截取失败")
    return pixmap


def crop_from_full(full: QPixmap, rect: QRect) -> QPixmap:
    """从整屏截图里裁出 rect（全局逻辑坐标）。

    为什么要「先拍后裁」：
        框选时屏幕上盖着一层半透明遮罩，如果等用户松开鼠标再去抓屏，
        抓到的可能是遮罩本身（变暗的画面），OCR 会一无所获。
        在遮罩出现之前先把整屏存下来，裁出来的才是真实画面。
    """
    if full.isNull():
        raise ValueError("整屏截图为空")
    if rect.width() <= 0 or rect.height() <= 0:
        raise ValueError("选框为空")

    screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
    geometry = screen.geometry()
    local = rect.translated(-geometry.topLeft())

    dpr = float(full.devicePixelRatio() or 1.0)
    x = int(round(local.x() * dpr))
    y = int(round(local.y() * dpr))
    w = max(1, int(round(local.width() * dpr)))
    h = max(1, int(round(local.height() * dpr)))

    # 越界保护：裁切区域不能超出图片
    x = max(0, min(x, full.width() - 1))
    y = max(0, min(y, full.height() - 1))
    w = min(w, full.width() - x)
    h = min(h, full.height() - y)

    return full.copy(x, y, w, h)
