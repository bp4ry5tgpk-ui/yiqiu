"""译球 · 划词翻译（桌面悬浮球 + 浏览器图标）

用法：
    pythonw main.py        后台常驻
    python main.py         带控制台调试
    python main.py --selftest   只测 API，不开界面
"""

from __future__ import annotations

import ctypes
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from core.paths import app_dir

LOG_PATH = app_dir() / "startup.log"


def log(message: str) -> None:
    """启动日志。pythonw 没有控制台，出问题时只能靠这个文件。"""
    try:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with LOG_PATH.open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] {message}\n")
    except Exception:
        pass


log(f"boot python={sys.executable} cwd={Path.cwd()}")

try:
    from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPixmap
    from PySide6.QtWidgets import (
        QApplication,
        QDialog,
        QMenu,
        QMessageBox,
        QSystemTrayIcon,
    )

    from core.config import Config
    from core.version import APP_VERSION
    from core.hotkey import HotkeyThread, send_ctrl_c
    from core.server import ApiServer
    from core.translator import Translator
    from core.ocr import OcrError, recognize_best as ocr_recognize_best, recognize as ocr_recognize
    from core.screen import crop_from_full, grab_full_screen, grab_region
    from ui.ball import BallWindow
    from ui.panel import PanelWindow
    from ui.winfx import alpha_state
    from ui.key_dialog import KeyDialog
    from ui.selector import RegionSelector
except Exception:  # noqa: BLE001
    import traceback

    log("import failed:\n" + traceback.format_exc())
    raise

MUTEX_NAME = "YiQiuBall_SingleInstance_9F3A"

_ball_pos: QPoint | None = None


def make_icon(size: int = 64) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    rect = pixmap.rect().adjusted(2, 2, -2, -2)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor(96, 140, 255))
    gradient.setColorAt(1.0, QColor(146, 92, 246))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(rect)
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(int(size * 0.5))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor(255, 255, 255, 245))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "译")
    painter.end()
    return QIcon(pixmap)


def acquire_single_instance() -> bool:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return False
    global _ball_pos
    _ball_pos = ctypes.c_void_p(handle) if handle else None
    return True


class Bridge(QObject):
    loading = Signal(str)
    translated = Signal(str, str, float)
    failed = Signal(str, str)
    hotkeyTriggered = Signal()


