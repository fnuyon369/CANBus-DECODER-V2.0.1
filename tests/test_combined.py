"""DBC gabungan (BMS Bestway + BMS V2 + VCU/INV/METER/CHG) dan log kendaraan campuran."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from canbus_decoder import Dbc, load_recording
from canbus_decoder.analysis import key_events
from canbus_decoder.dataset import data_warnings
from canbus_decoder.paths import DEFAULT_DBC, resource_path
from canbus_decoder.sample import write_sample_csv_mixed

ROOT = Path(__file__).resolve().parents[1]
COMBINED = ROOT / "definitions" / "Combined_BMS_VCU_CAN_Protocol.dbc"
LEGACY = ROOT / "definitions" / "bms_batt_pack.dbc"
V2 = ROOT / "definitions" / "API_CAN_Protocol_R1_VCU_0x05_Latest.dbc"


@pytest.fixture(scope="module")
def dbc():
    return Dbc.load(COMBINED)


@pytest.fixture(scope="module")
def rec(dbc, tmp_path_factory):
    f = tmp_path_factory.mktemp("mixed") / "2025_01_01_090000_mixed.csv"
    write_sample_csv_mixed(f, dbc, 900, gap_after=400, gap_s=12)
    return load_recording([f], dbc)


def test_combined_is_default_and_complete(dbc):
    assert DEFAULT_DBC.endswith("Combined_BMS_VCU_CAN_Protocol.dbc")
    assert resource_path(DEFAULT_DBC).exists()
    assert len(dbc.messages) == 30
    for other in (Dbc.load(LEGACY), Dbc.load(V2)):             # semua pesan DBC lama & V2.0 ada di gabungan
        for cid, m in other.messages.items():
            assert cid in dbc.messages and dbc.messages[cid].name == m.name, m.name


def test_mixed_log_decodes_bestway_bms_and_vehicle(rec):
    w = rec.wide
    cells = [c for c in w.columns if c.startswith("cell_") and c[-2:].isdigit()]
    assert len(cells) == 23 and not rec.warnings
    assert {"totalVoltage", "totalCurrent", "soc", "speed_kmh", "trip_km", "cell_delta_mv"} <= set(w.columns)
    assert w["trip_km"].iloc[-1] > 0.05 and w["trip_km"].is_monotonic_increasing
    assert len(rec.gaps) == 1 and 11 < rec.gaps.iloc[0]["duration_s"] < 14


def test_mixed_log_events_sign_convention(rec):
    ev = {e.key: e for e in key_events(rec)}
    cur = rec.wide["totalCurrent"]
    assert ev["discharge"].value.startswith("−") and cur.min() < 0
    assert ev["discharge"].time == rec.wide["time"][cur.idxmin()]


def test_two_bms_families_warn_instead_of_silently_mixing():
    wide = pd.DataFrame({"time": pd.date_range("2025-01-01", periods=3, freq="s"),
                         "cell_01": [3300.0] * 3, "cell_01__BMS_Cell_Voltages_1_8": [3.3] * 3})
    msgs = data_warnings(wide)
    assert any("bernama sama" in m for m in msgs)
    assert not data_warnings(wide.drop(columns=["cell_01__BMS_Cell_Voltages_1_8"]))
