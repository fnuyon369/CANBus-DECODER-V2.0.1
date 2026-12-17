"""Grafik waktu dengan hingga 3 sumbu Y (satu per data terpilih)."""
from __future__ import annotations

import os

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui

from ..signals import SERIES_BY_KEY, fmt_num
from .theme import MUTED, SLOT_COLORS

pg.setConfigOptions(antialias=True, background="w", foreground=MUTED)
DASHES = [QtCore.Qt.SolidLine, QtCore.Qt.SolidLine, QtCore.Qt.DashLine]
ANCHORS = [(0, 1), (0, 0), (1, 1)]  # label nilai: kanan-atas, kanan-bawah, kiri-atas (tidak saling menimpa)


def nice_range(lo: float, hi: float) -> tuple[float, float]:
    if not (np.isfinite(lo) and np.isfinite(hi)):
        return 0.0, 1.0
    if hi - lo < 1e-9:
        pad = max(abs(hi) * 0.02, 1.0)
        return lo - pad, hi + pad
    pad = (hi - lo) * 0.08
    return lo - pad, hi + pad


def break_gaps(x: np.ndarray, y: np.ndarray, max_dt: float) -> tuple[np.ndarray, np.ndarray]:
    """Sisipkan NaN di celah waktu supaya garis terputus, tidak disambung."""
    idx = np.nonzero(np.diff(x) > max_dt)[0] + 1
    if len(idx) == 0:
        return x, y.astype(float)
    return np.insert(x, idx, x[idx] - 0.001), np.insert(y.astype(float), idx, np.nan)


