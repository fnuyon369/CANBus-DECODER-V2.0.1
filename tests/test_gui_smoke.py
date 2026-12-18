from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")

from canbus_decoder import Dbc, load_recording
from canbus_decoder.sample import write_sample_csv, write_sample_csv_v2

ROOT = Path(__file__).resolve().parents[1]
DBC_V2 = ROOT / "definitions" / "API_CAN_Protocol_R1_VCU_0x05_Latest.dbc"
DBC = ROOT / "definitions" / "bms_batt_pack.dbc"      # DBC lama (V1.1) tetap harus bekerja


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    from canbus_decoder.gui.theme import QSS
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    a.setStyleSheet(QSS)
    return a


@pytest.fixture()
def window(app, tmp_path):
    from canbus_decoder.gui.main_window import MainWindow
    dbc = Dbc.load(DBC_V2)
    f = tmp_path / "2025_01_01_080000_a.csv"
    write_sample_csv_v2(f, dbc, 1200, gap_after=600, gap_s=12)
    w = MainWindow(DBC_V2)
    w.show()
    w.set_recordings([load_recording([f], dbc)])
    app.processEvents()
    return w


@pytest.fixture()
def legacy_window(app, tmp_path):
    from canbus_decoder.gui.main_window import MainWindow
    dbc = Dbc.load(DBC)
    f = tmp_path / "2025_01_01_080000_a.csv"
    write_sample_csv(f, dbc, 200, gap_after=100)
    w = MainWindow(DBC)
    w.show()
    w.set_recordings([load_recording([f], dbc)])
    app.processEvents()
    return w


def test_default_selection_and_kpi(window):
    assert window.checklist.selected() == ["soc", "current", "power"]
    assert window.kpis["cell_delta_mv"][0].value.text() != "—"
    assert window.count_label.text() == "3/3 data dipilih"
    assert len(window.cell_cols) == 24


def test_max_three_checks(window):
    window.checklist.boxes["vpack"].setChecked(True)           # centang ke-4 harus ditolak
    assert len(window.checklist.selected()) == 3 and not window.checklist.boxes["vpack"].isChecked()
    assert not window.checklist.boxes["temp"].isEnabled()      # sisanya dinonaktifkan
    window.checklist.boxes["current"].setChecked(False)        # lepas satu -> bisa ganti
    assert window.checklist.boxes["temp"].isEnabled()
    window.checklist.boxes["temp"].setChecked(True)
    assert window.checklist.selected() == ["soc", "power", "temp"]


def test_timeframe_and_gap(window):
    x0, x1 = float(window.x[0]), float(window.x[-1])
    window._set_timeframe(60)
    t0, t1 = window.chart.window()
    assert t1 - t0 == pytest.approx(60, abs=1) and x0 <= t0 and t1 <= x1
    window._set_timeframe(None)
    g0, g1 = window.chart._gaps[0]
    window.chart.set_cursor((g0 + g1) / 2)                      # kursor di celah
    assert window.kpis["cell_delta_mv"][0].value.text() == "—"
    assert "tidak ada data" in window.chip_all.text().lower()


def test_events_panel_discharge_and_charge(window):
    keys = [e.key for e in window._events]
    assert keys[:2] == ["discharge", "charge"]
    labels = [e.label for e in window._events[:2]]
    assert labels == ["Discharge Max", "Charge / Regen Max"]
    ev = window._events[0]
    assert ev.value.startswith("−")                            # negatif terjauh dari nol
    window._goto(ev.time)                                      # klik peristiwa -> kursor lompat
    assert window.chart.cursor_time() == pytest.approx(pd.Timestamp(ev.time).value / 1e9, abs=0.01)
    assert "Discharge" in window.hero_pow.sub.text()
    chg = window._events[1]
    window._goto(chg.time)
    assert "Charge / Regen" in window.hero_pow.sub.text()


def test_event_without_charge_is_disabled(app, tmp_path):
    from canbus_decoder.gui.main_window import MainWindow
    dbc = Dbc.load(DBC_V2)
    f = tmp_path / "2025_01_01_080000_short.csv"
    write_sample_csv_v2(f, dbc, 100)                           # 25 dtk: tidak ada regen
    w = MainWindow(DBC_V2)
    w.set_recordings([load_recording([f], dbc)])
    charge = next(e for e in w._events if e.key == "charge")
    assert charge.value == "tidak ada" and charge.time is None


def test_hero_cards_and_chips(window):
    window.chart.set_cursor(float(window.x[10]))
    assert window.hero_speed.speed.text() != "—"
    assert window.hero_speed.gear.text() in ("D", "N")
    assert window.chip_all.text().startswith("Semua normal")
    assert window.kpis["trip_km"][0].value.text() != "—"
    assert window.tabs.tabText(1).replace("&&", "&") == "Cells & Temp suhu"


def test_tabs_control_and_pack(window):
    from PySide6 import QtWidgets
    assert window.ctl_table.rowCount() > 10
    texts = {window.pack_form.itemAt(i, QtWidgets.QFormLayout.FieldRole).widget().text() for i in range(window.pack_form.rowCount())}
    assert "PACK-24S" in texts and "SN20261200000042" in texts


def test_legacy_dbc_still_works(legacy_window):
    w = legacy_window
    assert len(w.cell_cols) == 23
    assert w.kpis["cell_delta_mv"][0].value.text() != "—"
    assert w.hero_speed.speed.text() == "—"                    # DBC lama tidak punya kecepatan
    assert not w.checklist.boxes["speed"].isEnabled()
    assert w.chip_all.text() == "Status error tidak ada di DBC ini"
    assert [e.key for e in w._events[:2]] == ["discharge", "charge"]


def test_screenshot(window, tmp_path):
    assert window.grab().save(str(tmp_path / "shot.png"))


def test_selftest(tmp_path):
    from canbus_decoder.gui.app import selftest
    out = tmp_path / "r.txt"
    assert selftest(str(out)) == 0 and out.read_text().startswith("SELFTEST OK")
