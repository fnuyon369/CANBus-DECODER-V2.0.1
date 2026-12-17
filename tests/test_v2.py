"""Uji fitur V2.0: DBC API_CAN_Protocol_R1_VCU, kecepatan/trip, peristiwa arus, peringatan sel."""
from pathlib import Path

import numpy as np
import pytest

from canbus_decoder import Dbc, load_recording
from canbus_decoder.analysis import control_rows, key_events, pack_info
from canbus_decoder.dataset import add_derived
from canbus_decoder.exporter import export_xlsx
from canbus_decoder.sample import write_sample_csv_v2
from canbus_decoder.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
DBC_V2 = ROOT / "definitions" / "API_CAN_Protocol_R1_VCU_0x05_Latest.dbc"


@pytest.fixture(scope="module")
def dbc():
    return Dbc.load(DBC_V2)


@pytest.fixture(scope="module")
def rec(dbc, tmp_path_factory):
    f = tmp_path_factory.mktemp("v2") / "2025_01_01_080000_v2.csv"
    write_sample_csv_v2(f, dbc, 1200, gap_after=600, gap_s=12)
    return load_recording([f], dbc)


def test_dbc_v2_parsed_with_choices(dbc):
    assert len(dbc.messages) == 15
    prnd = next(s for s in dbc.by_name("INV_Status_Telemetry").signals if s.name == "PRND_Status")
    assert prnd.choices[3] == "D (Drive)"


def test_decode_v2_cells_in_mv_and_aliases(rec):
    w = rec.wide
    cells = [c for c in w.columns if c.startswith("cell_") and c[-2:].isdigit()]
    assert len(cells) == 24 and not rec.warnings
    assert 3000 < w["cell_01"].median() < 3700                 # V -> mV
    assert {"totalVoltage", "totalCurrent", "soc", "soh", "rpm", "speed_kmh", "trip_km"} <= set(w.columns)
    d = w["cell_delta_mv"].dropna()
    assert ((d / 10).round() * 10 - d).abs().max() < 1e-6      # resolusi DBC 10 mV


def test_events_discharge_negative_charge_positive(rec):
    ev = {e.key: e for e in key_events(rec)}
    cur = rec.wide["totalCurrent"]
    assert ev["discharge"].label == "Discharge maks" and ev["charge"].label == "Charge / Regen maks"
    assert ev["discharge"].value.replace("−", "-").replace(",", ".").split()[0] == f"{cur.min():.1f}"
    assert ev["charge"].value.replace(",", ".").split()[0] == f"+{cur.max():.1f}"
    assert cur.min() < 0 < cur.max()
    assert ev["discharge"].time == rec.wide["time"][cur.idxmin()]


def test_power_sign_follows_current(rec):
    w = rec.wide.dropna(subset=["power_kw", "totalCurrent"])
    assert (np.sign(w["power_kw"]) == np.sign(w["totalCurrent"])).all()


def test_trip_is_integral_and_skips_gap(rec):
    w = rec.wide
    t = w["time"].astype("int64").to_numpy() / 1e9
    dt = np.diff(t, prepend=t[0])
    assert dt.max() > 11                                       # celah 12 dtk ada di data
    expected = float((w["speed_kmh"].fillna(0).to_numpy() / 3600 * np.where(dt > 5, 0, dt)).sum())
    assert w["trip_km"].iloc[-1] == pytest.approx(expected, rel=1e-9) and expected > 1
    assert w["trip_km"].is_monotonic_increasing


def test_speed_from_rpm_when_meter_missing(rec):
    w = rec.wide.drop(columns=["speed_meter", "speed_kmh", "trip_km"])
    out = add_derived(w, Settings())                           # default sama dengan data sampel
    a, b = out["speed_kmh"], rec.wide["speed_kmh"]
    assert np.nanmax(np.abs(a - b)) < 1.0
    out2 = add_derived(w, Settings(gear_ratio=2.0))
    assert out2["speed_kmh"].max() == pytest.approx(a.max() / 2, rel=1e-6)


def test_missing_cell_message_gives_warning(dbc, tmp_path):
    f = tmp_path / "2025_01_01_080000_x.csv"
    write_sample_csv_v2(f, dbc, 100)
    cid = dbc.by_name("BMS_Cell_Voltages_1_8").can_id
    kept = [ln for ln in f.read_text(encoding="latin1").splitlines() if f"0x{cid:08X}" not in ln]
    f.write_text("\r\n".join(kept) + "\r\n", encoding="latin1")
    rec = load_recording([f], dbc)
    assert rec.warnings and "1, 2, 3" in rec.warnings[0]
    assert "cell_delta_mv" not in rec.wide                    # tidak dihitung dari data parsial


def test_pack_info_and_control_rows(rec, dbc):
    info = dict(pack_info(rec))
    assert info["Model pack"] == "PACK-24S" and info["Serial pack"] == "SN20261200000042"
    rows = control_rows(rec, dbc)
    lock = next(r for r in rows if r[1] == "MeterLockMotorCmd")
    assert lock[2] == "0" and lock[3] == "Unlock Motor"


def test_export_has_new_columns(rec, tmp_path):
    from openpyxl import load_workbook
    x = export_xlsx(rec, tmp_path / "o.xlsx", "src.csv", DBC_V2.name)
    hdr = [c.value for c in next(load_workbook(x)["Hasil Decode"].iter_rows(min_row=1, max_row=1))]
    assert "Vpack (V)" in hdr and "Speed (km/h)" in hdr and "Distance Trip (km)" in hdr


def test_settings_roundtrip(tmp_path):
    p = tmp_path / "s.json"
    Settings(gear_ratio=2.5, start_odo_km=1234.5).save(p)
    s = Settings.load(p)
    assert s.gear_ratio == 2.5 and s.start_odo_km == 1234.5
    assert Settings.load(tmp_path / "tidak_ada.json") == Settings()
