# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：跨平台（Windows / macOS / Linux）。

NiceGUI 把前端资源放在包内 static/，且 uvicorn / engineio 有大量动态导入，
所以用 collect_all 收集数据文件与子模块，避免运行时缺文件。

PyInstaller 不支持交叉编译：在哪个系统打包就得到哪个系统的产物。
- Windows：dist/KalshiDesk.exe
- macOS  ：dist/KalshiDesk.app
- Linux  ：dist/KalshiDesk
"""
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

# spec 执行时 cwd 就是项目根（build.py 以 ROOT 为 cwd 调 PyInstaller）
_ROOT = Path('.').resolve()
_ASSETS = _ROOT / "assets"

datas, binaries, hiddenimports = [], [], []
for pkg in ('nicegui', 'uvicorn', 'engineio', 'socketio', 'duckdb',
            'websockets', 'python_socks'):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

for pkg in ('nicegui', 'fastapi', 'starlette'):
    try:
        datas += copy_metadata(pkg)
    except Exception:
        pass

# 应用资源（图标与启动图）。build.py 会自动生成这两个 ico/icns。
for _fname in ("icon.ico", "icon.icns", "fish_flesh.jpg"):
    _f = _ASSETS / _fname
    if _f.exists():
        datas += [(str(_f), "assets")]

# 分享卡片前端脚本（Canvas 绘制，本地加载，不依赖外网 CDN）
_STATIC = _ROOT / "kalshi_desk" / "static"
if _STATIC.exists():
    datas += [(str(_STATIC), "kalshi_desk/static")]

hiddenimports += [
    'engineio.async_drivers.asgi',
    'engineio.async_drivers.threading',
    'uvicorn.logging',
    'uvicorn.loops.auto',
    'uvicorn.protocols.http.auto',
    'uvicorn.protocols.http.h11_impl',
    'uvicorn.protocols.websockets.auto',
    'uvicorn.lifespan.on',
    'multipart',
    'orjson',
    'lxml_html_clean',
    'socks',
    'cryptography.hazmat.primitives.asymmetric.padding',
    'cryptography.hazmat.primitives.hashes',
    'cryptography.hazmat.primitives.serialization',
]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter', 'matplotlib', 'plotly', 'altair', 'IPython', 'pytest',
        'PyQt5', 'PyQt6', 'PySide6', 'pywebview',
        # NiceGUI 可选 DataFrame 后端会牵出 polars/torch/pyarrow 等上 GB 依赖，全部排除
        'numpy', 'pandas', 'polars', 'pyarrow', 'fastparquet',
        'torch', 'torchvision', 'torchaudio', 'functorch', 'onnxruntime',
        'cv2', 'av', 'imageio', 'imageio_ffmpeg', 'sympy',
        'clickhouse_connect', 'sqlalchemy', 'psycopg2',
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

_win_icon = str(_ASSETS / "icon.ico") if (_ASSETS / "icon.ico").exists() else None
_mac_icon = str(_ASSETS / "icon.icns") if (_ASSETS / "icon.icns").exists() else None

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='KalshiDesk',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=_win_icon,
)

# macOS 额外生成可直接双击的 .app 包
if sys.platform == 'darwin':
    app = BUNDLE(
        exe,
        name='KalshiDesk.app',
        icon=_mac_icon,
        bundle_identifier='com.kalshidesk.client',
        info_plist={
            'CFBundleName': 'KalshiDesk',
            'CFBundleDisplayName': 'Kalshi Desk',
            'CFBundleShortVersionString': '1.0.0',
            'CFBundleVersion': '1.0.0',
            'NSHighResolutionCapable': True,
        },
    )
