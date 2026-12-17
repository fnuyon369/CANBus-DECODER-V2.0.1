import os
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
# jangan menyentuh pengaturan pengguna sungguhan saat tes
os.environ["BMS_SETTINGS_PATH"] = str(Path(tempfile.mkdtemp()) / "settings.json")
