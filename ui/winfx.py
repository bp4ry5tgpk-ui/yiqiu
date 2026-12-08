"""Windows 窗口外观修正：去掉系统给无边框窗口加的边框、圆角、投影。

背景：Win11 会给顶层窗口画圆角 + 1px 边框 + 投影，即使是无边框窗口。
对一个"圆球"来说，这会变成外面套一个方框；对卡片来说是一圈浅色描边。
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

DWMWA_NCRENDERING_POLICY = 2
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_VISIBLE_FRAME_BORDER_THICKNESS = 37

DWMWNCRP_NEVER = 1
DWMWCP_DONOTROUND = 1
DWMWA_COLOR_NONE = 0xFFFFFFFE

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000

user32 = ctypes.WinDLL("user32", use_last_error=True)


def _set(hwnd: int, attr: int, value: int) -> bool:
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
        payload = ctypes.c_int(value)
        result = dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_int(attr),
            ctypes.byref(payload),
            ctypes.sizeof(payload),
        )
        return int(result) == 0
    except Exception:
        return False


def strip_frame(hwnd: int) -> dict[str, bool]:
    """禁用 DWM 对该窗口的边框/圆角/投影。返回每项是否成功，便于排查。"""
    return {
        "ncrendering": _set(hwnd, DWMWA_NCRENDERING_POLICY, DWMWNCRP_NEVER),
        "corner": _set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND),
        "border": _set(hwnd, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE),
        "frame": _set(hwnd, DWMWA_VISIBLE_FRAME_BORDER_THICKNESS, 0),
    }


def alpha_state(hwnd: int) -> str:
    """判断这个窗口现在是不是"逐像素透明"。

    - exstyle 有 WS_EX_LAYERED 且 GetLayeredWindowAttributes 失败 → 走 UpdateLayeredWindow，逐像素透明正常。
    - 有 LAYERED 且该调用成功 → 被 setWindowOpacity 降级成整体透明，背景会变实心。
    """
    try:
        ex = user32.GetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE)
        layered = bool(ex & WS_EX_LAYERED)
        color = wintypes.DWORD()
        alpha = wintypes.BYTE()
        flags = wintypes.DWORD()
        ok = user32.GetLayeredWindowAttributes(
            ctypes.c_void_p(hwnd), ctypes.byref(color), ctypes.byref(alpha), ctypes.byref(flags)
        )
        if not layered:
            return f"layered=False ex=0x{ex & 0xFFFFFFFF:X}"
        if not ok:
            return f"layered=True mode=per-pixel(ok) alpha={alpha.value}"
        return f"layered=True mode=uniform-alpha(BAD) alpha={alpha.value} flags={flags.value}"
    except Exception as exc:  # noqa: BLE001
        return f"probe-failed {exc!r}"
