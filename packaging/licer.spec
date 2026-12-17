# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for LiCeR-720+ desktop (onedir, windowed).

Build (from repo root, with the .build-venv interpreter):
    python -m PyInstaller --noconfirm packaging/licer.spec

Output: dist/LiCeR-720-Plus/LiCeR-720-Plus.exe (+ _internal/).
Bundled read-only resources (data/, crests/, assets/) land in _internal/;
licer/config.py detects the frozen build, seeds them into
%ProgramData%\\LiCeR-720+ on first run and writes all user data there.
"""
from PyInstaller.utils.hooks import collect_all

datas = [
    ("../data", "data"),
    ("../crests", "crests"),
    ("../assets", "assets"),
]
binaries = []
hiddenimports = []

_pyside_datas, _pyside_binaries, _pyside_hidden = collect_all("PySide6")
datas += _pyside_datas
binaries += _pyside_binaries
hiddenimports += _pyside_hidden

a = Analysis(
    ["../run.py"],
    pathex=[".."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LiCeR-720-Plus",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="licer_app.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="LiCeR-720-Plus",
)
