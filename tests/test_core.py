import os
from pathlib import Path

import numpy as np
import pytest

from canbus_decoder import Dbc, decode_signal, group_files, load_recording
from canbus_decoder.sample import cycle_values, encode, write_sample_csv

ROOT = Path(__file__).resolve().parents[1]
DBC = ROOT / "definitions" / "bms_batt_pack.dbc"
SAMPLES = Path(os.environ["BMS_SAMPLE_DIR"]) if os.environ.get("BMS_SAMPLE_DIR") else None
FILES_2025 = sorted(SAMPLES.glob("2025_11_22_*.csv")) if SAMPLES else []


@pytest.fixture(scope="module")
def dbc():
    return Dbc.load(DBC)


def frame(*b):
    d = np.zeros((1, 8), np.uint8)
    d[0, : len(b)] = b
    return d, np.array([len(b)])


def test_dbc_ids_masked(dbc):
    assert len(dbc.messages) == 12
    assert dbc.messages[0x0A6D0D09].name == "TotalVoltCurrent"


def test_decode_total_volt_current(dbc):
    data, dlc = frame(0x03, 0x04, 0xFF, 0xFF, 0x02, 0x12, 0x02, 0x12)  # frame nyata dari log
    v = {s.name: decode_signal(s, data, dlc)[0] for s in dbc.messages[0x0A6D0D09].signals}
    assert v["totalVoltage"] == pytest.approx(77.2)
    assert v["totalCurrent"] == pytest.approx(-0.1)
    assert v["remainCap"] == pytest.approx(53.0) and v["fullCharge"] == pytest.approx(53.0)


def test_short_dlc_gives_nan(dbc):
    data, dlc = frame(0x0D, 0x26, 0x0D, 0x3E, 0x0D, 0x3E)
    v = {s.name: decode_signal(s, data, dlc)[0] for s in dbc.messages[0x0E690D09].signals}
    assert v["cell_21"] == 0x0D26 and np.isnan(v["cell_24"])


def test_encode_decode_roundtrip(dbc):
    vals = cycle_values(10, 100)
    for cid in (0x0A6D0D09, 0x0A6E0D09, 0x0E640D09):
        msg = dbc.messages[cid]
        data, n = np.zeros((1, 8), np.uint8), 0
        raw = encode(msg, vals)
        data[0, : len(raw)] = list(raw)
        for s in msg.signals:
            if s.name in vals:
                assert decode_signal(s, data, np.array([len(raw)]))[0] == pytest.approx(vals[s.name], abs=s.scale)


def test_synthetic_recording(dbc, tmp_path):
    f = tmp_path / "2025_01_01_080000_a.csv"
    write_sample_csv(f, dbc, 120, gap_after=60)
    rec = load_recording([f], dbc)
    w = rec.wide
    assert len(w) == 120 and len(rec.gaps) == 1
    assert len([c for c in w.columns if c.startswith("cell_") and c[-2:].isdigit()]) == 23
    assert (w["cell_sum_v"] - w["totalVoltage"]).abs().max() < 0.2
    assert w["cell_delta_mv"].min() >= 0
    assert rec.id_stats["known"].sum() == 11 and (~rec.id_stats["known"]).sum() == 1


def test_group_files_continuation(dbc, tmp_path):
    a, b, c = (tmp_path / n for n in ("2025_01_01_080000_a.csv", "2025_01_01_080400_b.csv", "2025_01_01_120000_c.csv"))
    last = write_sample_csv(a, dbc, 100, start="08:00:00.000")
    write_sample_csv(b, dbc, 100, start="08:00:30.300", first_index=last + 1)   # menyambung
    write_sample_csv(c, dbc, 100, start="12:00:00.000", first_index=1)          # rekaman terpisah
    assert [len(g) for g in group_files([a, b, c])] == [2, 1]


@pytest.mark.skipif(len(FILES_2025) < 3, reason="set BMS_SAMPLE_DIR ke folder CSV contoh 2025")
def test_real_files(dbc):
    rec = load_recording([FILES_2025[2]], dbc)
    assert 1000 < len(rec.wide) < 1100
    assert rec.id_stats["known"].sum() == 11
