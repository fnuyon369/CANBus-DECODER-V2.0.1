"""Widget kecil: kartu, chip status, checklist data (maks 3), diagram batang sel/suhu.""" # Ganti warna Cells
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..signals import MAX_SELECTED, SERIES
from .theme import GRAPHITE, MUTED, RED, RED_DARK, SLOT_COLORS

MAX_COLS = 7      # kolom checklist data grafik pada layar lebar


def make_card() -> QtWidgets.QFrame:
    f = QtWidgets.QFrame()
    f.setObjectName("card")
    return f


class KpiCard(QtWidgets.QFrame):
    def __init__(self, caption: str, unit: str):
        super().__init__()
        self.setObjectName("card")
        self.unit = unit
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 5)
        lay.setSpacing(0)
        self.caption = QtWidgets.QLabel(caption)
        self.caption.setStyleSheet(f"color:{MUTED};font-size:11px;")
        self.value = QtWidgets.QLabel("—")
        self.value.setObjectName("kpiValue")
        self.sub = QtWidgets.QLabel("")
        self.sub.setStyleSheet(f"color:{MUTED};font-size:10px;")
        self.sub.hide()
        for w in (self.caption, self.value, self.sub):
            lay.addWidget(w)
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)

    def set_text(self, text: str) -> None:
        self.value.setText(f"{text} {self.unit}" if text != "—" else "—")

    def set_sub(self, text: str) -> None:
        self.sub.setText(text)
        self.sub.setVisible(bool(text))


def _big(label: QtWidgets.QLabel, px: int, color: str | None = None) -> None:
    c = f"color:{color};" if color else ""
    label.setStyleSheet(f"font-family:'Consolas','JetBrains Mono','DejaVu Sans Mono',monospace;"
                        f"font-weight:700;font-size:{px}px;{c}")


class HeroCard(QtWidgets.QFrame):
    """Kartu utama: judul, nilai besar, baris keterangan, dan bar persen (opsional)."""

    def __init__(self, caption: str, px: int = 24, bar: bool = False):
        super().__init__()
        self.setObjectName("card")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 5)
        lay.setSpacing(0)
        self.caption = QtWidgets.QLabel(caption)
        self.caption.setStyleSheet(f"color:{MUTED};font-size:11px;")
        self.value = QtWidgets.QLabel("—")
        _big(self.value, px)
        self.sub = QtWidgets.QLabel("")
        self.sub.setStyleSheet(f"color:{MUTED};font-size:10px;")
        for w in (self.caption, self.value):
            lay.addWidget(w)
        self.bar = None
        if bar:
            self.bar = QtWidgets.QProgressBar()
            self.bar.setRange(0, 1000)
            self.bar.setTextVisible(False)
            self.bar.setFixedHeight(5)
            lay.addWidget(self.bar)
        lay.addWidget(self.sub)
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)

    def set(self, value: str, sub: str = "", pct: float | None = None) -> None:
        self.value.setText(value)
        self.sub.setText(sub)
        if self.bar is not None:
            self.bar.setValue(0 if pct is None or not np.isfinite(pct) else int(max(0, min(100, pct)) * 10))