class MultiAxisChart(pg.GraphicsLayoutWidget):
    """Sumbu X = waktu; sumbu Y kiri, kanan-1, kanan-2 untuk maksimal 3 data."""

    cursorMoved = QtCore.Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setBackground("w")
        self.pi = self.addPlot(axisItems={"bottom": pg.DateAxisItem(utcOffset=0)})
        self.pi.showGrid(x=True, y=True, alpha=0.25)
        self.pi.hideButtons()
        self.main_vb = self.pi.vb
        self.main_vb.setMouseEnabled(x=True, y=False)
        self.vbs = [self.main_vb]
        self.axes = [self.pi.getAxis("left")]

        self.pi.showAxis("right")
        ax2 = self.pi.getAxis("right")
        vb2 = pg.ViewBox()
        self.pi.scene().addItem(vb2)
        ax2.linkToView(vb2)
        vb2.setXLink(self.main_vb)
        ax3 = pg.AxisItem("right")
        self.pi.layout.addItem(ax3, 2, 3)
        vb3 = pg.ViewBox()
        self.pi.scene().addItem(vb3)
        ax3.linkToView(vb3)
        vb3.setXLink(self.main_vb)
        ax3.setZValue(-10000)
        self.vbs += [vb2, vb3]
        self.axes += [ax2, ax3]
        # lapisan paling atas untuk titik dan label nilai (sumbu Y 0..1 ternormalisasi)
        self.overlay = pg.ViewBox()
        self.pi.scene().addItem(self.overlay)
        self.overlay.setXLink(self.main_vb)
        self.overlay.setYRange(0, 1, padding=0)
        for vb in (vb2, vb3, self.overlay):
            vb.setAcceptedMouseButtons(QtCore.Qt.NoButton)  # mouse tetap ke grafik utama
        self.main_vb.sigResized.connect(self._sync)
        self._ranges = [(0.0, 1.0)] * 3

        self.curves, self.dots, self.labels = [], [], []
        for k, vb in enumerate(self.vbs):
            pen = pg.mkPen(SLOT_COLORS[k], width=2, style=DASHES[k])
            c = pg.PlotDataItem(pen=pen, connect="finite", autoDownsample=True, downsampleMethod="peak",
                                clipToView=True)
            vb.addItem(c)
            d = pg.ScatterPlotItem(size=9, brush=pg.mkBrush("w"), pen=pg.mkPen(SLOT_COLORS[k], width=2))
            self.overlay.addItem(d)
            t = pg.TextItem(color=SLOT_COLORS[k], anchor=ANCHORS[k], fill=pg.mkBrush(255, 255, 255, 225),
                            border=pg.mkPen(SLOT_COLORS[k]))
            self.overlay.addItem(t)
            for item in (c, d, t):
                item.setVisible(False)
            self.curves.append(c)
            self.dots.append(d)
            self.labels.append(t)
        for ax in self.axes:
            ax.enableAutoSIPrefix(False)
            ax.setStyle(tickFont=QtGui.QFont("Segoe UI", 9))
        self.cursor = pg.InfiniteLine(angle=90, movable=True, pen=pg.mkPen("#16121A", width=1, style=QtCore.Qt.DashLine))
        self.main_vb.addItem(self.cursor, ignoreBounds=True)
        self.cursor.sigPositionChanged.connect(self._on_cursor)
        self.scene().sigMouseClicked.connect(self._on_click)

        self._x = np.empty(0)
        self._series: dict[str, np.ndarray] = {}
        self._gaps: list[tuple[float, float]] = []
        self._regions: list[pg.LinearRegionItem] = []
        self._keys: list[str] = []
        self._max_dt = 5.0
        self._sync()

    # --- data -----------------------------------------------------------
    def set_data(self, x: np.ndarray, series: dict[str, np.ndarray], gaps: list[tuple[float, float]],
                 max_dt: float = 5.0) -> None:
        self._x, self._series, self._gaps, self._max_dt = x, series, gaps, max_dt
        for r in self._regions:
            self.main_vb.removeItem(r)
        self._regions = []
        for t0, t1 in gaps:
            r = pg.LinearRegionItem(values=(t0, t1), movable=False, brush=pg.mkBrush(179, 18, 47, 28),
                                    pen=pg.mkPen(179, 18, 47, 90))
            r.setZValue(-5)
            self.main_vb.addItem(r)
            self._regions.append(r)
        if len(x):
            self.cursor.setBounds((float(x[0]), float(x[-1])))
        self.set_selection(self._keys)

    def set_selection(self, keys: list[str]) -> None:
        self._keys = list(keys)[:3]
        for k in range(3):
            visible = k < len(self._keys) and len(self._x) > 0
            self.axes[k].setVisible(visible)
            for item in (self.curves[k], self.dots[k], self.labels[k]):
                item.setVisible(visible)
            if not visible:
                continue
            sd = SERIES_BY_KEY[self._keys[k]]
            y = self._series[self._keys[k]]
            xb, yb = break_gaps(self._x, y, self._max_dt)
            self.curves[k].setData(xb, yb, connect="finite")
            lo, hi = nice_range(float(np.nanmin(y)), float(np.nanmax(y)))
            self._ranges[k] = (lo, hi)
            self.vbs[k].setYRange(lo, hi, padding=0)
            self.axes[k].setLabel(sd.title, color=SLOT_COLORS[k])
            self.axes[k].setPen(pg.mkPen(SLOT_COLORS[k]))
            self.axes[k].setTextPen(pg.mkPen(SLOT_COLORS[k]))
        self._sync()
        self._update_markers()

    # --- tampilan --------------------------------------------------------
    def set_window(self, t0: float, t1: float) -> None:
        self.main_vb.setXRange(t0, t1, padding=0)

    def window(self) -> tuple[float, float]:
        lo, hi = self.main_vb.viewRange()[0]
        return float(lo), float(hi)

    def set_cursor(self, t: float) -> None:
        self.cursor.setPos(t)

    def cursor_time(self) -> float:
        return float(self.cursor.value())

    # --- internal --------------------------------------------------------
    def _sync(self) -> None:
        rect = self.main_vb.sceneBoundingRect()
        for vb in self.vbs[1:] + [self.overlay]:
            vb.setGeometry(rect)
            vb.linkedViewChanged(self.main_vb, vb.XAxis)

    def _on_click(self, ev) -> None:
        if ev.button() == QtCore.Qt.LeftButton and self.main_vb.sceneBoundingRect().contains(ev.scenePos()):
            self.set_cursor(self.main_vb.mapSceneToView(ev.scenePos()).x())

    def _on_cursor(self) -> None:
        self._update_markers()
        self.cursorMoved.emit(self.cursor_time())

    def _update_markers(self) -> None:
        if len(self._x) == 0:
            return
        t = self.cursor_time()
        i = int(np.clip(np.searchsorted(self._x, t), 0, len(self._x) - 1))
        if i > 0 and abs(self._x[i - 1] - t) < abs(self._x[i] - t):
            i -= 1
        in_gap = abs(self._x[i] - t) > self._max_dt
        for k in range(3):
            show = k < len(self._keys) and not in_gap
            self.dots[k].setVisible(show)
            self.labels[k].setVisible(show)
            if show:
                sd = SERIES_BY_KEY[self._keys[k]]
                v = float(self._series[self._keys[k]][i])
                lo, hi = self._ranges[k]
                yn = (v - lo) / (hi - lo) if hi > lo else 0.5
                self.dots[k].setData([self._x[i]], [yn])
                self.labels[k].setText(f"{fmt_num(v, sd.decimals + 1)} {sd.unit}")
                self.labels[k].setPos(self._x[i], min(max(yn, 0.1 if k == 1 else 0.02), 0.9))
