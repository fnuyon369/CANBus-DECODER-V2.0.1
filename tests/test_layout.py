"""Tata letak: sesuai layar perangkat, tidak terpotong, tidak bertumpuk."""
from itertools import combinations
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from PySide6 import QtCore, QtWidgets  # noqa: E402

from canbus_decoder import Dbc, load_recording  # noqa: E402
from canbus_decoder.gui.theme import QSS  # noqa: E402
from canbus_decoder.sample import write_sample_csv_mixed  # noqa: E402

COMBINED = Path(__file__).resolve().parents[1] / "definitions" / "Combined_BMS_VCU_CAN_Protocol.dbc"


@pytest.fixture(scope="module")
def app():
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    a.setStyleSheet(QSS)
    return a


@pytest.fixture(scope="module")
def rec(tmp_path_factory):
    dbc = Dbc.load(COMBINED)
    f = tmp_path_factory.mktemp("lay") / "2025_01_01_090000_mixed.csv"
    write_sample_csv_mixed(f, dbc, 600, gap_after=300, gap_s=12)
    return load_recording([f], dbc)


def make_window(app, rec, w, h):
    from canbus_decoder.gui.main_window import MainWindow
    win = MainWindow()
    geo = QtCore.QRect(0, 0, w, h)
    win._available_geometry = lambda: geo
    win._fit_to_screen()
    win.show()
    win.resize(w, h)                                   # meniru jendela maksimal pada layar ini
    win.set_recordings([rec])
    for _ in range(15):
        app.processEvents()
    win._goto(win._events[0].time)
    for _ in range(10):
        app.processEvents()
    return win


def rect_in(win, widget):
    return QtCore.QRect(widget.mapTo(win, QtCore.QPoint(0, 0)), widget.size())


def assert_disjoint(win, widgets, what):
    rects = [(w, rect_in(win, w)) for w in widgets if w.isVisible()]
    for (a, ra), (b, rb) in combinations(rects, 2):
        assert not ra.intersects(rb), f"{what} bertumpuk: {a} dan {b}"


@pytest.mark.parametrize("size", [(1920, 1040), (1536, 824), (1366, 728), (1280, 680), (1280, 600)])
def test_nothing_overlaps_or_is_clipped(app, rec, size):
    from canbus_decoder.gui.widgets import EventCard
    win = make_window(app, rec, *size)
    assert_disjoint(win, [win.chip_all, *win.chips.values()], "chip")
    assert_disjoint(win, [win.hero_speed, win.hero_soc, win.hero_pow], "kartu utama")
    assert_disjoint(win, [c for c, _ in win.kpis.values()], "kartu KPI")
    assert_disjoint(win, list(win.checklist.boxes.values()), "checklist")
    cards = win.ev_host.findChildren(EventCard)
    assert len(cards) >= 5
    assert_disjoint(win, cards, "EVENTS")
    for c in cards:                                    # teks peristiwa tidak terpotong
        assert c.height() >= c.sizeHint().height()
    for c in [win.hero_speed, win.hero_soc, win.hero_pow, *[k for k, _ in win.kpis.values()]]:
        assert c.height() >= c.minimumSizeHint().height()
    scroll = win.tabs.parentWidget().parentWidget().parentWidget()
    assert win.chart.height() >= 150
    if size[1] >= 680:
        # layar umum: panel tidak pernah keluar jendela ke samping. Tinggi sangat bergantung pada font
        # sistem, jadi "tanpa bar gulir" hanya dituntut mulai 720 px; di bawah itu bar gulir boleh muncul.
        for w in (win.tabs, win.chart, win.cells):
            r = rect_in(win, w)
            assert r.left() >= 0 and r.right() <= win.width(), f"{w} keluar jendela ke samping"
        if size[1] >= 720:
            assert not scroll.verticalScrollBar().isVisible()
            for w in (win.tabs, win.chart, win.cells):
                assert win.rect().contains(rect_in(win, w))
    else:
        # layar sangat pendek: bar gulir menggantikan pemotongan (semua panel tetap dapat dijangkau)
        assert scroll.verticalScrollBar().isVisible()
    win.close()


def test_chart_gets_most_of_the_space_on_large_screens(app, rec):
    win = make_window(app, rec, 1920, 1040)
    assert win.chart.height() > 0.45 * win.height()
    assert win.cells.parentWidget().height() <= 130    # panel sel kecil seperti V1.1
    assert not hasattr(win, "miss_label")              # panel "Pesan DBC belum masuk" dihapus
    win.close()


def test_window_fits_the_device_screen(app, rec):
    from canbus_decoder.gui.main_window import MainWindow
    win = MainWindow()
    for w, h in ((1366, 728), (1280, 680), (1920, 1040)):
        geo = QtCore.QRect(0, 0, w, h)
        win._available_geometry = lambda geo=geo: geo
        win._fit_to_screen()
        assert win.width() <= w and win.height() <= h
        assert win.minimumWidth() <= w and win.minimumHeight() <= h
    win._available_geometry = lambda: QtCore.QRect(0, 0, 1280, 720)
    assert win.is_small_screen()
    win._available_geometry = lambda: QtCore.QRect(0, 0, 1920, 1040)
    assert not win.is_small_screen()
    assert win.minimumSizeHint().height() <= 600 and win.minimumSizeHint().width() <= 960
    win.close()
