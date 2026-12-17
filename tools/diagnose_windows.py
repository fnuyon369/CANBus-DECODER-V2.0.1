"""Diagnostik: jalankan dari folder proyek ->  python tools/diagnose_windows.py > diag.txt
Mencetak versi, data hasil decode sintetis V2 (gigi/kecepatan), dan header ekspor Excel."""
import platform
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd

from bms_analyzer import Dbc, load_recording
from bms_analyzer.exporter import export_xlsx
from bms_analyzer.sample import write_sample_csv_v2

print("python", sys.version.split()[0], platform.platform())
print("numpy", np.__version__, "| pandas", pd.__version__, "| int default:", np.dtype(int))
try:
    import PySide6
    import pyqtgraph
    print("PySide6", PySide6.__version__, "| pyqtgraph", pyqtgraph.__version__)
except Exception as e:  # noqa: BLE001
    print("Qt import gagal:", e)

dbc_path = Path(__file__).resolve().parents[1] / "definitions" / "API_CAN_Protocol_R1_VCU_0x05_Latest.dbc"
dbc = Dbc.load(dbc_path)
tmp = Path(tempfile.mkdtemp())
f = tmp / "2025_01_01_080000_diag.csv"
write_sample_csv_v2(f, dbc, 1200, gap_after=600, gap_s=12)
raw = f.read_bytes()
print("\nakhir baris CSV:", raw[:90][-12:], "| jumlah \\r\\r\\n:", raw.count(b"\r\r\n"), "| jumlah \\r\\n:", raw.count(b"\r\n"))

rec = load_recording([f], dbc)
w = rec.wide
print("\nbaris wide:", len(w), "| frame total:", rec.total_frames, "| warnings:", rec.warnings)
print("kolom ada? prnd:", "prnd" in w, "speed_kmh:", "speed_kmh" in w, "trip_km:", "trip_km" in w,
      "speed_meter:", "speed_meter" in w, "rpm:", "rpm" in w)
cols = [c for c in ("time", "prnd", "gear_mode", "speed_meter", "rpm", "speed_kmh", "trip_km") if c in w]
print("\n12 baris pertama:\n", w[cols].head(12).to_string())
if "prnd" in w:
    print("\nnilai prnd:", w["prnd"].value_counts(dropna=False).to_dict())
print("\nkolom ber-suffix '__' (nama sinyal ganda):", [c for c in w.columns if "__" in c])
inv = rec.messages.get("INV_Status_Telemetry")
print("INV frame:", None if inv is None else inv.shape, "| METER frame:", rec.messages.get("METER_Control_Command", pd.DataFrame()).shape)

x = export_xlsx(rec, tmp / "o.xlsx", "src.csv", dbc_path.name)
from openpyxl import load_workbook
hdr = [c.value for c in next(load_workbook(x)["Hasil Decode"].iter_rows(min_row=1, max_row=1))]
print("\nheader xlsx (%d kolom):" % len(hdr), hdr)
print("ada Vpack/Speed/Jarak trip:", "Vpack (V)" in hdr, "Speed (km/h)" in hdr, "Jarak trip (km)" in hdr)