class SpeedGearCard(QtWidgets.QFrame):
    """Kecepatan (kiri) dan posisi gigi P/R/N/D + mode (kanan)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 5)
        left, right = QtWidgets.QVBoxLayout(), QtWidgets.QVBoxLayout()
        left.setSpacing(0)
        right.setSpacing(0)
        cap = QtWidgets.QLabel("Speed")
        cap.setStyleSheet(f"color:{MUTED};font-size:11px;")
        self.speed = QtWidgets.QLabel("—")
        _big(self.speed, 24)
        self.sub = QtWidgets.QLabel("")
        self.sub.setStyleSheet(f"color:{MUTED};font-size:10px;")
        for w in (cap, self.speed, self.sub):
            left.addWidget(w)
        cap2 = QtWidgets.QLabel("Gear")
        cap2.setStyleSheet(f"color:{MUTED};font-size:11px;")
        cap2.setAlignment(QtCore.Qt.AlignCenter)
        self.gear = QtWidgets.QLabel("—")
        _big(self.gear, 24, RED_DARK)
        self.gear.setAlignment(QtCore.Qt.AlignCenter)
        self.mode = QtWidgets.QLabel("")
        self.mode.setStyleSheet(f"color:{MUTED};font-size:10px;")
        self.mode.setAlignment(QtCore.Qt.AlignCenter)
        for w in (cap2, self.gear, self.mode):
            right.addWidget(w)
        lay.addLayout(left, 1)
        lay.addLayout(right)
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)


class EventCard(QtWidgets.QFrame):
    """Satu peristiwa di sidebar. Tinggi mengikuti isi (tanpa tinggi tetap) sehingga tidak bertumpuk."""

    clicked = QtCore.Signal()

    def __init__(self, title: str, line2: str, color: str | None = None, enabled: bool = True, tip: str = ""):
        super().__init__()
        self.setObjectName("ev")
        self._enabled = enabled
        if color:
            self.setStyleSheet(f"QFrame#ev {{ border-left: 4px solid {color}; }}")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(8, 3, 8, 3)
        lay.setSpacing(0)
        t = QtWidgets.QLabel(title)
        t.setStyleSheet("font-size:11px;font-weight:600;")
        v = QtWidgets.QLabel(line2)
        v.setStyleSheet(f"font-size:11px;color:{MUTED};")
        lay.addWidget(t)
        lay.addWidget(v)
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        if tip:
            self.setToolTip(tip)
        if enabled:
            self.setCursor(QtCore.Qt.PointingHandCursor)
        else:
            self.setEnabled(False)

    def mouseReleaseEvent(self, e) -> None:
        if self._enabled and e.button() == QtCore.Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class Chip(QtWidgets.QLabel):
    STYLES = {
        "off": f"background:white;border:1px solid #EAD3D8;color:{MUTED};",
        "on": f"background:#FFE9EE;border:1px solid {RED_DARK};color:#8A0C25;",
        "ok": "background:#E6F5EC;border:1px solid #1F7A44;color:#14532D;",
        "bad": f"background:#FDE2E7;border:2px solid {RED_DARK};color:#8A0C25;",
    }

    def __init__(self, text: str, state: str = "off"):
        super().__init__(text)
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.set_state(state)

    def set_state(self, state: str) -> None:
        self.setStyleSheet(f"QLabel{{{self.STYLES[state]}border-radius:11px;padding:2px 10px;"
                           f"font-weight:600;font-size:11px;}}")


class SeriesChecklist(QtWidgets.QWidget):
    """Checkbox data grafik; maksimal 3 boleh tercentang. Urutan centang = urutan slot sumbu."""

    selectionChanged = QtCore.Signal(list)

    def __init__(self):
        super().__init__()
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        self._grid = grid
        self._cols = 0
        self.boxes: dict[str, QtWidgets.QCheckBox] = {}
        self.order: list[str] = []
        self.available: set[str] = {s.key for s in SERIES}
        for s in SERIES:
            cb = QtWidgets.QCheckBox(s.title)
            cb.toggled.connect(lambda checked, key=s.key: self._toggled(key, checked))
            self.boxes[s.key] = cb
        self._reflow(MAX_COLS)
        self._refresh()

    # --- jumlah kolom mengikuti lebar yang tersedia (lebar teks tergantung font/DPI sistem) ---
    def _col_width(self) -> int:
        return max(cb.sizeHint().width() for cb in self.boxes.values()) + self._grid.horizontalSpacing()

    def _reflow(self, cols: int) -> None:
        cols = max(1, min(MAX_COLS, cols))
        if cols == self._cols:
            return
        self._cols = cols
        for cb in self.boxes.values():
            self._grid.removeWidget(cb)
        for n, s in enumerate(SERIES):
            self._grid.addWidget(self.boxes[s.key], n // cols, n % cols)
        self.updateGeometry()

    def minimumSizeHint(self) -> QtCore.QSize:
        # cukup satu kolom: sisanya turun ke baris berikutnya, jadi tidak memaksa panel kanan melebar
        w = max(cb.minimumSizeHint().width() for cb in self.boxes.values())
        return QtCore.QSize(w, super().minimumSizeHint().height())

    def resizeEvent(self, e: QtGui.QResizeEvent) -> None:
        super().resizeEvent(e)
        self._reflow((e.size().width() + self._grid.horizontalSpacing()) // self._col_width())

    def selected(self) -> list[str]:
        return list(self.order)

    def set_selected(self, keys) -> None:
        for key, cb in self.boxes.items():
            cb.blockSignals(True)
            cb.setChecked(key in keys)
            cb.blockSignals(False)
        self.order = [k for k in keys if k in self.boxes][:MAX_SELECTED]
        self._refresh()
        self.selectionChanged.emit(self.selected())

    def set_available(self, keys) -> None:
        """Nonaktifkan data yang tidak ada di rekaman aktif (dan lepas centangnya)."""
        self.available = set(keys)
        for key, cb in self.boxes.items():
            if key not in self.available and cb.isChecked():
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
        self.order = [k for k in self.order if k in self.available]
        self._refresh()
        self.selectionChanged.emit(self.selected())

    def _toggled(self, key: str, checked: bool) -> None:
        if checked:
            if len(self.order) >= MAX_SELECTED:  # tolak centang ke-4
                cb = self.boxes[key]
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
                return
            self.order.append(key)
        elif key in self.order:
            self.order.remove(key)
        self._refresh()
        self.selectionChanged.emit(self.selected())

    def _refresh(self) -> None:
        full = len(self.order) >= MAX_SELECTED
        for key, cb in self.boxes.items():
            on = key in self.order
            cb.setEnabled(key in self.available and (on or not full))
            color = SLOT_COLORS[self.order.index(key)] if on else None
            cb.setStyleSheet(f"color:{color}; font-weight:700;" if color else "")


class CellBars(pg.PlotWidget):
    """Tegangan per sel (mV) pada posisi kursor; sel terendah dan tertinggi disorot.

    Jumlah sel mengikuti data (23 pada V1.1, 24 pada DBC V2.0). Sumbu Y bernilai TETAP
    (Y_MIN..Y_MAX), tidak berubah mengikuti data. Ubah konstanta di bawah untuk mengganti rentang.
    """

    Y_MIN = 2400   # mV, batas bawah tetap (juga dasar bar)
    Y_MAX = 3650   # mV, batas atas tetap
    Y_STEP = 200   # jarak label tick utama (mV)
    COLORS = ("#2CFF05", "#168002", "#25D904")   # normal, terendah, tertinggi

    def __init__(self, n_cells: int = 23, min_height: int = 0, y_step: int | None = None):
        super().__init__(background="w")
        self.n = 0
        self.y_step = y_step or self.Y_STEP
        if min_height:
            self.setMinimumHeight(min_height)
        self.setMouseEnabled(False, False)
        self.hideButtons()
        self.getPlotItem().showGrid(y=True, alpha=0.2)
        self.getViewBox().disableAutoRange(axis=pg.ViewBox.YAxis)       # sumbu Y tetap
        self.setYRange(self.Y_MIN, self.Y_MAX, padding=0)
        self.getAxis("left").setTickSpacing(major=self.y_step, minor=self.y_step / 2)
        small = QtGui.QFont()
        small.setPixelSize(10)
        for ax in ("left", "bottom"):
            self.getAxis(ax).setTickFont(small)
        self.getPlotItem().layout.setContentsMargins(0, 2, 4, 0)
        self.items: list[pg.BarGraphItem] = []
        self._set_n(n_cells)

    def _set_n(self, n: int) -> None:
        if n == self.n:
            return
        self.n = n
        self.getAxis("bottom").setTicks([[(i + 1, str(i + 1)) for i in range(n)]])
        self.setXRange(0.2, n + 0.8, padding=0)

    def set_values(self, v: np.ndarray) -> None:
        for it in self.items:
            self.removeItem(it)
        self.items = []
        if v.size == 0 or not np.isfinite(v).any():
            return
        self._set_n(len(v))
        base = self.Y_MIN
        vc = np.clip(np.nan_to_num(v, nan=base), self.Y_MIN, self.Y_MAX)  # cegah bar keluar area chart
        x = np.arange(1, len(v) + 1)
        imin, imax = int(np.nanargmin(v)), int(np.nanargmax(v))
        normal = np.ones(len(v), bool)
        normal[[imin, imax]] = False
        for mask, color in ((normal, self.COLORS[0]), (np.arange(len(v)) == imin, self.COLORS[1]),
                            (np.arange(len(v)) == imax, self.COLORS[2])):
            if mask.any():
                it = pg.BarGraphItem(x=x[mask], height=vc[mask] - base, y0=base, width=0.7, brush=color, pen=None)
                self.addItem(it)
                self.items.append(it)


class TempBars(CellBars):
    """Suhu per sensor (°C) pada posisi kursor."""

    Y_MIN, Y_MAX, Y_STEP = 0, 80, 10
    COLORS = ("#FFB020", "#B45309", "#F97316")
