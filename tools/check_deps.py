"""检查打包目录里有没有「缺 DLL」：把所有 PE 的导入表跟完整构建对比。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

try:
    import pefile
except ImportError:  # pragma: no cover
    print("需要 pefile：pip install pefile")
    raise SystemExit(1)

ROOT = Path(__file__).resolve().parent.parent
FULL = ROOT / "dist" / "exe" / "yiqiu"
CUT = ROOT / "dist" / "yiqiu-portable"


def pe_names(folder: Path) -> set[str]:
    names = set()
    for path in folder.rglob("*"):
        if path.suffix.lower() in (".dll", ".pyd", ".exe"):
            names.add(path.name.lower().replace("-", "_"))
    return names


def imports_of(path: Path) -> list[str]:
    try:
        pe = pefile.PE(str(path), fast_load=True)
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]]
        )
    except Exception:
        return []
    return [e.dll.decode().lower() for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])]


def main() -> int:
    built = FULL / "_internal"
    if not built.exists():
        print(f"找不到完整构建：{built}")
        return 1

    all_names = pe_names(built)
    cut_names = pe_names(CUT)

    problems = []
    for path in CUT.rglob("*"):
        if path.suffix.lower() not in (".dll", ".pyd", ".exe"):
            continue
        for dep in imports_of(path):
            if dep in all_names and dep not in cut_names:
                problems.append((path.relative_to(CUT), dep))

    total_full = sum(p.stat().st_size for p in FULL.rglob("*") if p.is_file()) / 1024 / 1024
    total_cut = sum(p.stat().st_size for p in CUT.rglob("*") if p.is_file()) / 1024 / 1024
    print(f"完整构建: {total_full:.1f} MB")
    print(f"裁剪后  : {total_cut:.1f} MB  (省 {total_full - total_cut:.1f} MB)")

    if problems:
        print(f"\n[!] 发现 {len(problems)} 处缺失依赖：")
        for who, dep in problems[:20]:
            print(f"    {who} 需要 {dep}")
        return 2

    print("\n[ok] 没有缺失依赖")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
