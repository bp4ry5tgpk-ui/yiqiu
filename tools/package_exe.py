"""把 PyInstaller 的产物组装成「免安装」分发包：双击 exe 就能用，不需要 Python。"""

from __future__ import annotations

import glob
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILT = ROOT / "dist" / "exe" / "yiqiu"
OUT = ROOT / "dist" / "yiqiu-portable"

# 用不到的东西：Qt 的 PDF/网络/SVG 模块、图片格式插件、触摸插件、
# 备用平台插件，以及没被引用的 Python 包（cryptography 只有 urllib3 的可选
# pyopenssl 后端才用；brotli/zstd 是可选的压缩后端，缺少时会自动降级）。
#
# 注意：glib-2.0-0 / iconv / charset / intl-8 必须保留——
# harfbuzz.dll 链接了 glib，删掉会导致 "导入 QtGui 时 DLL 加载失败"。
PRUNE = [
    "_internal/Qt6Pdf.dll",
    "_internal/Qt6Svg.dll",
    "_internal/Qt6Network.dll",
    "_internal/PySide6/QtNetwork*.pyd",
    "_internal/PySide6/plugins/tls",
    "_internal/PySide6/plugins/networkinformation",
    "_internal/PySide6/plugins/imageformats",
    "_internal/PySide6/plugins/iconengines",
    "_internal/PySide6/plugins/generic",
    "_internal/PySide6/plugins/platforms/qdirect2d.dll",
    "_internal/PySide6/plugins/platforms/qminimal.dll",
    "_internal/PySide6/plugins/platforms/qoffscreen.dll",
    "_internal/cryptography",
    "_internal/cryptography-*.dist-info",
    "_internal/bcrypt",
    "_internal/brotlicffi",
    "_internal/setuptools",
    "_internal/gio-2.0-0.dll",
    "_internal/gobject-2.0-0.dll",
    "_internal/gmodule-2.0-0.dll",
]


def prune(root: Path) -> tuple[int, float]:
    removed = 0
    freed = 0.0
    for pattern in PRUNE:
        for hit in glob.glob(str(root / pattern)):
            path = Path(hit)
            if path.is_dir():
                size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
                shutil.rmtree(path)
            elif path.exists():
                size = path.stat().st_size
                path.unlink()
            else:
                continue
            removed += 1
            freed += size
    return removed, freed / 1024 / 1024

FIRST_RUN = """译球 · 划词翻译（免安装版）
================================================

⚠⚠ 重要：不要只把 yiqiu.exe 拖出来！
   yiqiu.exe 只是启动器，真正的程序和 Qt 运行时都在 _internal 文件夹里。
   要换位置就整 个 文 件 夹 一起复制/剪切，exe 和 _internal 必须保持同级。
   （单独拖出 exe 会报：Failed to load Python DLL ... python314.dll）

【1】启动
    双击「yiqiu.exe」。
    屏幕右侧会出现蓝色圆球，右下角托盘也有图标。
    第一次启动稍慢（3~8 秒），之后正常。

【2】填你自己的 API Key
    第一次启动会自动弹窗，步骤：
      a. 打开 https://platform.deepseek.com/api_keys 注册登录
      b. 点「创建 API Key」，复制 sk- 开头的那一串
      c. 粘进弹窗，点「保存并测试」
      d. 显示"测试通过，已保存"就成功了
    Key 只存在本机「config.json」，不会发给别人。
    以后想换：右键悬浮球 → 更换 API Key。

【3】装浏览器扩展
    Edge 地址栏输入 edge://extensions
    → 左下角打开「开发人员模式」
    → 点「加载解压缩的扩展」
    → 选择本文件夹里的「extension」
    工具栏出现「译」图标，点开显示绿点·连接正常即可。

【4】开始用
    英文网页 → 选中单词 → 字尾出现小圆钮「译」→ 点它
    译文在悬浮球旁边展开。
    不想装扩展也能用：选中文字后按 Alt+Q。

【常见问题】
    · 球看不见：看「startup.log」最后一行
    · 双击没反应：多半被杀毒软件拦了，把文件夹加入白名单
    · 扩展显示"未连接"：桌面端的球没启动
    · 提示"API Key 无效"：Key 复制错了
    · 提示"余额不足"：去 platform.deepseek.com 充值

【说明】
    这是免安装版，不需要装 Python。
    整个文件夹可以随便挪动，但「yiqiu.exe」和「_internal」必须在一起。
"""


def main() -> int:
    if not (BUILT / "yiqiu.exe").exists():
        print(f"[!] 没找到编译产物：{BUILT / 'yiqiu.exe'}")
        print("    先跑一次 PyInstaller 打包。")
        return 1

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    # 1. exe 本体 + _internal（跳过运行时产物，避免把你的 Key/日志带出去）
    skip = {"config.json", "startup.log", "error.log", "launcher.log"}
    for item in BUILT.iterdir():
        if item.name in skip:
            continue
        target = OUT / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)

    # 2. 浏览器扩展
    shutil.copytree(ROOT / "extension", OUT / "extension")

    # 3. 裁掉用不到的模块
    count, freed = prune(OUT)
    print(f"裁掉 {count} 项，省下 {freed:.1f} MB")

    # 4. 空 Key 的配置
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    cfg["api_key"] = ""
    cfg["paused"] = False
    cfg["port"] = 8765
    cfg["ball"] = {"x": None, "y": None, "size": 56}
    (OUT / "config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 5. 说明
    (OUT / "START-HERE.txt").write_text(FIRST_RUN, encoding="utf-8-sig")

    total = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"目录: {OUT}")
    print(f"大小: {total / 1024 / 1024:.1f} MB")

    if "--no-zip" in sys.argv:
        print("跳过打包压缩包")
        return 0

    zip_path = OUT.parent / "yiqiu-portable.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(OUT.rglob("*")):
            zf.write(path, path.relative_to(OUT.parent))
    print(f"压缩包: {zip_path}  ({zip_path.stat().st_size / 1024 / 1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
