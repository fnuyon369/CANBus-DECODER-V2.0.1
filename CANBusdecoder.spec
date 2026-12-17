# -*- mode: python ; coding: utf-8 -*-
# Build: pyinstaller CANBusdecoder.spec --noconfirm --clean
# Satu file .exe (lebih lambat start, lebih sering ditandai antivirus): BMS_ONEFILE=1 pyinstaller CANbusdecoder.spec
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH)
ONEFILE = os.environ.get("BMS_ONEFILE") == "1"

datas = [(str(f), "definitions") for f in sorted((ROOT / "definitions").glob("*.dbc"))]   # V2.0 + DBC lama
datas += [(str(ROOT / "assets" / "icon.ico"), "assets")]
datas += collect_data_files("pyqtgraph", excludes=["**/examples/**"])
hidden = collect_submodules("pyqtgraph", filter=lambda n: "examples" not in n and "opengl" not in n.lower() and "jupyter" not in n)

a = Analysis(
    [str(ROOT / "run_app.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "scipy", "OpenGL", "PyQt5", "PyQt6", "PySide2", "IPython", "pytest",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtSql", "PySide6.QtCharts"],
    noarchive=False,
)
pyz = PYZ(a.pure)
icon = str(ROOT / "assets" / "icon.ico") if sys.platform == "win32" else None

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="CANBusdecoder", console=False, icon=icon, upx=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CANBusdecoder", console=False, icon=icon, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="CANBusdecoder")
