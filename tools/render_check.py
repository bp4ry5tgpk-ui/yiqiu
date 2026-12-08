"""渲染自检：把悬浮球和面板画到 PNG，不用看屏幕。"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ui.ball import BallWindow  # noqa: E402
from ui.panel import PanelWindow  # noqa: E402

OUT = ROOT


def main() -> int:
    app = QApplication(sys.argv)

    ball = BallWindow(diameter=56)
    ball.show()
    app.processEvents()

    ball.grab().save(str(OUT / "_grab_ball.png"))

    ball.set_paused(True)
    app.processEvents()
    ball.grab().save(str(OUT / "_grab_ball_paused.png"))

    panel = PanelWindow(anchor_provider=lambda: QRect(0, 0, 56, 56), width=430, max_height=520)
    panel.show_result(
        "serendipity",
        "n. 意外发现珍奇事物的运气 / 意外之财",
        1132.0,
    )
    panel.show()
    app.processEvents()
    panel.grab().save(str(OUT / "_grab_panel.png"))

    # 预览：黑底 + 球 + 面板，方便肉眼看排版
    canvas = QPixmap(700, 420)
    canvas.fill(QColor(28, 30, 38))
    painter = QPainter(canvas)
    painter.drawPixmap(20, 20, ball.grab())
    painter.drawPixmap(140, 30, panel.grab())
    painter.end()
    canvas.save(str(OUT / "_grab_combo.png"))

    print("panel size:", panel.size().width(), "x", panel.size().height())
    print("saved previews")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