class YiQiuApp(QObject):
    def __init__(self, qapp: QApplication) -> None:
        super().__init__()
        self.qapp = qapp
        self.cfg = Config()
        self.translator = Translator(
            api_key=self.cfg.get("api_key", ""),
            api_base=self.cfg.get("api_base", "https://api.deepseek.com"),
            model=self.cfg.get("model", "deepseek-chat"),
            cache_size=int(self.cfg.get("cache_size", 400)),
        )
        self.bridge = Bridge()
        self.bridge.loading.connect(self._on_loading)
        self.bridge.translated.connect(self._on_translated)
        self.bridge.failed.connect(self._on_failed)
        self.bridge.hotkeyTriggered.connect(self._on_hotkey)

        self._last: tuple[str, str, float] | None = None
        self._panel_alpha_logged = False
        self._old_clipboard = ""
        self._poll_count = 0

        self.panel = PanelWindow(
            anchor_provider=lambda: self.ball.anchor_rect(),
            width=int(self.cfg.get("panel", {}).get("width", 430)),
            max_height=int(self.cfg.get("panel", {}).get("max_height", 520)),
            auto_hide_seconds=int(self.cfg.get("auto_hide_seconds", 30)),
        )
        self.panel.set_paused(bool(self.cfg.get("paused", False)))
        self.panel.set_shortcuts(
            self.cfg.get("hotkey", {}).get("combo", "Alt+Q"),
            self.cfg.get("capture", {}).get("hotkey", "Alt+S"),
        )
        self.panel.pauseToggled.connect(self.toggle_paused)
        self.panel.closeRequested.connect(self.panel.hide_animated)

        ball_cfg = self.cfg.get("ball", {})
        self.ball = BallWindow(
            diameter=int(ball_cfg.get("size", 56)),
            idle_hide_seconds=int(ball_cfg.get("idle_hide_seconds", 12)),
            peek_pixels=int(ball_cfg.get("peek_pixels", 6)),
        )
        self.ball.clicked.connect(self._on_ball_clicked)
        self.ball.menuRequested.connect(self._show_ball_menu)
        self.ball.moved_callback = self._save_ball_pos
        self.ball.set_paused(bool(self.cfg.get("paused", False)))
        # 卡片开着的时候球不许缩走，收起后再开始倒计时
        self.panel.visibilityChanged.connect(self.ball.hold)
        self.ball.stateChanged.connect(
            lambda collapsed: log(f"ball {'collapsed' if collapsed else 'expanded'}")
        )

        # 框选翻译用的全屏遮罩
        self.selector = RegionSelector()
        self.selector.selected.connect(self._on_region_selected)
        self.selector.cancelled.connect(lambda: log("region capture cancelled"))
        self._full_screen = None      # 遮罩出现前存下的整屏截图

        # 当前模式：text = 划词，region = 框选（决定单击悬浮球干什么）
        self._mode = str(self.cfg.get("mode", "text") or "text")
        self._apply_mode()
        self.panel.modeToggleRequested.connect(self.toggle_mode)

        self.server = ApiServer(self, port=int(self.cfg.get("port", 8765)))
        self.hotkey: HotkeyThread | None = None
        self.capture_hotkey: HotkeyThread | None = None

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(25)
        self._poll_timer.timeout.connect(self._poll_clipboard)

        self._build_tray()
        self._place_ball()

    # ------------------------------------------------------------- 启动
    def start(self) -> None:
        self.ball.show()
        log(
            f"ball shown at {self.ball.geometry()} visible={self.ball.isVisible()} "
            f"{alpha_state(int(self.ball.winId()))}"
        )
        if not self.server.start():
            log(f"server port {self.server.port} busy")
            QTimer.singleShot(
                1200,
                lambda: self.tray.showMessage(
                    "译球",
                    f"端口 {self.server.port} 已被占用（可能是旧版还在跑），浏览器扩展连不上。",
                    QSystemTrayIcon.MessageIcon.Warning,
                    6000,
                ),
            )
        else:
            log(f"server listening on 127.0.0.1:{self.server.port}")
        self._setup_hotkey()
        log(f"tray visible={self.tray.isVisible()}")
        QTimer.singleShot(
            900,
            lambda: self.tray.showMessage(
                "译球已启动",
                "选中网页文字 → 点旁边的小圆钮；或按 Alt+Q。",
                QSystemTrayIcon.MessageIcon.Information,
                2600,
            ),
        )

    def _setup_hotkey(self) -> None:
        hotkey_cfg = self.cfg.get("hotkey", {})
        if hotkey_cfg.get("enabled", True):
            combo = hotkey_cfg.get("combo", "Alt+Q")
            self.hotkey = HotkeyThread(combo, 1, self)
            self.hotkey.triggered.connect(self.bridge.hotkeyTriggered.emit)
            self.hotkey.failed.connect(
                lambda msg: self.tray.showMessage(
                    "译球", msg, QSystemTrayIcon.MessageIcon.Warning, 4000
                )
            )
            self.hotkey.start()

        # 第二个热键：框选翻译
        capture_cfg = self.cfg.get("capture", {})
        combo = (capture_cfg.get("hotkey") or "").strip()
        if combo:
            self.capture_hotkey = HotkeyThread(combo, 2, self)
            self.capture_hotkey.triggered.connect(self.start_region_capture)
            self.capture_hotkey.failed.connect(
                lambda msg: self.tray.showMessage(
                    "译球", msg, QSystemTrayIcon.MessageIcon.Warning, 4000
                )
            )
            self.capture_hotkey.start()
            log(f"capture hotkey = {combo}")

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_icon(64), self)
        self.tray.setToolTip("译球 · 划词翻译")

        menu = QMenu()
        self.act_ball = menu.addAction("隐藏悬浮球")
        self.act_ball.setCheckable(True)
        self.act_ball.setChecked(True)
        self.act_ball.triggered.connect(self._toggle_ball)
        self.act_pause = menu.addAction("暂停翻译")
        self.act_pause.setCheckable(True)
        self.act_pause.setChecked(bool(self.cfg.get("paused", False)))
        self.act_pause.triggered.connect(self.toggle_paused)
        self.act_auto_hide = menu.addAction("闲置自动缩边")
        self.act_auto_hide.setCheckable(True)
        self.act_auto_hide.setChecked(
            int(self.cfg.get("ball", {}).get("idle_hide_seconds", 12)) > 0
        )
        self.act_auto_hide.triggered.connect(self.toggle_auto_hide)
        menu.addSeparator()
        menu.addAction(f"框选翻译（{self._capture_combo()}）", self.start_region_capture)
        menu.addAction("翻译剪贴板", self.translate_clipboard)
        menu.addAction("更换 API Key", self.change_key)
        menu.addAction("打开配置文件夹", self._open_config_folder)
        menu.addSeparator()
        menu.addAction("退出", self.quit)

        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _place_ball(self) -> None:
        ball_cfg = self.cfg.get("ball", {})
        x, y = ball_cfg.get("x"), ball_cfg.get("y")
        if x is None or y is None:
            area = QApplication.primaryScreen().availableGeometry()
            x = area.right() - self.ball.width() - 14
            y = area.center().y() - self.ball.height() // 2
            self.ball.move(x, y)
            return
        self.ball.move(self.ball._clamp(QPoint(int(x), int(y))))  # noqa: SLF001

    def _save_ball_pos(self, pos: QPoint) -> None:
        self.cfg.set("ball", {**self.cfg.get("ball", {}), "x": pos.x(), "y": pos.y()})
        self.cfg.save()

    def toggle_auto_hide(self, enabled: bool) -> None:
        ball_cfg = dict(self.cfg.get("ball", {}))
        ball_cfg["idle_hide_seconds"] = 12 if enabled else 0
        self.cfg.set("ball", ball_cfg)
        self.cfg.save()
        self.ball.set_auto_hide(enabled)
        if hasattr(self, "act_auto_hide"):
            self.act_auto_hide.setChecked(enabled)
        log(f"auto hide -> {enabled}")

    # --------------------------------------------------------- 服务器回调
    def is_paused(self) -> bool:
        return bool(self.cfg.get("paused", False))

    def on_loading(self, text: str) -> None:
        self.bridge.loading.emit(text)

    def on_translated(self, source: str, translation: str, elapsed_ms: float) -> None:
        self.bridge.translated.emit(source, translation, elapsed_ms)

    def on_error(self, source: str, message: str) -> None:
        self.bridge.failed.emit(source, message)

    # ------------------------------------------------------------- UI 槽
    def _on_loading(self, text: str) -> None:
        self.ball.set_busy(True)
        self.panel.show_loading(text)

    def _on_translated(self, source: str, translation: str, elapsed_ms: float) -> None:
        self.ball.set_busy(False)
        self.ball.pulse()
        self._last = (source, translation, elapsed_ms)
        self.panel.show_result(source, translation, elapsed_ms)
        if not self._panel_alpha_logged:
            self._panel_alpha_logged = True
            log(f"panel shown {alpha_state(int(self.panel.winId()))}")

    def _on_failed(self, source: str, message: str) -> None:
        self.ball.set_busy(False)
        if "已经是中文" in message:
            self.panel.show_notice(source, message)
        else:
            self.panel.show_error(source, message)

    def _on_ball_clicked(self) -> None:
        # 框选模式下，点球 = 直接开始拖框（卡片会先收起）
        if self._mode == "region":
            self.start_region_capture()
            return

        if self.panel.isVisible():
            self.panel.hide_animated()
            return
        if self._last:
            self.panel.show_result(*self._last)
        else:
            self.panel.show_welcome()

    def _apply_mode(self) -> None:
        self.panel.set_mode(self._mode)
        self.ball.set_click_action("框选" if self._mode == "region" else "展开")

    def toggle_mode(self) -> None:
        self._mode = "text" if self._mode == "region" else "region"
        self.cfg.set("mode", self._mode)
        self.cfg.save()
        self._apply_mode()
        log(f"mode -> {self._mode}")
        self.tray.showMessage(
            "译球",
            "已切到「框选」：单击悬浮球开始拖框" if self._mode == "region"
            else "已切到「划词」：单击悬浮球展开面板",
            QSystemTrayIcon.MessageIcon.Information,
            1600,
        )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._on_ball_clicked()

    def change_key(self) -> None:
        """换 Key：对话框里现场测试通过才写盘。"""
        dialog = KeyDialog(self.cfg)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.translator.update_key(dialog.key_value)
        log("api key updated by user")
        self.tray.showMessage(
            "译球", "API Key 已更新", QSystemTrayIcon.MessageIcon.Information, 1800
        )

    def _toggle_ball(self, checked: bool) -> None:
        if checked:
            self.ball.show()
            self.ball.raise_()
        else:
            self.ball.hide()
            self.panel.hide_animated()
        self.act_ball.setText("隐藏悬浮球" if checked else "显示悬浮球")

    def toggle_paused(self) -> None:
        paused = not self.is_paused()
        self.cfg.set("paused", paused)
        self.cfg.save()
        self.ball.set_paused(paused)
        self.panel.set_paused(paused)
        self.act_pause.setChecked(paused)
        if paused:
            self.ball.set_busy(False)
            self.tray.showMessage(
                "译球", "已暂停：选中文字不会再翻译", QSystemTrayIcon.MessageIcon.Information, 1800
            )

    def _show_ball_menu(self, global_pos: QPoint) -> None:
        menu = QMenu()
        act_open = menu.addAction("展开 / 收起面板")
        act_open.triggered.connect(self._on_ball_clicked)
        act_pause = menu.addAction("继续翻译" if self.is_paused() else "暂停翻译")
        act_pause.triggered.connect(self.toggle_paused)
        act_hide = menu.addAction("闲置自动缩边")
        act_hide.setCheckable(True)
        act_hide.setChecked(
            int(self.cfg.get("ball", {}).get("idle_hide_seconds", 12)) > 0
        )
        act_hide.triggered.connect(self.toggle_auto_hide)
        menu.addSeparator()
        menu.addAction(f"框选翻译（{self._capture_combo()}）", self.start_region_capture)
        menu.addAction("翻译剪贴板", self.translate_clipboard)
        menu.addAction("更换 API Key", self.change_key)
        menu.addAction("打开配置文件夹", self._open_config_folder)
        menu.addSeparator()
        menu.addAction("退出", self.quit)
        menu.exec(global_pos)

    def _capture_combo(self) -> str:
        return (self.cfg.get("capture", {}).get("hotkey") or "未设快捷键").strip()

    def _open_config_folder(self) -> None:
        import os

        os.startfile(str(app_dir()))  # noqa: S606

    # ------------------------------------------------------- 框选翻译
    def start_region_capture(self) -> None:
        """Alt+S 或菜单触发：盖上全屏遮罩，等用户拖框。"""
        if self.is_paused():
            self.ball.pulse()
            self.tray.showMessage(
                "译球", "翻译已暂停，右键悬浮球恢复",
                QSystemTrayIcon.MessageIcon.Information, 1500,
            )
            return
        if self.selector.isVisible():
            return
        self.panel.hide_animated()
        # 趁遮罩还没盖上来，先把整屏拍下来（否则抓到的会是变暗的遮罩）
        try:
            self._full_screen = grab_full_screen()
            log(
                f"pre-capture {self._full_screen.width()}x{self._full_screen.height()} "
                f"dpr={self._full_screen.devicePixelRatio()}"
            )
        except Exception as exc:  # noqa: BLE001
            self._full_screen = None
            log(f"pre-capture failed: {exc}")
        log("region capture start")
        self.selector.start()

    def _on_region_selected(self, rect: QRect) -> None:
        log(f"region selected {rect.width()}x{rect.height()} at ({rect.x()}, {rect.y()})")
        target = Path(tempfile.gettempdir()) / "yiqiu_capture.png"
        try:
            if self._full_screen is not None and not self._full_screen.isNull():
                pixmap = crop_from_full(self._full_screen, rect)
                source = "precapture"
            else:
                pixmap = grab_region(rect)
                source = "live"
            if not pixmap.save(str(target), "PNG"):
                raise RuntimeError("图片保存失败")
        except Exception as exc:  # noqa: BLE001
            self.bridge.failed.emit("", f"截屏失败：{exc}")
            return
        finally:
            self._full_screen = None

        log(f"capture {pixmap.width()}x{pixmap.height()} via {source}")
        self.bridge.loading.emit("框选区域")
        threading.Thread(target=self._ocr_worker, args=(target,), daemon=True).start()

    def _ocr_worker(self, path: Path) -> None:
        try:
            text, variant = ocr_recognize_best(path)
        except OcrError as exc:
            self.bridge.failed.emit("", exc.message)
            return
        except Exception as exc:  # noqa: BLE001
            self.bridge.failed.emit("", f"识别出错：{exc}")
            return

        if not text.strip():
            # 留一份样本，方便以后排查到底是框错了还是真没字
            keep = Path(tempfile.gettempdir()) / f"yiqiu_ocr_fail_{datetime.now():%H%M%S}.png"
            try:
                keep.write_bytes(path.read_bytes())
                log(f"ocr empty, sample kept: {keep}")
            except Exception:  # noqa: BLE001
                log("ocr empty (sample not saved)")
            path.unlink(missing_ok=True)
            self.bridge.failed.emit("框选区域", "这块区域没找到文字，换个位置试试")
            return

        path.unlink(missing_ok=True)
        log(f"ocr ok: {len(text)} chars via {variant}")
        self._translate_async(text)

    # ------------------------------------------------------- 快捷键取词
    def _on_hotkey(self) -> None:
        if self.is_paused():
            self.ball.pulse()
            self.tray.showMessage(
                "译球", "翻译已暂停，右键悬浮球恢复", QSystemTrayIcon.MessageIcon.Information, 1500
            )
            return
        self._old_clipboard = self.qapp.clipboard().text()
        self.qapp.clipboard().clear()
        self._poll_count = 0
        QTimer.singleShot(25, self._send_copy)

    def _send_copy(self) -> None:
        send_ctrl_c()
        self._poll_timer.start()

    def _poll_clipboard(self) -> None:
        self._poll_count += 1
        text = (self.qapp.clipboard().text() or "").strip()
        if not text and self._poll_count < 36:
            return
        self._poll_timer.stop()
        if text:
            self.qapp.clipboard().setText(self._old_clipboard or "")
            self._translate_async(text)
        else:
            self.ball.set_busy(False)
            self.panel.show_error("", "没取到文字：先用鼠标选中文字，再按快捷键")

    def translate_clipboard(self) -> None:
        text = (self.qapp.clipboard().text() or "").strip()
        if not text:
            self.panel.show_error("", "剪贴板是空的")
            return
        self._translate_async(text)

    def _translate_async(self, text: str) -> None:
        if self.is_paused():
            self.panel.show_error(text, "翻译已暂停")
            return
        self.bridge.loading.emit(text)

        def work() -> None:
            try:
                translation, elapsed = self.translator.translate(text)
            except Exception as exc:  # noqa: BLE001
                message = getattr(exc, "message", None) or str(exc) or "翻译失败"
                self.bridge.failed.emit(text, message)
                return
            self.bridge.translated.emit(text, translation, elapsed)

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------- 退出
    def quit(self) -> None:
        self.cfg.save()
        try:
            self.server.stop()
        except Exception:
            pass
        if self.hotkey is not None:
            self.hotkey.stop()
        if self.capture_hotkey is not None:
            self.capture_hotkey.stop()
        self.selector.hide()
        self.tray.hide()
        self.panel.hide()
        self.ball.hide()
        self.qapp.quit()


