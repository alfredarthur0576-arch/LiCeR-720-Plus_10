"""Stage the LiCeR-720+ distribution for Inno Setup (Bagini-X pattern).

Builds packaging/dist/stage/LiCeR-720+/ containing:
  LiCeR-720-Plus.exe            (PyInstaller onedir output)
  _internal/...                 (bundled Python + PySide6 + data/crests/assets)
  Resources/INSTALL.md, licer_app.ico

ProgramData templates are created by the installer, not staged here.
Run after the PyInstaller build, from the repo root, with any python:
    python packaging/stage_distribution.py
"""
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist" / "LiCeR-720-Plus"
STAGE = HERE / "dist" / "stage" / "LiCeR-720+"

if not (DIST / "LiCeR-720-Plus.exe").is_file():
    raise SystemExit(f"PyInstaller output missing: {DIST} - run the spec build first")
if STAGE.exists():
    shutil.rmtree(STAGE)
shutil.copytree(DIST, STAGE, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

res = STAGE / "Resources"
res.mkdir(exist_ok=True)
shutil.copyfile(HERE / "INSTALL.md", res / "INSTALL.md")
shutil.copyfile(HERE / "licer_app.ico", res / "licer_app.ico")

total = sum(p.stat().st_size for p in STAGE.rglob("*") if p.is_file())
print(f"staged to {STAGE}  ({total / 1e6:.1f} MB)")
