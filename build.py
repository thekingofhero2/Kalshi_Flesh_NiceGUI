# -*- coding: utf-8 -*-
"""跨平台客户端打包脚本。

PyInstaller 不支持交叉编译：必须在目标操作系统上运行本脚本。

用法：
    python build.py                # 自动识别当前系统并打包
    python build.py --clean        # 打包前清理 build/ 与 dist/
    python build.py --target linux # 显式声明目标系统（不匹配则拒绝执行）
    python build.py --no-venv      # 不使用项目 .venv，直接用当前解释器
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
SPEC_FILE = ROOT / "KalshiDesk.spec"
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"
ASSETS_DIR = ROOT / "assets"
SOURCE_ICON = ROOT / "fish_flesh.jpg"


def current_target() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("linux"):
        return "linux"
    raise SystemExit(f"暂不支持的平台：{sys.platform}")


def venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def ensure_venv(argv: list[str]) -> None:
    """优先切换到项目 .venv 解释器执行，避免污染系统环境。"""
    if "--no-venv" in argv:
        return
    vpy = venv_python()
    if not vpy.exists():
        return
    if Path(sys.executable).resolve() == vpy.resolve():
        return
    print(f"[build] 切换到虚拟环境解释器：{vpy}")
    raise SystemExit(subprocess.call([str(vpy), str(Path(__file__).resolve()), *argv]))


def ensure_dependencies() -> None:
    missing = []
    for mod in ("nicegui", "duckdb", "cryptography", "websockets", "socks"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        raise SystemExit(
            "缺少运行依赖：" + ", ".join(missing) +
            "\n请先执行：python -m pip install -r requirements.txt")


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("[build] 未检测到 PyInstaller，正在安装…")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "pyinstaller>=6.6"])


def ensure_icon_assets(target: str) -> None:
    """把 fish_flesh.jpg 转成打包所需的 assets/icon.ico（Windows/Linux/macOS EXE 通用）
    和 assets/icon.icns（macOS BUNDLE）。开发态也用 ico 作为 NiceGUI favicon。"""
    ico = ASSETS_DIR / "icon.ico"
    icns = ASSETS_DIR / "icon.icns"
    needs_ico = (not ico.exists())
    needs_icns = (target == "macos" and not icns.exists())
    if not SOURCE_ICON.exists():
        print(f"[build] 未找到 {SOURCE_ICON.name}，跳过图标生成。")
        return
    if not (needs_ico or needs_icns):
        return
    try:
        from PIL import Image
    except ImportError:
        print("[build] Pillow 未安装，跳过图标生成（可手动 pip install Pillow）。")
        return
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[build] 用 Pillow 从 {SOURCE_ICON.name} 生成图标…")
    img = Image.open(SOURCE_ICON).convert("RGBA")
    if needs_ico:
        sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        img.save(ico, format="ICO", sizes=sizes)
        print(f"[build] 生成 {ico}")
    if needs_icns:
        # icns 最低 128x128，常用 256/512/1024
        size = max(img.size)
        for target_px in (1024, 512, 256, 128):
            if size >= target_px:
                resized = img.resize((target_px, target_px), Image.LANCZOS)
                try:
                    resized.save(icns, format="ICNS")
                    print(f"[build] 生成 {icns}")
                    break
                except Exception as ex:
                    print(f"[build] icns 生成失败（{ex}），macOS BUNDLE 将使用默认图标")
                    break


def expected_artifact(target: str) -> Path:
    if target == "windows":
        return DIST_DIR / "KalshiDesk.exe"
    if target == "macos":
        return DIST_DIR / "KalshiDesk.app"
    return DIST_DIR / "KalshiDesk"


def main() -> int:
    parser = argparse.ArgumentParser(description="Kalshi Desk 跨平台打包")
    parser.add_argument("--clean", action="store_true",
                        help="打包前清理 build/ 与 dist/")
    parser.add_argument("--no-venv", action="store_true",
                        help="不使用项目 .venv")
    parser.add_argument("--target", choices=("auto", "windows", "macos", "linux"),
                        default="auto", help="目标操作系统（默认自动识别）")
    args = parser.parse_args()

    ensure_venv(sys.argv[1:])

    target = current_target()
    if args.target != "auto" and args.target != target:
        raise SystemExit(
            f"当前系统是 {target}，无法交叉编译 {args.target}。"
            "请在目标操作系统上运行本脚本。")

    if not SPEC_FILE.exists():
        raise SystemExit(f"缺少打包配置：{SPEC_FILE}")

    ensure_dependencies()
    ensure_pyinstaller()
    ensure_icon_assets(target)

    if args.clean:
        import shutil
        for d in (BUILD_DIR, DIST_DIR):
            if d.exists():
                print(f"[build] 清理 {d}")
                shutil.rmtree(d)

    cmd = [sys.executable, "-m", "PyInstaller",
           "--noconfirm", "--clean", str(SPEC_FILE)]
    print(f"[build] 平台：{target}")
    print(f"[build] 执行：{' '.join(cmd)}")
    code = subprocess.call(cmd, cwd=str(ROOT))
    if code != 0:
        return code

    artifact = expected_artifact(target)
    if not artifact.exists():
        print(f"[build] 打包结束，但未找到预期产物：{artifact}")
        return 1
    print(f"[build] 打包完成：{artifact}")
    print("[build] 首次运行会在程序同级生成 data/ 目录，用于保存 PEM 私钥与登录会话。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