def run_selftest() -> int:
    cfg = Config()
    translator = Translator(
        api_key=cfg.get("api_key", ""),
        api_base=cfg.get("api_base", "https://api.deepseek.com"),
        model=cfg.get("model", "deepseek-chat"),
    )
    samples = ["serendipity", "It takes two to tango.", "This feature is currently unavailable."]
    for text in samples:
        try:
            translation, elapsed = translator.translate(text)
            print(f"[OK {elapsed:6.0f}ms] {text!r} -> {translation}")
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] {text!r} -> {exc}")
            return 1
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return run_selftest()

    # 诊断用：yiqiu.exe --ocr-test 图片.png 输出.txt
    # 打包后的 exe 没有控制台，只能把结果写文件
    if "--ocr-test" in sys.argv:
        idx = sys.argv.index("--ocr-test")
        image = sys.argv[idx + 1] if len(sys.argv) > idx + 1 else ""
        out = sys.argv[idx + 2] if len(sys.argv) > idx + 2 else "ocr_result.txt"
        try:
            text = ocr_recognize(image)
            Path(out).write_text(text, encoding="utf-8")
            log(f"ocr-test ok: {len(text)} chars")
            return 0
        except Exception as exc:  # noqa: BLE001
            Path(out).write_text(f"ERROR: {exc}", encoding="utf-8")
            log(f"ocr-test failed: {exc}")
            return 1

    def log_crash(exc_type, exc_value, exc_tb) -> None:
        import traceback

        try:
            path = app_dir() / "error.log"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n")
                traceback.print_exception(exc_type, exc_value, exc_tb, file=handle)
        except Exception:
            pass

    sys.excepthook = log_crash
    log("crashed-hook installed")

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("译球")
    app.setWindowIcon(make_icon(64))
    log(f"QApplication ready, screen={app.primaryScreen().geometry()}")

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("YiQiu.SelectTranslator")

    if not acquire_single_instance():
        log("another instance is running")
        QMessageBox.information(None, "译球", "译球已经在运行了，看右下角托盘或悬浮球。")
        return 0

    config = Config()
    if not (config.get("api_key") or "").strip():
        log("no api key yet -> first run dialog")
        dialog = KeyDialog(config, first_run=True)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            log("api key dialog cancelled, exiting")
            QMessageBox.information(
                None,
                "译球",
                "没有 API Key 就没法翻译，程序先退出。\n下次启动会再问你一次。",
            )
            return 0
        log("api key saved from first run dialog")

    window = YiQiuApp(app)
    log("app object ready")
    window.start()

    app.aboutToQuit.connect(window.cfg.save)
    log("event loop entering")
    code = app.exec()
    log(f"event loop exited code={code}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
