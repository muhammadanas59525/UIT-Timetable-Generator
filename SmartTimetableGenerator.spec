# -*- mode: python ; coding: utf-8 -*-
"""Cross-platform PyInstaller spec for Smart University Timetable Generator.

Build on Windows:
    pyinstaller --clean SmartTimetableGenerator.spec
    -> produces dist/SmartTimetableGenerator.exe (with UIT University icon)

Build on Linux:
    pyinstaller --clean SmartTimetableGenerator.spec
    -> produces dist/SmartTimetableGenerator
"""

import sys
from pathlib import Path

block_cipher = None
ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "assets" / "logo.png"), "assets"),
    (str(ROOT / "assets" / "logo.ico"), "assets"),
    (str(ROOT / "data" / "sample_data.json"), "data"),
]

hiddenimports = [
    "PIL._tkinter_finder",
    "PIL.ImageTk",
    "dotenv",
    "reportlab.lib.colors",
    "reportlab.lib.pagesizes",
    "reportlab.lib.styles",
    "reportlab.lib.units",
    "reportlab.platypus",
]

a = Analysis(
    [str(ROOT / "src" / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

icon_path = str(ROOT / "assets" / "logo.ico") if sys.platform.startswith("win") else None

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="SmartTimetableGenerator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)
