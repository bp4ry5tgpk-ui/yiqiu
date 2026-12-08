"""程序所在目录。

打包成 exe 之后，`__file__` 指向 PyInstaller 的临时解压目录，
配置和日志必须跟着 exe 走，否则每次启动都像第一次。
"""

from __future__ import annotations

import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
