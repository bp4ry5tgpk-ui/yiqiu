"""本地 HTTP 服务：浏览器扩展把选中的文字 POST 过来。只监听 127.0.0.1。"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from core.version import APP_VERSION

MAX_BODY = 64 * 1024
MAX_TEXT = 2000


class _ThreadedServer(ThreadingHTTPServer):
    """Windows 上 SO_REUSEADDR 会让两个进程同时绑同一端口，请求随机落到其中一个。
    这里显式关掉，端口被占时直接失败，避免"看起来正常其实连到旧进程"。"""

    allow_reuse_address = False
    daemon_threads = True


class ApiServer:
    def __init__(self, app: Any, port: int = 8765) -> None:
        self.app = app
        self.port = int(port)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    # ---- lifecycle -------------------------------------------------
    def start(self) -> bool:
        caller = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"
            server_version = "YiQiu/1.0"

            def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
                pass

            # -- helpers
            def _send(self, code: int, payload: dict | None) -> None:
                body = b"" if payload is None else json.dumps(
                    payload, ensure_ascii=False
                ).encode("utf-8")
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Access-Control-Allow-Headers", "Content-Type")
                    self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
                    self.send_header("Access-Control-Allow-Private-Network", "true")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    if body:
                        self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass

            # -- routes
            def do_OPTIONS(self) -> None:  # noqa: N802
                self._send(200, {"ok": True})

            def do_GET(self) -> None:  # noqa: N802
                if self.path.split("?")[0] in ("/health", "/ping"):
                    self._send(
                        200,
                        {
                            "ok": True,
                            "app": "译球",
                            "version": APP_VERSION,
                            "paused": caller.app.is_paused(),
                        },
                    )
                else:
                    self._send(404, {"ok": False, "error": "not_found"})

            def do_POST(self) -> None:  # noqa: N802
                if self.path.split("?")[0] != "/translate":
                    self._send(404, {"ok": False, "error": "not_found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    if length <= 0 or length > MAX_BODY:
                        self._send(400, {"ok": False, "error": "bad_request"})
                        return
                    data = json.loads(self.rfile.read(length).decode("utf-8", "replace"))
                    text = str((data or {}).get("text") or "").strip()
                except Exception:
                    self._send(400, {"ok": False, "error": "bad_json"})
                    return

                if not text:
                    self._send(400, {"ok": False, "error": "empty_text"})
                    return
                if caller.app.is_paused():
                    self._send(
                        409,
                        {"ok": False, "error": "paused", "message": "翻译球已暂停"},
                    )
                    return

                text = text[:MAX_TEXT]
                caller.app.on_loading(text)
                try:
                    translation, elapsed = caller.app.translator.translate(text)
                except Exception as exc:  # TranslationError 或意外
                    message = getattr(exc, "message", None) or str(exc) or "翻译失败"
                    caller.app.on_error(text, message)
                    self._send(
                        502, {"ok": False, "error": "translate_failed", "message": message}
                    )
                    return

                caller.app.on_translated(text, translation, elapsed)
                self._send(
                    200,
                    {
                        "ok": True,
                        "translation": translation,
                        "elapsed_ms": round(elapsed, 1),
                    },
                )

        try:
            httpd = _ThreadedServer(("127.0.0.1", self.port), Handler)
        except OSError:
            return False

        httpd.daemon_threads = True
        self._httpd = httpd
        self._thread = threading.Thread(
            target=httpd.serve_forever, name="yiqiu-http", daemon=True
        )
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None
