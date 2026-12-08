"""生成一张效果预览图：假装是网页，加上悬浮球和译文卡片。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.ball import BallWindow  # noqa: E402
from ui.panel import PanelWindow  # noqa: E402

W, H = 1120, 620


def draw_fake_page(painter: QPainter) -> None:
    bg = QLinearGradient(0, 0, 0, H)
    bg.setColorAt(0.0, QColor(252, 252, 255))
    bg.setColorAt(1.0, QColor(240, 242, 249))
    painter.fillRect(0, 0, W, H, bg)

    # 顶部导航条
    painter.fillRect(0, 0, W, 54, QColor(255, 255, 255))
    painter.setPen(QColor(232, 235, 242))
    painter.drawLine(0, 54, W, 54)
    painter.setPen(QColor(90, 98, 118))
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(15)
    painter.setFont(font)
    painter.drawText(QRect(36, 0, 300, 54), Qt.AlignmentFlag.AlignVCenter, "The Quiet Art of Reading")
    painter.setPen(QColor(150, 157, 172))
    painter.setFont(font)
    painter.drawText(QRect(W - 260, 0, 220, 54), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "Sign in")

    # 标题
    title = QFont("Georgia")
    title.setPixelSize(34)
    painter.setFont(title)
    painter.setPen(QColor(30, 34, 44))
    painter.drawText(QRect(150, 96, 820, 52), Qt.AlignmentFlag.AlignLeft, "On serendipity in slow reading")

    # 正文占位线
    body = QColor(200, 205, 216)
    for i, width in enumerate([820, 780, 800, 700, 810, 640]):
        y = 186 + i * 30
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(body)
        painter.drawRoundedRect(QRect(150, y, width, 9), 4.5, 4.5)

    # 高亮被选中的一段
    painter.setBrush(QColor(196, 214, 255, 190))
    painter.drawRoundedRect(QRect(150, 366, 250, 26), 5, 5)
    painter.setPen(QColor(38, 52, 92))
    sel_font = QFont("Georgia")
    sel_font.setPixelSize(19)
    painter.setFont(sel_font)
    painter.drawText(QRect(156, 366, 300, 26), Qt.AlignmentFlag.AlignVCenter, "serendipity")

    for i, width in enumerate([560, 760, 720]):
        y = 412 + i * 30
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(body)
        painter.drawRoundedRect(QRect(150, y, width, 9), 4.5, 4.5)


def main() -> int:
    app = QApplication(sys.argv)

    canvas = QPixmap(W, H)
    canvas.fill(Qt.GlobalColor.white)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    draw_fake_page(painter)

    # 小圆钮（模拟网页里出现的那个）
    chip_x, chip_y = 412, 372
    grad = QLinearGradient(chip_x, chip_y, chip_x + 30, chip_y + 30)
    grad.setColorAt(0.0, QColor(96, 140, 255))
    grad.setColorAt(1.0, QColor(146, 92, 246))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(grad)
    painter.drawEllipse(QRect(chip_x, chip_y, 30, 30))
    chip_font = QFont("Microsoft YaHei UI")
    chip_font.setPixelSize(14)
    chip_font.setBold(True)
    painter.setFont(chip_font)
    painter.setPen(QColor(255, 255, 255))
    painter.drawText(QRect(chip_x, chip_y, 30, 30), Qt.AlignmentFlag.AlignCenter, "译")

    ball = BallWindow(diameter=56)
    ball.show()
    app.processEvents()
    ball_pix = ball.grab()
    ball.hide()

    panel = PanelWindow(anchor_provider=lambda: QRect(0, 0, 56, 56))
    panel.show_result("serendipity", "n. 意外发现珍奇事物的运气 / 意外之财", 862.0)
    panel.show()
    app.processEvents()
    panel_pix = panel.grab()
    panel.hide()

    ball_x, ball_y = W - 118, H // 2 - 38
    panel_x = ball_x - panel_pix.width() - 4
    panel_y = ball_y - panel_pix.height() // 2 + 14

    painter.drawPixmap(panel_x, panel_y, panel_pix)
    painter.drawPixmap(ball_x, ball_y, ball_pix)
    painter.end()

    out = ROOT / "assets" / "preview.png"
    canvas.save(str(out))
    print("saved", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
