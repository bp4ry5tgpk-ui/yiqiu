"""上线前体检：把服务、翻译、边界情况、扩展资源、单实例都过一遍。"""

from __future__ import annotations

import json
import sys
import shutil
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import main as app_module  # noqa: E402
from core.config import Config  # noqa: E402

PORT = 8811
BASE = f"http://127.0.0.1:{PORT}"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"{'[PASS]' if ok else '[FAIL]'}  {name}" + (f"  {detail}" if detail else ""))


def post(text, timeout=40):
    return requests.post(f"{BASE}/translate", json={"text": text}, timeout=timeout)


def main() -> int:
    cfg_path = ROOT / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["port"] = PORT
    cfg["paused"] = False
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    app = QApplication(sys.argv)
    window = app_module.YiQiuApp(app)
    window.server.port = PORT
    ok = window.server.start()
    check("服务能启动", ok, f"port={PORT}")

    try:
        # 1. 健康检查
        r = requests.get(f"{BASE}/health", timeout=5)
        check("GET /health", r.status_code == 200 and r.json().get("ok") is True, r.text[:60])

        # 2. 正常词 / 句
        r = post("serendipity")
        ok2 = r.status_code == 200 and r.json().get("translation")
        check("单词翻译", bool(ok2), r.json().get("translation", "")[:40])

        r = post("It takes two to tango.")
        check("句子翻译", r.status_code == 200, r.json().get("translation", "")[:40])

        # 3. 中文输入（应优雅处理，不应崩）
        r = post("这段话本身就是中文")
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        check("中文输入不崩", r.status_code in (200, 400, 502), f"{r.status_code} {str(body)[:50]}")

        # 4. 特殊字符 / 换行 / 引号 / emoji
        weird = 'don\'t "quote" me\nline2 — emoji 😀 & <tag>'
        r = post(weird)
        check("特殊字符", r.status_code == 200, r.json().get("translation", "")[:40])

        # 5. 空文本
        r = post("   ")
        check("空文本返回 400", r.status_code == 400, str(r.json())[:50])

        # 6. 超长文本（客户端会截断到 2000）
        r = post("word " * 1500, timeout=60)
        check("超长文本不崩", r.status_code in (200, 502), f"status={r.status_code}")

        # 7. 非法 JSON
        r = requests.post(f"{BASE}/translate", data=b"{not json", timeout=10,
                          headers={"Content-Type": "application/json"})
        check("非法 JSON 返回 400", r.status_code == 400, str(r.json())[:40])

        # 8. CORS 预检
        r = requests.options(f"{BASE}/translate", timeout=5)
        check("OPTIONS 预检", r.status_code == 200 and r.headers.get("Access-Control-Allow-Origin") == "*")

        # 9. 未知路径
        r = requests.get(f"{BASE}/nope", timeout=5)
        check("未知路径 404", r.status_code == 404)

        # 10. 并发 3 个请求
        outputs = []
        def worker(i):
            try:
                outputs.append(post(f"concurrent test {i}").status_code)
            except Exception as exc:  # noqa: BLE001
                outputs.append(repr(exc))
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        check("并发请求", outputs.count(200) == 3, str(outputs))

        # 11. 暂停态
        window.toggle_paused()
        r = post("hello")
        check("暂停返回 409", r.status_code == 409, str(r.json())[:40])
        window.toggle_paused()

        # 12. 面板内容同步
        pump(app, 1.5)
        check("卡片收到了译文", bool(window.panel.result.text()), window.panel.result.text()[:30])

        # 13. 单实例互斥
        first = app_module.acquire_single_instance()
        second = app_module.acquire_single_instance()
        check("单实例互斥", (first, second) == (True, False), f"first={first} second={second}")
    finally:
        window.server.stop()
        window.cfg.set("port", 8765)
        window.cfg.set("paused", False)
        window.cfg.save()

    # 14. 配置损坏时的兜底
    tmp_root = ROOT / "_tmp_check"
    if tmp_root.exists():
        shutil.rmtree(tmp_root, ignore_errors=True)
    tmp_root.mkdir()
    if True:
        tmp = str(tmp_root)
        bad = Path(tmp) / "config.json"
        bad.write_text("{ this is not json", encoding="utf-8")
        try:
            c = Config(bad)
            check("坏配置不崩", c.get("port") == 8765, f"port={c.get('port')}")
        except Exception as exc:  # noqa: BLE001
            check("坏配置不崩", False, repr(exc))

        missing = Path(tmp) / "nope.json"
        c = Config(missing)
        check("缺配置自动创建", missing.exists() and c.get("port") == 8765)

    # 15. 扩展资源完整性
    ext = ROOT / "extension"
    man = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))
    refs = [man["background"]["service_worker"], man["action"]["default_popup"],
            *man["content_scripts"][0]["js"], *man["icons"].values(),
            *man["action"]["default_icon"].values()]
    missing = [r for r in dict.fromkeys(refs) if not (ext / r).exists()]
    check("扩展资源齐全", not missing, str(missing))

    html = (ext / "popup.html").read_text(encoding="utf-8")
    check("popup 引用正确", 'src="popup.js"' in html)

    shutil.rmtree(ROOT / "_tmp_check", ignore_errors=True)

    # 汇总
    failed = [r for r in results if not r[1]]
    print("\n" + "=" * 50)
    print(f"共 {len(results)} 项，通过 {len(results) - len(failed)}，失败 {len(failed)}")
    for name, _, detail in failed:
        print(f"  FAIL: {name}  {detail}")
    return 1 if failed else 0


def pump(app: QApplication, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)


if __name__ == "__main__":
    raise SystemExit(main())
