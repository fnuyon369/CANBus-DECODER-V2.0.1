"""Titik masuk aplikasi desktop dan selftest untuk CI."""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path


def selftest(out: str | None = None) -> int:
    """Muat data sintetis, bangun jendela, render. Menulis hasil ke file; kode keluar 0 bila lolos."""
    out_path = Path(out or Path(tempfile.gettempdir()) / "bms_selftest.txt")
    try:
        from PySide6 import QtWidgets

        from ..dataset import load_recording
        from ..dbc import Dbc
        from ..paths import DEFAULT_DBC, resource_path
        from ..sample import write_sample_csv_v2
        from .main_window import MainWindow
        from .theme import QSS

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
        app.setStyleSheet(QSS)
        tmp = Path(tempfile.mkdtemp())
        dbc = Dbc.load(resource_path(DEFAULT_DBC))
        csv = tmp / "2025_01_01_080000_selftest.csv"
        write_sample_csv_v2(csv, dbc, 200, gap_after=100)
        rec = load_recording([csv], dbc)
        win = MainWindow()
        win.resize(1360, 860)
        win.show()
        win.set_recordings([rec])
        for _ in range(5):
            app.processEvents()
        shot = tmp / "selftest.png"
        assert win.grab().save(str(shot)), "grab gagal"
        assert len(rec.wide) == 200 and len(win.cell_cols) == 24, "decode tidak sesuai harapan"
        assert win.kpis["cell_delta_mv"][0].value.text() != "—", "KPI kosong"
        assert float(rec.wide["trip_km"].iloc[-1]) > 0, "jarak trip kosong"
        out_path.write_text(f"SELFTEST OK cycles={len(rec.wide)} cells={len(win.cell_cols)} gaps={len(rec.gaps)} "
                            f"trip_km={rec.wide['trip_km'].iloc[-1]:.3f}\n")
        return 0
    except Exception:
        out_path.write_text("SELFTEST FAILED\n" + traceback.format_exc())
        return 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--selftest":
        return selftest(args[1] if len(args) > 1 else None)
    os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
    from PySide6 import QtWidgets

    from .main_window import MainWindow
    from .theme import QSS

    app = QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName("CANBus Reader")
    app.setStyleSheet(QSS)
    win = MainWindow()
    if win.is_small_screen():
        win.showMaximized()                # layar kecil: pakai seluruh area kerja, tidak terpotong
    else:
        win.show()
    csvs = [a for a in args if a.lower().endswith(".csv")]
    if csvs:
        win.load_paths(csvs)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
