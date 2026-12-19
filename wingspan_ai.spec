# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec file for packaging Wingspan AI desktop app on Windows."""

from pathlib import Path

block_cipher = None
project_root = Path(SPECPATH)

datas = [
    (str(project_root / ".env.example"), "."),
    (str(project_root / "web_dashboard"), "web_dashboard"),
]

hiddenimports = [
    "psutil",
    "httpx",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "agent.collector",
    "agent.privacy_guardian",
    "agent.anomaly_detector",
    "agent.monitor",
    "ai_engine.provider",
    "ai_engine.diagnosis",
    "config.settings",
]

a = Analysis(
    [str(project_root / "desktop" / "main.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WingspanAI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # Windowed desktop app
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="WingspanAI",
)
