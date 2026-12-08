"""端到端自检：真的起一遍服务、发一次划词请求，检查悬浮球面板有没有更新。"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from main import YiQiuApp  # noqa: E402


def pump(app: QApplication, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)


def main() -> int:
    app = QApplication(sys.argv)
    window = YiQiuApp(app)
    window.start()
    pump(app, 0.5)

    port = window.server.port
    base = f"http://127.0.0.1:{port}"

    print("health:", requests.get(f"{base}/health", timeout=5).json())

    result: dict = {}

    def call() -> None:
        try:
            r = requests.post(
                f"{base}/translate",
                json={"text": "It takes two to tango."},
                timeout=40,
            )
            result["status"] = r.status_code
            result["json"] = r.json()
        except Exception as exc:  # noqa: BLE001
            result["error"] = repr(exc)

    thread = threading.Thread(target=call, daemon=True)
    thread.start()

    deadline = time.time() + 40
    while time.time() < deadline:
        text = window.panel.result.text()
        if text and text != "翻译中…":
            break
        app.processEvents()
        time.sleep(0.02)

    pump(app, 0.6)

    print("http:", result.get("status"), result.get("json") or result.get("error"))
    print("panel visible:", window.panel.isVisible())
    print("panel size:", window.panel.width(), "x", window.panel.height())
    print("panel status:", window.panel.status.text())
    print("panel source:", window.panel.source.text())
    print("panel result:", window.panel.result.text())

    # 暂停态：应该拒绝翻译
    window.toggle_paused()
    pump(app, 0.3)
    blocked = requests.post(f"{base}/translate", json={"text": "hello"}, timeout=10)
    print("paused ->", blocked.status_code, blocked.json())
    window.toggle_paused()

    window.quit()
    pump(app, 0.3)
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
