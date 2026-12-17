# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for LiCeR-720+ desktop (onedir, windowed).

Build (from repo root, with the .build-venv interpreter):
    python -m PyInstaller --noconfirm packaging/licer.spec

Output: dist/LiCeR-720-Plus/LiCeR-720-Plus.exe (+ _internal/).
Bundled read-only resources (data/, crests/, assets/) land in _internal/;
licer/config.py detects the frozen build, seeds them into
%ProgramData%\\LiCeR-720+ on first run and writes all user data there.
"""
datas = [
    ("../data", "data"),
    ("../crests", "crests"),
    ("../assets", "assets"),
    ("../leagues", "leagues"),
]
binaries = []
# v1.1 trim: v1.0.00 used collect_all("PySide6") which dragged in WebEngine,
# QML, 3D, Charts... (~171 MB installer). The app only touches these modules;
# the PySide6 hooks still bundle their plugins (platforms/imageformats/etc).
hiddenimports = [
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
    "PySide6.QtSvg", "PySide6.QtNetwork", "PySide6.QtPdf",
]

a = Analysis(
    ["../run.py"],
    pathex=[".."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "matplotlib", "numpy", "pandas",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick", "PySide6.QtQml", "PySide6.QtQuick",
        "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtCharts",
        "PySide6.QtDataVisualization", "PySide6.QtMultimedia",
        "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtPositioning",
        "PySide6.QtLocation", "PySide6.QtRemoteObjects",
    ],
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
