"""全局热键 + 模拟 Ctrl+C 取词（浏览器扩展的备用方案）。"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import Optional, Tuple

from PySide6.QtCore import QThread, Signal

user32 = ctypes.WinDLL("user32", use_last_error=True)

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.UINT,
]
user32.PeekMessageW.restype = wintypes.BOOL

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001

VK_CONTROL = 0x11
VK_MENU = 0x12
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002

_VK_LETTERS = {chr(code): code for code in range(0x41, 0x5B)}
_VK_FKEYS = {f"F{i}": 0x6F + i for i in range(1, 13)}
_VK_EXTRA = {"SPACE": 0x20, "ENTER": 0x0D, "TAB": 0x09, "`": 0xC0}


def parse_combo(combo: str) -> Tuple[int, Optional[int]]:
    mods = 0
    vk: Optional[int] = None
    for part in combo.replace("+", " ").split():
        low = part.strip().lower()
        if not low:
            continue
        if low == "alt":
            mods |= MOD_ALT
        elif low in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif low == "shift":
            mods |= MOD_SHIFT
        elif low in ("win", "meta"):
            mods |= MOD_WIN
        else:
            key = part.strip().upper()
            vk = _VK_LETTERS.get(key) or _VK_FKEYS.get(key) or _VK_EXTRA.get(key)
    return mods, vk


class HotkeyThread(QThread):
    triggered = Signal()
    failed = Signal(str)

    def __init__(self, combo: str, hotkey_id: int = 1, parent=None) -> None:
        super().__init__(parent)
        self.combo = combo
        self.hotkey_id = int(hotkey_id)
        self._stop = False

    def run(self) -> None:  # noqa: D102
        mods, vk = parse_combo(self.combo)
        if vk is None:
            self.failed.emit(f"快捷键格式不对：{self.combo}")
            return
        if not user32.RegisterHotKey(None, self.hotkey_id, mods | MOD_NOREPEAT, vk):
            self.failed.emit(f"快捷键 {self.combo} 被别的程序占用")
            return

        msg = wintypes.MSG()
        try:
            while not self._stop:
                if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                    if msg.message == WM_HOTKEY:
                        self.triggered.emit()
                else:
                    self.msleep(15)
        finally:
            user32.UnregisterHotKey(None, self.hotkey_id)

    def stop(self) -> None:  # noqa: D102
        self._stop = True
        self.wait(800)


def _tap(vk: int, hold: float = 0.012) -> None:
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(hold)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def send_ctrl_c() -> None:
    """先松开 Alt（热键带 Alt 时会污染组合），再发 Ctrl+C。"""
    user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.02)
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(0.012)
    _tap(VK_C)
    time.sleep(0.012)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def capture_selection_text(clipboard, wait_seconds: float = 0.9) -> str:
    """保存剪贴板 → 清空 → Ctrl+C → 读回 → 还原。返回取到的文字（可能为空）。"""
    from PySide6.QtWidgets import QApplication

    old_text = clipboard.text()
    clipboard.clear()
    send_ctrl_c()

    deadline = time.time() + wait_seconds
    text = ""
    while time.time() < deadline:
        text = (clipboard.text() or "").strip()
        if text:
            break
        QApplication.processEvents()
        time.sleep(0.02)

    if text:
        # 还原用户原来的剪贴板内容，避免"划词翻译"污染复制历史
        try:
            clipboard.setText(old_text or "")
        except Exception:
            pass
    return text
