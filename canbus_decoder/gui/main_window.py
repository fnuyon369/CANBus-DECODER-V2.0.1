"""Jendela utama CANBus Reader V2.0."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6 import QtCore, QtGui, QtWidgets

from .. import __version__
from ..analysis import Event, control_rows, key_events, pack_info
from ..dataset import Recording
from ..dbc import Dbc
from ..exporter import export_csv, export_xlsx
from ..paths import DEFAULT_DBC, resource_path
from ..settings import Settings
from ..signals import (DEFAULT_SELECTION, FAULT_FLAGS, GEAR_MODE_LABEL, KPI, PRND_LABEL, SERIES, STATUS_FLAGS,
                       fmt_num)
from .chart import MultiAxisChart
from .dialogs import SettingsDialog
from .theme import GRAPHITE, ORANGE
from .widgets import (CellBars, Chip, EventCard, HeroCard, KpiCard, SeriesChecklist, SpeedGearCard, TempBars,
                      make_card)
from .worker import LoadWorker

BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
WINDOWS = [("Semua", None), ("1 jam", 3600), ("15 mnt", 900), ("5 mnt", 300)]
GAP_S = 5.0
PREF_W, PREF_H = 1480, 940      # ukuran awal yang diinginkan (dipangkas sesuai layar)
MIN_W, MIN_H = 960, 560         # batas minimum jendela (juga dipangkas sesuai layar)
EVENT_COLORS = {"discharge": GRAPHITE, "charge": ORANGE}   # warna garis kiri tombol peristiwa


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def h_label(text: str, cls: str = "h") -> QtWidgets.QLabel:
    lab = QtWidgets.QLabel(text.upper() if cls == "h" else text)
    lab.setProperty("class", cls)
    return lab


def hms(t: float) -> str:
    return pd.Timestamp(t, unit="s").strftime("%H:%M:%S")


def val(v: float, dec: int, unit: str = "") -> str:
    return "—" if not np.isfinite(v) else f"{fmt_num(v, dec)} {unit}".strip()


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, dbc_path: str | Path | None = None):
        super().__init__()
        self.setWindowTitle("CANBus DECODER Developed by Triono @2027")
        self._fitted = False
        self.setAcceptDrops(True)
        icon = resource_path("assets/icon.ico")
        if icon.exists():
            self.setWindowIcon(QtGui.QIcon(str(icon)))
        self.settings = Settings.load()
        self.dbc_path = Path(dbc_path) if dbc_path else resource_path(DEFAULT_DBC)
        self.dbc = Dbc.load(self.dbc_path)
        self.recs: list[Recording] = []
        self.rec: Recording | None = None
        self.paths: list[str] = []
        self.worker: LoadWorker | None = None
        self.x = np.empty(0)
        self.win_len: float | None = None
        self.cell_cols: list[str] = []
        self.temp_cols: list[str] = []
        self._events: list[Event] = []
        self._build()
        self.checklist.set_selected(list(DEFAULT_SELECTION))
        self._fit_to_screen()

    # ------------------------------------------------------------ geometri layar
    def _available_geometry(self) -> QtCore.QRect:
        """Area kerja layar tempat jendela berada (tanpa taskbar). Dipisah agar mudah diuji."""
        scr = self.screen() or QtGui.QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def _fit_to_screen(self) -> None:
        """Sesuaikan ukuran awal dan minimum dengan layar perangkat; jangan pernah melebihi layar."""
        ag = self._available_geometry()
        self.setMinimumSize(min(MIN_W, ag.width()), min(MIN_H, ag.height()))
        if self.isMaximized() or self.isFullScreen():
            return                         # sistem sudah memakai seluruh area kerja layar
        w, h = min(PREF_W, int(ag.width() * 0.96)), min(PREF_H, int(ag.height() * 0.94))
        self.resize(w, h)
        self.move(ag.x() + (ag.width() - w) // 2, ag.y() + (ag.height() - h) // 2)

    def is_small_screen(self) -> bool:
        ag = self._available_geometry()
        return ag.width() < 1300 or ag.height() < 760

    def showEvent(self, e: QtGui.QShowEvent) -> None:
        super().showEvent(e)
        if not self._fitted:
            self._fitted = True
            self._fit_to_screen()          # layar sebenarnya baru diketahui saat jendela ditampilkan
            handle = self.windowHandle()
            if handle is not None:
                handle.screenChanged.connect(self._on_screen_changed)

    def _on_screen_changed(self, _screen) -> None:
        """Dipindah ke monitor lain: batasi ukuran ke area kerja monitor itu (kecuali sedang maksimal)."""
        if self.isMaximized() or self.isFullScreen():
            return
        ag = self._available_geometry()
        self.setMinimumSize(min(MIN_W, ag.width()), min(MIN_H, ag.height()))
        self.resize(min(self.width(), ag.width()), min(self.height(), ag.height()))
        self.move(min(max(self.x(), ag.x()), ag.right() - self.width()),
                  min(max(self.y(), ag.y()), ag.bottom() - self.height()))

    # ------------------------------------------------------------ UI
    def _build(self) -> None:
        root = QtWidgets.QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QtWidgets.QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_bar())
        body = QtWidgets.QHBoxLayout()
        body.setSpacing(0)
        body.addWidget(self._build_side())
        body.addWidget(self._build_main(), 1)
        outer.addLayout(body, 1)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedWidth(160)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().showMessage("Buka file CSV CAN Recorder (atau seret file ke jendela ini).")

    def _build_bar(self) -> QtWidgets.QFrame:
        bar = QtWidgets.QFrame()
        bar.setObjectName("bar")
        bar.setFixedHeight(46)
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(16, 0, 16, 0)
        title = QtWidgets.QLabel(f"CANBus DECODER V2.0.1")
        # Atur jenis huruf, ukuran, dan ketebalan khusus untuk judul ini:
        title.setStyleSheet("font-family: 'Segoe UI'; font-size: 16px; font-weight: bold;")
        self.btn_open = QtWidgets.QPushButton("Buka CSV…")
        self.btn_dbc = QtWidgets.QPushButton("Muat DBC…")
        self.btn_export = QtWidgets.QPushButton("Ekspor…")
        self.btn_export.setEnabled(False)
        self.btn_settings = QtWidgets.QPushButton("Setting…")
        self.bar_info = QtWidgets.QLabel("")
        for w in (title, self.btn_open, self.btn_dbc, self.btn_export, self.btn_settings):
            lay.addWidget(w)
        lay.addStretch(1)
        lay.addWidget(self.bar_info)
        self.btn_open.clicked.connect(self.open_csv)
        self.btn_dbc.clicked.connect(self.load_dbc)
        self.btn_export.clicked.connect(self.export)
        self.btn_settings.clicked.connect(self.open_settings)
        return bar

    def _build_side(self) -> QtWidgets.QFrame:
        side = QtWidgets.QFrame()
        side.setObjectName("side")
        side.setFixedWidth(250)
        lay = QtWidgets.QVBoxLayout(side)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(4)
        lay.addWidget(h_label("Recording"))
        self.rec_list = QtWidgets.QListWidget()
        self.rec_list.setWordWrap(True)
        self.rec_list.setTextElideMode(QtCore.Qt.ElideNone)
        self.rec_list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.rec_list.currentRowChanged.connect(self._select)
        lay.addWidget(self.rec_list)
        lay.addWidget(h_label("Signal Definition"))
        self.dbc_label = h_label("", "m")
        lay.addWidget(self.dbc_label)
        lay.addWidget(h_label("Sumber data"))
        src = QtWidgets.QPushButton("File CSV (aktif)")
        src.setObjectName("primary")
        live = QtWidgets.QPushButton("Live CAN USB (Under Development)")
        live.setEnabled(False)
        lay.addWidget(src)
        lay.addWidget(live)
        lay.addWidget(h_label("Unknown ID DBC"))
        self.unk_label = h_label("", "m")
        lay.addWidget(self.unk_label)
        lay.addWidget(h_label("Events"))
        hint = h_label("Klik untuk lompat ke titik di grafik", "m")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.ev_host = QtWidgets.QWidget()
        self.ev_host.setObjectName("evHost")
        self.ev_host.setStyleSheet("QWidget#evHost { background: transparent; }")
        self.ev_box = QtWidgets.QVBoxLayout(self.ev_host)
        self.ev_box.setContentsMargins(0, 0, 0, 0)
        self.ev_box.setSpacing(4)
        self.ev_box.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.ev_host)
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setMinimumHeight(90)
        lay.addWidget(scroll, 1)
        self._refresh_side_labels()
        return side

    def _build_main(self) -> QtWidgets.QWidget:
        inner = QtWidgets.QWidget()
        inner.setObjectName("root")
        lay = QtWidgets.QVBoxLayout(inner)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(6)
        self.warn_label = QtWidgets.QLabel("")
        self.warn_label.setObjectName("warn")
        self.warn_label.setWordWrap(True)
        self.warn_label.hide()
        lay.addWidget(self.warn_label)
        # chip status (bungkus scroll horizontal agar tidak memaksa jendela melebar)
        chip_host = QtWidgets.QWidget()
        chip_host.setStyleSheet("background: transparent;")
        chips = QtWidgets.QHBoxLayout(chip_host)
        chips.setContentsMargins(0, 0, 0, 0)
        chips.setSpacing(6)
        self.chip_all = Chip("Belum ada data", "off")
        chips.addWidget(self.chip_all)
        self.chips = {sig: Chip(label) for sig, label in STATUS_FLAGS}
        for c in self.chips.values():
            chips.addWidget(c)
        chips.addStretch(1)

        chip_scroll = QtWidgets.QScrollArea()
        chip_scroll.setWidgetResizable(True)
        chip_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        chip_scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        chip_scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        chip_scroll.setWidget(chip_host)
        chip_scroll.setFixedHeight(chip_host.sizeHint().height() + 4)
        lay.addWidget(chip_scroll)

      
        # kartu utama (kompak)
        hero = QtWidgets.QHBoxLayout()
        hero.setSpacing(8)
        self.hero_speed = SpeedGearCard()
        self.hero_soc = HeroCard("SOC", 22, bar=True)
        self.hero_pow = HeroCard("Power", 22)
        hero.addWidget(self.hero_speed, 13)
        hero.addWidget(self.hero_soc, 10)
        hero.addWidget(self.hero_pow, 10)
        lay.addLayout(hero)
        # KPI (kompak)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.kpis = {}
        for name, unit, col, dec in KPI:
            card = KpiCard(name, unit)
            card.setMinimumWidth(0)
            self.kpis[col] = (card, dec)
            row.addWidget(card, 1)
        lay.addLayout(row)
        # tab: sisa ruang vertikal seluruhnya untuk grafik
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Expanding)
        self.tabs.addTab(self._build_chart_tab(), "Grafik")
        self.tabs.addTab(self._build_cells_tab(), "Cells && Temp")
        self.ctl_table = self._table(["Pesan", "Sinyal", "Nilai", "Arti", "Satuan"])
        self.tabs.addTab(self._wrap_note(self.ctl_table, "Nilai terakhir di rekaman (baca-saja). "
                                         "Aplikasi tidak mengirim perintah ke kendaraan."), "EV Control")
        self.pack_form = QtWidgets.QFormLayout()
        self.tabs.addTab(self._build_pack_tab(), "Info pack")
        self.gap_table = self._table(["Mulai", "Selesai", "Durasi (detik)"])
        self.gap_table.cellDoubleClicked.connect(self._gap_jump)
        self.tabs.addTab(self.gap_table, "Celah")
        self.id_table = self._table(["CAN ID", "Frame", "Periode (ms)", "DLC", "Contoh data", "Didekode DBC"])
        self.tabs.addTab(self.id_table, "ID mentah")
        lay.addWidget(self.tabs, 1)
        # layar sempit: bar gulir menggantikan pemotongan; layar lega: grafik melebar mengisi ruang
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setWidget(inner)
        return scroll

    @staticmethod
    def _table(headers: list[str]) -> QtWidgets.QTableWidget:
        t = QtWidgets.QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setStretchLastSection(True)
        t.verticalHeader().hide()
        return t

    @staticmethod
    def _wrap_note(widget: QtWidgets.QWidget, note: str) -> QtWidgets.QWidget:
        host = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(host)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.addWidget(h_label(note, "m"))
        lay.addWidget(widget, 1)
        return host

    def _build_pack_tab(self) -> QtWidgets.QWidget:
        host = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(host)
        lay.setContentsMargins(0, 8, 0, 0)
        card = make_card()
        card.setLayout(self.pack_form)
        self.pack_form.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(card)
        lay.addStretch(1)
        return host

    def _build_cells_tab(self) -> QtWidgets.QWidget:
        host = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(host)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(12)
        c1, c2 = make_card(), make_card()
        l1, l2 = QtWidgets.QVBoxLayout(c1), QtWidgets.QVBoxLayout(c2)
        self.cell_title_big = QtWidgets.QLabel("Voltage Cells (mV) pada kursor")
        self.cell_title_big.setStyleSheet("font-weight:700;")
        self.cells_big = CellBars(min_height=110, y_step=200)
        l1.addWidget(self.cell_title_big)
        l1.addWidget(self.cells_big, 1)
        t2 = QtWidgets.QLabel("Battery Temp (°C) pada kursor")
        t2.setStyleSheet("font-weight:700;")
        self.temps_big = TempBars(6, min_height=80)
        l2.addWidget(t2)
        l2.addWidget(self.temps_big, 1)
        self.res_note = h_label("", "m")
        self.res_note.setWordWrap(True)
        lay.addWidget(c1, 3)
        lay.addWidget(c2, 2)
        lay.addWidget(self.res_note)
        return host

    def _build_chart_tab(self) -> QtWidgets.QWidget:
        tab = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(tab)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(6)
        card = make_card()
        cl = QtWidgets.QVBoxLayout(card)
        cl.setContentsMargins(10, 6, 10, 6)
        cl.setSpacing(4)
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(6)
        title = QtWidgets.QLabel("Timeframe Graph")
        title.setStyleSheet("font-size:13px;font-weight:700;")
        self.count_label = h_label("", "m")
        self.hint_label = h_label("", "m")
        self.cursor_label = h_label("", "m")
        self.cursor_label.setStyleSheet("font-weight:600;")
        for lb in (self.count_label, self.hint_label, self.cursor_label):
            lb.setMinimumWidth(1)      # boleh menyusut (teks terpotong) daripada memaksa panel melebar
        head.addWidget(title)
        head.addWidget(self.count_label)
        head.addWidget(self.hint_label)
        head.addStretch(1)
        head.addWidget(self.cursor_label)
        head.addSpacing(10)
        head.addWidget(h_label("Timeframe", "m"))
        self.tf_group = QtWidgets.QButtonGroup(self)
        for i, (label, length) in enumerate(WINDOWS):
            b = QtWidgets.QPushButton(label)
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, ln=length: self._set_timeframe(ln))
            self.tf_group.addButton(b)
            head.addWidget(b)
        self.btn_prev = QtWidgets.QPushButton("◀")
        self.btn_next = QtWidgets.QPushButton("▶")
        self.btn_prev.clicked.connect(lambda: self._pan(-1))
        self.btn_next.clicked.connect(lambda: self._pan(1))
        head.addWidget(self.btn_prev)
        head.addWidget(self.btn_next)
        cl.addLayout(head)
        self.checklist = SeriesChecklist()
        self.checklist.selectionChanged.connect(self._on_selection)
        cl.addWidget(self.checklist)
        self.chart = MultiAxisChart()
        self.chart.setMinimumHeight(150)
        self.chart.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.chart.cursorMoved.connect(self._on_cursor)
        cl.addWidget(self.chart, 1)
        lay.addWidget(card, 1)

        # panel sel kecil seperti V1.1 (Peristiwa sudah pindah ke sidebar) + ringkasan sel di sebelahnya
        bottom = QtWidgets.QHBoxLayout()
        bottom.setSpacing(8)
        c1 = make_card()
        l1 = QtWidgets.QVBoxLayout(c1)
        l1.setContentsMargins(10, 4, 10, 4)
        l1.setSpacing(0)
        self.cell_title = QtWidgets.QLabel("Voltage Cells (mV) Cursor Indicator")
        self.cell_title.setStyleSheet("font-size:12px;font-weight:700;")
        self.cells = CellBars(y_step=400)
        l1.addWidget(self.cell_title)
        l1.addWidget(self.cells, 1)
        c2 = make_card()
        l2 = QtWidgets.QGridLayout(c2)
        l2.setContentsMargins(12, 6, 12, 6)
        l2.setVerticalSpacing(2)
        t2 = QtWidgets.QLabel("Summary Battery Cells")
        t2.setStyleSheet("font-size:12px;font-weight:700;")
        l2.addWidget(t2, 0, 0, 1, 2)
        self.sum_vals: dict[str, QtWidgets.QLabel] = {}
        for r, (key, label) in enumerate((("min", "Lowest VCell"), ("max", "Highest VCell"), ("avg", "Average"),
                                          ("diff", "Diff Voltage")), start=1):
            name = h_label(label, "m")
            v = QtWidgets.QLabel("—")
            v.setStyleSheet("font-size:12px;font-weight:600;")
            l2.addWidget(name, r, 0)
            l2.addWidget(v, r, 1)
            self.sum_vals[key] = v
        l2.setRowStretch(5, 1)
        bottom.addWidget(c1, 3)
        bottom.addWidget(c2, 2)
        holder = QtWidgets.QWidget()
        holder.setLayout(bottom)
        bottom.setContentsMargins(0, 0, 0, 0)
        holder.setFixedHeight(118)
        lay.addWidget(holder)
        return tab

    # ------------------------------------------------------------ memuat data
    def dragEnterEvent(self, e: QtGui.QDragEnterEvent) -> None:
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(".csv") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e: QtGui.QDropEvent) -> None:
        self.load_paths([u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(".csv")])

    def open_csv(self) -> None:
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Pilih file CSV CAN Recorder", "", "CSV (*.csv)")
        self.load_paths(files)

    def load_dbc(self) -> None:
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Pilih file DBC", "", "DBC (*.dbc)")
        if not f:
            return
        try:
            self.dbc, self.dbc_path = Dbc.load(f), Path(f)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "DBC tidak bisa dibaca", str(e))
            return
        if self.paths:
            self.load_paths(self.paths)        # label sidebar diperbarui setelah pemuatan selesai
        else:
            self._refresh_side_labels()

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec():
            self.settings = dlg.values()
            self.settings.save()
            if self.paths:
                self.load_paths(self.paths)     # kecepatan/trip dihitung saat memuat

    def load_paths(self, paths: list[str]) -> None:
        if not paths or (self.worker and self.worker.isRunning()):
            return
        self.paths = list(paths)
        self.progress.show()
        for b in (self.btn_open, self.btn_dbc, self.btn_export, self.btn_settings):
            b.setEnabled(False)
        self.statusBar().showMessage(f"Membaca {len(paths)} file…")
        self.worker = LoadWorker(self.paths, self.dbc, self.settings, self)
        self.worker.done.connect(self._loaded)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _finish_loading(self) -> None:
        self.progress.hide()
        self.btn_open.setEnabled(True)
        self.btn_dbc.setEnabled(True)
        self.btn_settings.setEnabled(True)
        self.btn_export.setEnabled(self.rec is not None)

    def _loaded(self, recs: list) -> None:
        self._finish_loading()
        self.set_recordings(recs)

    def _failed(self, msg: str) -> None:
        self._finish_loading()
        self.statusBar().showMessage("Gagal membaca file.")
        QtWidgets.QMessageBox.critical(self, "Gagal membaca file", msg)

    # ------------------------------------------------------------ data -> tampilan
    def set_recordings(self, recs: list[Recording]) -> None:
        self.recs = recs
        self.rec_list.blockSignals(True)
        self.rec_list.clear()
        for n, r in enumerate(recs):
            s, e = r.start, r.end
            item = QtWidgets.QListWidgetItem(
                f"{chr(65 + n)} · {s.day} {BULAN[s.month - 1]} {s.year}\n"
                f"{s:%H:%M}–{e:%H:%M}\n{fmt_int(len(r.wide))} siklus · {len(r.files)} file")
            item.setSizeHint(QtCore.QSize(200, 70))
            self.rec_list.addItem(item)
        self.rec_list.setFixedHeight(min(78 * max(len(recs), 1) + 6, 200))
        self.rec_list.blockSignals(False)
        self.bar_info.setText(f"{len(recs)} rekaman · {self.dbc_path.name}")
        if recs:
            self.rec_list.setCurrentRow(0)
            self._select(0)

    def _select(self, i: int) -> None:
        if i < 0 or i >= len(self.recs):
            return
        self.rec = rec = self.recs[i]
        w = rec.wide
        self.x = w["time"].to_numpy().astype("datetime64[ns]").astype(np.int64) / 1e9
        series = {s.key: w[s.column].to_numpy(float) for s in SERIES if s.column in w.columns}
        gaps = [(pd.Timestamp(g.start).value / 1e9, pd.Timestamp(g.end).value / 1e9)
                for g in rec.gaps.itertuples(index=False)]
        self.cell_cols = [c for c in w.columns if re.fullmatch(r"cell_\d\d", c)]
        self.temp_cols = [c for c in w.columns if re.fullmatch(r"temp_\d", c)]
        self.chart.set_data(self.x, series, gaps, GAP_S)
        self.checklist.set_available(series.keys())
        if not self.checklist.selected():
            self.checklist.set_selected([k for k in DEFAULT_SELECTION if k in series])
        self.chart.set_selection([k for k in self.checklist.selected() if k in series])
        self._set_timeframe(self.win_len)
        self.chart.set_cursor(float(self.x[len(self.x) // 2]))
        self._on_cursor(self.chart.cursor_time())
        self._fill_events(key_events(rec))
        self._fill_tables(rec)
        self._refresh_side_labels()
        self.warn_label.setVisible(bool(rec.warnings))
        self.warn_label.setText("⚠ " + " ".join(rec.warnings))
        self.res_note.setText(self._resolution_note(w))
        self.btn_export.setEnabled(True)
        self.statusBar().showMessage(
            f"{fmt_int(rec.total_frames)} frame · {fmt_int(len(w))} siklus · cakupan DBC {rec.coverage:.0%}")

    def _resolution_note(self, w: pd.DataFrame) -> str:
        if not self.cell_cols:
            return ""
        v = np.unique(np.round(w[self.cell_cols].to_numpy(float).ravel()[:60000]))
        v = v[np.isfinite(v)]
        step = float(np.diff(v).min()) if len(v) > 1 else 0.0
        if step >= 5:
            return (f"Resolusi tegangan sel pada DBC ini ±{step:.0f} mV, sehingga selisih tegangan sel "
                    f"tampil dalam kelipatan {step:.0f} mV.")
        return ""

    def _fill_events(self, events: list[Event]) -> None:
        self._events = events
        while self.ev_box.count() > 1:
            old = self.ev_box.takeAt(0).widget()
            if old is not None:
                old.hide()
                old.setParent(None)                # lepas segera agar tidak tergambar tumpang tindih
                old.deleteLater()
        for k, e in enumerate(events):
            line2 = e.value if e.key.startswith("gap") else \
                e.value + (f"  ·  {pd.Timestamp(e.time):%H:%M:%S}" if e.time is not None else "")
            card = EventCard(e.label, line2, EVENT_COLORS.get(e.key), enabled=e.time is not None, tip=e.detail)
            card.clicked.connect(lambda ev=e: self._goto(ev.time))
            self.ev_box.insertWidget(k, card)

    def _goto(self, ts) -> None:
        if ts is None or len(self.x) == 0:
            return
        self.chart.set_cursor(pd.Timestamp(ts).value / 1e9)
        self._set_timeframe(self.win_len)      # pusatkan jendela pada kursor bila timeframe dipilih
        self.tabs.setCurrentIndex(0)

    def _gap_jump(self, row: int, _col: int) -> None:
        if self.rec is not None and row < len(self.rec.gaps):
            self._goto(self.rec.gaps.iloc[row]["start"])

    def _fill_tables(self, rec: Recording) -> None:
        self.gap_table.setRowCount(len(rec.gaps))
        for r, g in enumerate(rec.gaps.itertuples(index=False)):
            for c, v in enumerate((f"{g.start:%d/%m/%Y %H:%M:%S}", f"{g.end:%d/%m/%Y %H:%M:%S}", fmt_num(g.duration_s, 1))):
                self.gap_table.setItem(r, c, QtWidgets.QTableWidgetItem(v))
        st = rec.id_stats.sort_values("id")
        self.id_table.setRowCount(len(st))
        for r, row in enumerate(st.itertuples(index=False)):
            vals = (row.id_hex, fmt_int(int(row.frames)), fmt_num(row.mean_period_ms, 1), row.dlc, row.sample,
                    "Ya" if row.known else "Tidak (belum ada definisi)")
            for c, v in enumerate(vals):
                self.id_table.setItem(r, c, QtWidgets.QTableWidgetItem(str(v)))
        self.id_table.resizeColumnsToContents()
        rows = control_rows(rec, self.dbc)
        self.ctl_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                self.ctl_table.setItem(r, c, QtWidgets.QTableWidgetItem(str(v)))
        self.ctl_table.resizeColumnsToContents()
        while self.pack_form.rowCount():
            self.pack_form.removeRow(0)
        for label, value in pack_info(rec):
            self.pack_form.addRow(label, QtWidgets.QLabel(value))

    def _refresh_side_labels(self) -> None:
        n_msg = len(self.dbc.messages)
        if self.rec is None:
            self.dbc_label.setText(f"{self.dbc_path.name}\n{n_msg} pesan didefinisikan")
            self.unk_label.setText("—")
            return
        s = self.rec.id_stats
        known = int(s["known"].sum())
        self.dbc_label.setText(f"{self.dbc_path.name}\n{known} dari {n_msg} pesan muncul · {len(self.cell_cols)} sel\n"
                               f"Cakupan frame: {self.rec.coverage:.0%}")
        unk = s[~s["known"]]
        pct = unk["frames"].sum() / max(s["frames"].sum(), 1)
        self.unk_label.setText(f"{len(unk)} ID · {pct:.0%} frame\nTampil mentah di tab “ID mentah”")

    # ------------------------------------------------------------ interaksi
    def _on_selection(self, keys: list) -> None:
        n = len(keys)
        self.count_label.setText(f"{n}/3 data dipilih")
        self.hint_label.setText("· Max Select 3 Data Option" if n >= 3 else "")
        self.chart.set_selection([k for k in keys if k in self.chart._series])

    def _set_timeframe(self, length: float | None) -> None:
        self.win_len = length
        if len(self.x) == 0:
            return
        x0, x1 = float(self.x[0]), float(self.x[-1])
        if length is None or length >= x1 - x0:
            self.chart.set_window(x0, x1)
        else:
            c = self.chart.cursor_time() if x0 <= self.chart.cursor_time() <= x1 else (x0 + x1) / 2
            t0 = min(max(c - length / 2, x0), x1 - length)
            self.chart.set_window(t0, t0 + length)
        self.btn_prev.setEnabled(length is not None)
        self.btn_next.setEnabled(length is not None)

    def _pan(self, direction: int) -> None:
        if len(self.x) == 0 or self.win_len is None:
            return
        t0, t1 = self.chart.window()
        x0, x1 = float(self.x[0]), float(self.x[-1])
        span = t1 - t0
        n0 = min(max(t0 + direction * span / 2, x0), max(x1 - span, x0))
        self.chart.set_window(n0, n0 + span)

    def _on_cursor(self, t: float) -> None:
        if self.rec is None or len(self.x) == 0:
            return
        i = int(np.clip(np.searchsorted(self.x, t), 0, len(self.x) - 1))
        if i > 0 and abs(self.x[i - 1] - t) < abs(self.x[i] - t):
            i -= 1
        in_gap = abs(self.x[i] - t) > GAP_S
        w = self.rec.wide

        def g(col: str) -> float:
            if in_gap or col not in w:
                return float("nan")
            v = w[col].iloc[i]
            return float(v) if pd.notna(v) else float("nan")

        for col, (card, dec) in self.kpis.items():
            card.set_text(val(g(col), dec))
        odo = self.settings.start_odo_km
        trip = g("trip_km")
        self.kpis["trip_km"][0].set_sub("" if not np.isfinite(trip) else
                                        (f"Odometer {fmt_num(odo + trip, 1)} km" if odo > 0 else "Odometer: isi di Pengaturan"))
        # kartu utama
        rim, prnd, mode = g("rim"), g("prnd"), g("gear_mode")
        self.hero_speed.speed.setText(val(g("speed_kmh"), 0, "km/h"))
        self.hero_speed.sub.setText(f"Motor {val(g('rpm'), 0)} RPM" + (f" · Velg {rim:.0f}″" if np.isfinite(rim) and rim > 0 else "")
                                    if np.isfinite(g("rpm")) else "")
        self.hero_speed.gear.setText(PRND_LABEL.get(int(prnd), "—") if np.isfinite(prnd) else "—")
        self.hero_speed.mode.setText(GEAR_MODE_LABEL.get(int(mode), "") if np.isfinite(mode) else "")
        soc, cur = g("soc"), g("totalCurrent")
        self.hero_soc.set(val(soc, 1, "%"), "  ·  ".join(p for p in (
            f"SOH {val(g('soh'), 0, '%')}" if np.isfinite(g("soh")) else "",
            f"Vpack {val(g('totalVoltage'), 1, 'V')}" if np.isfinite(g("totalVoltage")) else "",
            f"siklus {val(g('cycle'), 0)}" if np.isfinite(g("cycle")) else "") if p), soc)
        state = ""
        if np.isfinite(cur):       # konvensi: negatif = discharge, positif = charge / regen
            state = "Discharge" if cur < -0.5 else ("Charge / Regen" if cur > 0.5 else "Idle")
        self.hero_pow.set(val(g("power_kw"), 3, "kW"), f"Arus {val(cur, 1, 'A')}" + (f"  ·  {state}" if state else ""))
        # chip status
        for sig, chip in self.chips.items():
            chip.setVisible(sig in w)
            chip.set_state("on" if g(sig) == 1 else "off")
        has_fault_cols = any(sig in w for sig, _ in FAULT_FLAGS)
        faults = [label for sig, label in FAULT_FLAGS if g(sig) == 1]
        if in_gap:
            self.chip_all.setText("Tidak ada data di titik ini")
            self.chip_all.set_state("off")
        elif faults:
            self.chip_all.setText(f"{len(faults)} peringatan: " + ", ".join(faults[:3]) + (" …" if len(faults) > 3 else ""))
            self.chip_all.set_state("bad")
        elif has_fault_cols:
            self.chip_all.setText("Semua normal · 0 peringatan aktif")
            self.chip_all.set_state("ok")
        else:
            self.chip_all.setText("Status error tidak ada di DBC ini")
            self.chip_all.set_state("off")
        self.cursor_label.setText(f"Kursor {hms(t)}" + ("  ·  celah (tidak ada data)" if in_gap else ""))
        temps = w[self.temp_cols].iloc[i].to_numpy(float) if self.temp_cols and not in_gap else np.empty(0)
        self.temps_big.set_values(temps)
        if in_gap or not self.cell_cols:
            self.cells.set_values(np.empty(0))
            self.cells_big.set_values(np.empty(0))
            for lab in self.sum_vals.values():
                lab.setText("—")
            return
        v = w[self.cell_cols].iloc[i].to_numpy(float)
        self.cells.set_values(v)
        self.cells_big.set_values(v)
        lo, hi = int(np.nanargmin(v)), int(np.nanargmax(v))
        self.cell_title.setText(f"Voltage {len(v)} Cells (mV)")
        self.cell_title_big.setText(f"Voltage {len(v)} Cells (mV) · min sel {lo + 1} = {fmt_num(v[lo], 0)} · "
                                    f"maks sel {hi + 1} = {fmt_num(v[hi], 0)}")
        self.sum_vals["min"].setText(f"{fmt_num(v[lo], 0)} mV  (sel {lo + 1})")
        self.sum_vals["max"].setText(f"{fmt_num(v[hi], 0)} mV  (sel {hi + 1})")
        self.sum_vals["avg"].setText(f"{fmt_num(float(np.nanmean(v)), 1)} mV")
        self.sum_vals["diff"].setText(f"{fmt_num(v[hi] - v[lo], 0)} mV")

    # ------------------------------------------------------------ ekspor
    def export(self) -> None:
        if self.rec is None:
            return
        default = f"hasil_decode_{self.rec.name[:17]}.xlsx"
        path, flt = QtWidgets.QFileDialog.getSaveFileName(self, "Ekspor hasil decode", default,
                                                          "Excel (*.xlsx);;CSV (*.csv)")
        if not path:
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            if path.lower().endswith(".csv") or "CSV" in flt and not path.lower().endswith(".xlsx"):
                export_csv(self.rec, path)
            else:
                export_xlsx(self.rec, path, ", ".join(Path(f["path"]).name for f in self.rec.files), self.dbc_path.name)
            self.statusBar().showMessage(f"Tersimpan: {path}")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Ekspor gagal", f"{type(e).__name__}: {e}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
