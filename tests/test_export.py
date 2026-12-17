from openpyxl import load_workbook

from canbus_decoder import Dbc, load_recording
from canbus_decoder.exporter import export_csv, export_xlsx
from canbus_decoder.sample import write_sample_csv
from pathlib import Path

DBC = Path(__file__).resolve().parents[1] / "definitions" / "bms_batt_pack.dbc"


def test_export(tmp_path):
    dbc = Dbc.load(DBC)
    f = tmp_path / "2025_01_01_080000_a.csv"
    write_sample_csv(f, dbc, 80, gap_after=40)
    rec = load_recording([f], dbc)
    x = export_xlsx(rec, tmp_path / "o.xlsx", f.name, DBC.name)
    wb = load_workbook(x)
    assert wb.sheetnames == ["Ringkasan", "Hasil Decode", "Statistik ID"]
    hdr = [c.value for c in next(wb["Hasil Decode"].iter_rows(min_row=1, max_row=1))]
    assert "Vpack (V)" in hdr and "VCell MAX (mV)" in hdr and "Diff Voltage (mV)" in hdr
    assert wb["Hasil Decode"].max_row == 81
    names = [r[0].value for r in wb["Ringkasan"].iter_rows(min_row=16, max_row=25)]
    assert names == ["Vpack", "Current", "SOC", "SOH", "Cycle", "VCell MAX", "VCell MIN", "Diff Voltage", "Temperature", "Power (KW)"]
    c = export_csv(rec, tmp_path / "o.csv")
    assert c.read_text(encoding="utf-8-sig").splitlines()[0].startswith("Waktu,Vpack (V)")
