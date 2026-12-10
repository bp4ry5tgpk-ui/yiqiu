"""配置读写：config.json 放在程序目录，便携、可直接手改。"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from core.paths import app_dir

ROOT = app_dir()
CONFIG_PATH = ROOT / "config.json"

DEFAULTS: dict[str, Any] = {
    "api_key": "",
    "api_base": "https://api.deepseek.com",
    "model": "deepseek-chat",
    "port": 8765,
    "paused": False,
    "mode": "text",  # text = 划词，region = 框选
    "auto_hide_seconds": 30,
    "hotkey": {"enabled": True, "combo": "Alt+Q"},
    "capture": {"hotkey": "Alt+S"},
    "ball": {
        "x": None,
        "y": None,
        "size": 56,
        "idle_hide_seconds": 12,   # 闲置多少秒后缩进屏幕边缘（0 = 不缩）
        "peek_pixels": 6,          # 缩进去后还露出来多少像素
    },
    "panel": {"width": 430, "max_height": 520},
    "cache_size": 400,
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    def __init__(self, path: Path = CONFIG_PATH) -> None:
        self.path = path
        self.data: dict[str, Any] = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.data = _merge(DEFAULTS, raw)
        except FileNotFoundError:
            self.save()
        except Exception:
            pass

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
