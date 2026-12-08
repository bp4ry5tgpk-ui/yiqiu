"""生成「需要 Python」的源码分发包：清空 API Key，附带首次使用说明。"""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist"
TARGET = OUT / "yiqiu-source"

INCLUDE_FILES = ["start.bat", "debug.bat", "main.py", "config.json", "GUIDE.md"]
INCLUDE_DIRS = ["ui", "core", "extension"]
EXTRA = [("assets/app.ico", "assets/app.ico")]

FIRST_RUN = """译球 · 划词翻译 —— 第一次使用看这里
================================================

【1】先装运行依赖（只做一次）
    电脑上要有 Python 3.10 或更高版本（安装时记得勾选 Add Python to PATH）。
    双击「install-deps.bat」，等它跑完，看到 done 就行。

【2】启动
    双击「start.bat」。
    屏幕右侧会出现一个蓝色圆球，右下角托盘也有图标。
    （黑色命令行窗口闪一下就消失是正常的）

【3】填你自己的 API Key
    第一次启动会自动弹窗让你填 Key。步骤：
      a. 打开 https://platform.deepseek.com/api_keys 注册登录
      b. 点「创建 API Key」，复制 sk- 开头的那一串
      c. 粘进弹窗，点「保存并测试」
      d. 显示"测试通过，已保存"就成功了
    Key 只保存在本机的 config.json 里，不会发给别人。
    以后想换：右键悬浮球 → 更换 API Key。

【4】装浏览器扩展
    Edge 地址栏输入 edge://extensions
    → 左下角打开「开发人员模式」
    → 点「加载解压缩的扩展」
    → 选择本文件夹里的「extension」文件夹
    工具栏会出现「译」图标，点开显示绿点·连接正常即可。

【5】开始用
    打开英文网页 → 选中单词或句子 → 字尾出现小圆钮「译」→ 点它
    译文会在悬浮球旁边展开。

    不想装扩展也能用：选中文字后按 Alt+Q。

【常见问题】
    · 球看不见：打开「startup.log」看最后一行
    · 扩展显示"未连接"：桌面端的球没启动
    · 提示"API Key 无效"：Key 复制错了，或者已被删除
    · 提示"余额不足"：去 platform.deepseek.com 充值
    · 每个人用自己的 Key、花自己的额度，请不要把 config.json 发给别人
"""

INSTALL_BAT = """@echo off
setlocal
cd /d "%~dp0"
title YiQiu install

echo ===== YiQiu dependency install =====
echo.

where python.exe >nul 2>nul
if errorlevel 1 (
  echo   [!] python.exe not found in PATH.
  echo       Install Python 3.10+ from https://www.python.org/downloads/
  echo       Remember to tick "Add Python to PATH" during install.
  echo.
  pause
  exit /b 1
)

python -c "import sys; print('python', sys.version)"
echo.

echo Installing PySide6 and requests ...
python -m pip install --upgrade pip
python -m pip install PySide6 requests
if errorlevel 1 (
  echo.
  echo   [!] install failed. Try again with a mirror:
  echo       python -m pip install PySide6 requests -i https://pypi.tuna.tsinghua.edu.cn/simple
  echo.
  pause
  exit /b 1
)

echo.
echo ===== done =====
echo Now double click "start.bat" in this folder
echo.
pause
"""


def copy_tree() -> None:
    if TARGET.exists():
        shutil.rmtree(TARGET)
    TARGET.mkdir(parents=True)

    for name in INCLUDE_FILES:
        shutil.copy2(ROOT / name, TARGET / name)
    for name in INCLUDE_DIRS:
        shutil.copytree(
            ROOT / name,
            TARGET / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for src, dst in EXTRA:
        (TARGET / dst).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / src, TARGET / dst)

    # 配置里清空 Key，让使用者第一次启动时自己填
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    cfg["api_key"] = ""
    cfg["paused"] = False
    cfg["port"] = 8765
    cfg["ball"] = {"x": None, "y": None, "size": 56}
    (TARGET / "config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    (TARGET / "START-HERE.txt").write_text(FIRST_RUN, encoding="utf-8-sig")
    (TARGET / "install-deps.bat").write_bytes(
        INSTALL_BAT.replace("\n", "\r\n").encode("ascii")
    )


def make_zip() -> Path:
    zip_path = OUT / "yiqiu-source.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(TARGET.rglob("*")):
            zf.write(path, path.relative_to(OUT))
    return zip_path


def main() -> int:
    copy_tree()
    zip_path = make_zip()
    files = [p for p in TARGET.rglob("*") if p.is_file()]
    print(f"目录  : {TARGET}")
    print(f"文件数: {len(files)}")
    print(f"压缩包: {zip_path}  ({zip_path.stat().st_size / 1024:.0f} KB)")
    cfg = json.loads((TARGET / "config.json").read_text(encoding="utf-8"))
    print(f"api_key: {cfg['api_key']!r}  <- 必须是空")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
