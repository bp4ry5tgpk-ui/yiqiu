"""首次使用 / 更换 Key 的对话框：填 → 现场联网校验 → 存到本机 配置.json。"""

from __future__ import annotations

from typing import Tuple

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from core.translator import Translator

KEY_URL = "https://platform.deepseek.com/api_keys"

DARK_QSS = """
QDialog { background: #17191f; }
QLabel { color: #C9D0DE; }
QLabel#title { color: #F2F4FA; }
QLabel#hint  { color: #6F778A; }
QLabel#err   { color: #FF9B9B; }
QLabel#ok    { color: #6EE7A8; }
QLineEdit {
    background: #22262f; border: 1px solid #333846; border-radius: 9px;
    padding: 8px 10px; color: #EDEFF5; selection-background-color: #3B4A8A;
}
QLineEdit:focus { border-color: #6D8BFF; }
QPushButton {
    background: #262b35; border: 1px solid #333846; border-radius: 9px;
    padding: 7px 14px; color: #D7DCEA;
}
QPushButton:hover { background: #2e3440; }
QPushButton#primary { background: #5B7BFF; border-color: #5B7BFF; color: #FFFFFF; }
QPushButton#primary:hover { background: #6D8BFF; }
QPushButton#primary:disabled { background: #3a4260; border-color: #3a4260; color: #9aa3bd; }
QPushButton#link {
    background: transparent; border: none; color: #8FA6FF; padding: 0;
    text-align: left;
}
QPushButton#link:hover { color: #B6C4FF; }
"""


def validate_key(api_base: str, model: str, key: str) -> Tuple[bool, str]:
    """真的拿这个 Key 翻一句话，通过才算有效。"""
    key = (key or "").strip()
    if not key:
        return False, "还没填 Key"
    if not key.startswith("sk-"):
        return False, "DeepSeek 的 Key 通常以 sk- 开头，检查一下是不是复制错了"
    try:
        translator = Translator(api_key=key, api_base=api_base, model=model)
        translator.translate("hello")
        return True, ""
    except Exception as exc:  # noqa: BLE001
        message = getattr(exc, "message", None) or str(exc) or "校验失败"
        return False, message


class _TestThread(QThread):
    done = Signal(bool, str)

    def __init__(self, api_base: str, model: str, key: str, parent=None) -> None:
        super().__init__(parent)
        self._base = api_base
        self._model = model
        self._key = key

    def run(self) -> None:  # noqa: D102
        ok, message = validate_key(self._base, self._model, self._key)
        self.done.emit(ok, message)


class KeyDialog(QDialog):
    """纯不透明窗口，避免任何透明相关的坑。"""

    def __init__(self, config, first_run: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.cfg = config
        self.key_value = ""
        self._thread: _TestThread | None = None
        self._api_base = config.get("api_base", "https://api.deepseek.com")
        self._model = config.get("model", "deepseek-chat")

        self.setWindowTitle("译球 · DeepSeek API Key")
        self.setFixedWidth(440)
        self.setStyleSheet(DARK_QSS)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self._build(first_run)

    def _font(self, size: int, bold: bool = False) -> QFont:
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(size)
        font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        return font

    def _build(self, first_run: bool) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(10)

        title = QLabel("第一次使用，先填你自己的 API Key" if first_run else "更换 API Key")
        title.setObjectName("title")
        title.setFont(self._font(17, True))
        root.addWidget(title)

        desc = QLabel(
            "Key 只写进本机「config.json」，不会上传到任何地方；每个使用者用自己的 Key、花自己的额度。"
        )
        desc.setObjectName("hint")
        desc.setWordWrap(True)
        desc.setFont(self._font(12))
        root.addWidget(desc)

        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit.setPlaceholderText("sk-...")
        self.edit.setFont(self._font(13))
        self.edit.setMinimumHeight(36)
        self.edit.textChanged.connect(lambda _: self._set_status("", ""))
        self.edit.returnPressed.connect(self._on_submit)
        root.addWidget(self.edit)

        row = QHBoxLayout()
        self.show_btn = QPushButton("显示")
        self.show_btn.setCheckable(True)
        self.show_btn.setFont(self._font(12))
        self.show_btn.clicked.connect(self._toggle_echo)
        self.open_btn = QPushButton("去 platform.deepseek.com 创建 Key →")
        self.open_btn.setObjectName("link")
        self.open_btn.setFont(self._font(12))
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(KEY_URL)))
        row.addWidget(self.show_btn)
        row.addStretch(1)
        row.addWidget(self.open_btn)
        root.addLayout(row)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setFont(self._font(12))
        self.status.setMinimumHeight(20)
        root.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setFont(self._font(13))
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn = QPushButton("保存并测试")
        self.ok_btn.setObjectName("primary")
        self.ok_btn.setFont(self._font(13))
        self.ok_btn.setDefault(True)
        self.ok_btn.clicked.connect(self._on_submit)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.ok_btn)
        root.addLayout(buttons)

        existing = (self.cfg.get("api_key") or "").strip()
        if existing:
            self.edit.setText(existing)

    def _toggle_echo(self) -> None:
        if self.show_btn.isChecked():
            self.edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self.show_btn.setText("隐藏")
        else:
            self.edit.setEchoMode(QLineEdit.EchoMode.Password)
            self.show_btn.setText("显示")

    def _set_status(self, kind: str, text: str) -> None:
        self.status.setText(text)
        self.status.setObjectName(kind)
        self.status.setStyleSheet(
            {"err": "color: #FF9B9B;", "ok": "color: #6EE7A8;", "": "color: #8B93A5;"}.get(kind, "")
        )

    def _on_submit(self) -> None:
        key = self.edit.text().strip()
        if not key:
            self._set_status("err", "请先粘贴 Key")
            return
        self.ok_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self._set_status("", "正在联网测试这个 Key…")
        self._thread = _TestThread(self._api_base, self._model, key, self)
        self._thread.done.connect(lambda ok, msg: self._on_tested(ok, msg, key))
        self._thread.start()

    def _on_tested(self, ok: bool, message: str, key: str) -> None:
        self.ok_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)
        if not ok:
            self._set_status("err", f"测试失败：{message}")
            return
        self.cfg.set("api_key", key)
        self.cfg.set("paused", False)
        self.cfg.save()
        self.key_value = key
        self._set_status("ok", "测试通过，已保存")
        self.accept()
