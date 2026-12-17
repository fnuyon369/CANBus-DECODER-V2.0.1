"""Ekspor hasil decode ke Excel (.xlsx) atau CSV."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from .dataset import Recording
from .signals import DERIVED_UNITS, HEADER_NAMES, SUMMARY

_ORDER = (["time", "totalVoltage", "totalCurrent", "power_kw", "remainCap", "fullCharge", "soc", "soh", "cycle", "speed_kmh", "trip_km"]
          + [f"cell_{i:02d}" for i in range(1, 29)]
          + ["cell_sum_v", "cell_min_mv", "cell_max_mv", "cell_avg_mv", "cell_delta_mv", "cell_min_no", "cell_max_no",
             "higest", "highestCellNumber", "lowest", "lowestCellNumber", "aveCellVoltage"]
          + [f"temp_{i}" for i in range(1, 9)]
          + ["temp_min_c", "temp_max_c", "temp_delta_c", "maxTempCell", "maxTempCellNumber", "minTempCell",
             "minTempCellNumber", "highCellVoltDiff", "highTempDiff", "lowTempDiff"])
_DEC = {"totalVoltage": 1, "totalCurrent": 1, "remainCap": 1, "fullCharge": 1, "soc": 1, "soh": 1,
        "cell_avg_mv": 1, "power_kw": 3, "cell_sum_v": 3, "speed_kmh": 1, "trip_km": 3}


def _table(rec: Recording) -> tuple[pd.DataFrame, dict[str, str]]:
    w = rec.wide
    cols = [c for c in _ORDER if c in w.columns] + [c for c in w.columns if c not in _ORDER]
    w = w[cols].copy()
    for c in cols[1:]:
        w[c] = pd.to_numeric(w[c], errors="coerce").astype(float).round(_DEC.get(c, 1 if c.endswith("_mv") and c == "cell_avg_mv" else 0))
    units = {**rec.units, **DERIVED_UNITS}
    hdr = {c: HEADER_NAMES.get(c, f"{c} ({units[c]})" if units.get(c) else c) for c in cols}
    return w, hdr


def export_csv(rec: Recording, path: str | Path) -> Path:
    w, hdr = _table(rec)
    out = w.copy()
    out["time"] = out["time"].dt.strftime("%Y-%m-%d %H:%M:%S.%f").str[:-3]
    out.columns = [hdr[c] for c in w.columns]
    out.to_csv(path, index=False, encoding="utf-8-sig")
    return Path(path)


def export_xlsx(rec: Recording, path: str | Path, source_name: str = "", dbc_name: str = "") -> Path:
    w, hdr = _table(rec)
    cols, n = list(w.columns), len(w)
    wb = xlsxwriter.Workbook(str(path), {"constant_memory": True,
                                         "default_format_properties": {"font_name": "Arial", "font_size": 10}})
    F = wb.add_format
    f_h = F({"bold": True, "font_color": "#FFFFFF", "bg_color": "#B3122F", "text_wrap": True, "valign": "vcenter",
             "align": "center", "border": 1, "border_color": "#7F0A1C"})
    f_t, f_b = F({"bold": True, "font_size": 14, "font_color": "#B3122F"}), F({"bold": True})
    f_time, f_int = F({"num_format": "dd/mm/yyyy hh:mm:ss.000"}), F({"num_format": "#,##0"})
    f_dur, f_pct = F({"num_format": "[h]:mm:ss"}), F({"num_format": "0.0%"})
    f_blue = F({"font_color": "#0000FF"})
    f_blue_int = F({"font_color": "#0000FF", "num_format": "#,##0"})
    nf = {k: F({"num_format": k}) for k in ("0", "0.0", "0.000")}
    ws_s, ws_d, ws_i = wb.add_worksheet("Ringkasan"), wb.add_worksheet("Hasil Decode"), wb.add_worksheet("Statistik ID")

    # --- Hasil Decode ---
    ws_d.freeze_panes(1, 1)
    ws_d.set_row(0, 44)
    ws_d.set_column(0, 0, 23)
    ws_d.set_column(1, len(cols) - 1, 13)
    for j, c in enumerate(cols):
        ws_d.write(0, j, hdr[c], f_h)
    fmts = [nf["0.000"] if _DEC.get(c) == 3 else nf["0.0"] if _DEC.get(c) == 1 else nf["0"] for c in cols]
    times = pd.DatetimeIndex(w["time"]).to_pydatetime()
    for r, row in enumerate(w.itertuples(index=False), start=1):
        ws_d.write_datetime(r, 0, times[r - 1], f_time)
        for j in range(1, len(cols)):
            v = row[j]
            if v == v:  # bukan NaN
                ws_d.write_number(r, j, v, fmts[j])
    ws_d.autofilter(0, 0, n, len(cols) - 1)

    # --- Ringkasan (rumus mengacu ke Hasil Decode) ---
    last = n + 1
    rng = lambda c: f"'Hasil Decode'!${xl_col_to_name(cols.index(c))}$2:${xl_col_to_name(cols.index(c))}${last}"
    known = int(rec.id_stats.loc[rec.id_stats.known, "frames"].sum())
    ws_s.set_column(0, 0, 34)
    ws_s.set_column(1, 5, 18)
    ws_s.write(0, 0, "Hasil decode CAN Recorder – BMS", f_t)
    info = [("File sumber", source_name or rec.name, None, f_blue), ("File DBC", dbc_name, None, f_blue),
            ("Waktu mulai", f"=MIN({rng('time')})", w["time"].min().to_pydatetime(), f_time),
            ("Waktu selesai", f"=MAX({rng('time')})", w["time"].max().to_pydatetime(), f_time),
            ("Durasi", "=B6-B5", (w["time"].max() - w["time"].min()).total_seconds() / 86400, f_dur),
            ("Siklus terdekode (baris)", f"=COUNT({rng('time')})", n, f_int),
            ("Total frame di file", rec.total_frames, None, f_blue_int),
            ("Frame yang bisa didekode DBC", known, None, f_blue_int),
            ("Cakupan DBC", "=B10/B9", known / max(rec.total_frames, 1), f_pct)]
    for i, (lab, val, cached, fmt) in enumerate(info, start=3):
        ws_s.write(i - 1, 0, lab, f_b)
        if isinstance(val, str) and val.startswith("="):
            ws_s.write_formula(i - 1, 1, val, fmt, cached)
        else:
            ws_s.write(i - 1, 1, val, fmt)
    ws_s.write(13, 0, "Statistik sinyal utama", f_b)
    for j, h in enumerate(["Sinyal", "Satuan", "Min", "Rata-rata", "Maks", "Jumlah data"]):
        ws_s.write(14, j, h, f_h)
    i = 15
    for name, unit, col, dec in SUMMARY:
        if col not in cols:
            continue
        s, fm = w[col].dropna(), nf["0.0"] if dec else nf["0"]
        ws_s.write(i, 0, name)
        ws_s.write(i, 1, unit)
        ws_s.write_formula(i, 2, f"=MIN({rng(col)})", fm, s.min())
        ws_s.write_formula(i, 3, f"=AVERAGE({rng(col)})", nf["0.0"], s.mean())
        ws_s.write_formula(i, 4, f"=MAX({rng(col)})", fm, s.max())
        ws_s.write_formula(i, 5, f"=COUNT({rng(col)})", f_int, len(s))
        i += 1
    ws_s.write(i + 1, 0, "Celah waktu antar-sampel", f_b)
    for j, h in enumerate(["Mulai", "Selesai", "Durasi (detik)"]):
        ws_s.write(i + 2, j, h, f_h)
    for k, g in enumerate(rec.gaps.itertuples(index=False), start=i + 3):
        ws_s.write_datetime(k, 0, g.start.to_pydatetime(), f_time)
        ws_s.write_datetime(k, 1, g.end.to_pydatetime(), f_time)
        ws_s.write_number(k, 2, g.duration_s, nf["0.0"])

    # --- Statistik ID ---
    ws_i.set_column(0, 3, 15)
    ws_i.set_column(4, 4, 34)
    ws_i.set_column(5, 5, 26)
    for j, h in enumerate(["CAN ID", "Frame", "Periode rata-rata (ms)", "DLC di log", "Contoh data", "Didekode DBC"]):
        ws_i.write(0, j, h, f_h)
    for k, r in enumerate(rec.id_stats.sort_values("id").itertuples(index=False), start=1):
        ws_i.write(k, 0, r.id_hex)
        ws_i.write_number(k, 1, r.frames, f_int)
        ws_i.write_number(k, 2, r.mean_period_ms)
        ws_i.write(k, 3, r.dlc)
        ws_i.write(k, 4, r.sample)
        ws_i.write(k, 5, "Ya" if r.known else "Tidak (belum ada definisi)")
    ws_i.freeze_panes(1, 0)
    wb.close()
    return Path(path)
