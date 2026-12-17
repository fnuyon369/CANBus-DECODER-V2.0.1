"""Analisis ringan di atas Recording: peristiwa penting, info pack, dan nilai pesan kontrol."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .dataset import Recording, normalize_name
from .dbc import Dbc
from .signals import CONTROL_MESSAGES, SUMMARY, fmt_num

MAX_GAP_EVENTS = 5


@dataclass
class Event:
    """Satu baris panel Peristiwa. `time` dipakai untuk lompat ke titik itu di grafik."""
    key: str                    # discharge | charge | diff | temp | soc | gap
    label: str
    value: str
    time: pd.Timestamp | None = None
    detail: str = ""


def _dur(seconds: float) -> str:
    s = int(round(seconds))
    if s >= 3600:
        return f"{s // 3600} j {s % 3600 // 60} mnt"
    if s >= 60:
        return f"{s // 60} mnt {s % 60} dtk"
    return f"{s} dtk"


def hms(ts) -> str:
    return pd.Timestamp(ts).strftime("%H:%M:%S")


def key_events(rec: Recording) -> list[Event]:
    """Peristiwa penting untuk panel 'Peristiwa'.

    Konvensi arus: NEGATIF = Discharge, POSITIF = Charge / Regen. "Maks" berarti nilai
    terjauh dari nol pada arah masing-masing (discharge maks = nilai minus terjauh).
    """
    w, out = rec.wide, []

    def at(col: str, largest: bool) -> tuple[float, pd.Timestamp] | None:
        if col not in w or not w[col].notna().any():
            return None
        i = w[col].idxmax() if largest else w[col].idxmin()
        return float(w[col][i]), w["time"][i]

    if "totalCurrent" in w and w["totalCurrent"].notna().any():
        lo, hi = at("totalCurrent", False), at("totalCurrent", True)
        if lo and lo[0] < 0:
            out.append(Event("discharge", "Discharge Max", f"{fmt_num(lo[0], 1)} A", lo[1], "arus negatif terjauh dari nol"))
        else:
            out.append(Event("discharge", "Discharge Max", "tidak ada"))
        if hi and hi[0] > 0:
            out.append(Event("charge", "Charge / Regen Max", f"+{fmt_num(hi[0], 1)} A", hi[1], "arus positif tertinggi"))
        else:
            out.append(Event("charge", "Charge / Regen Max", "tidak ada"))
    for key, col, label, unit, dec, largest in (
        ("diff", "cell_delta_mv", "Diff Voltage Peak", "mV", 0, True),
        ("temp", "temp_max_c", "Battery Temperature Peak", "°C", 0, True),
        ("soc", "soc", "SOC Terendah", "%", 1, False),
    ):
        r = at(col, largest)
        if r:
            out.append(Event(key, label, f"{fmt_num(r[0], dec)} {unit}", r[1]))
    gaps = list(rec.gaps.itertuples(index=False))
    for g in sorted(gaps, key=lambda g: -g.duration_s)[:MAX_GAP_EVENTS]:
        out.append(Event("gap", f"Celah {_dur(g.duration_s)}", f"{hms(g.start)}–{hms(g.end)}", g.start))
    if len(gaps) > MAX_GAP_EVENTS:
        out.append(Event("gap_more", f"+{len(gaps) - MAX_GAP_EVENTS} celah lain", "lihat tab Celah"))
    return out


def summary_stats(rec: Recording) -> list[tuple[str, str, float, float, float, int]]:
    """(nama, satuan, min, rata-rata, maks, jumlah) untuk tabel ringkasan."""
    rows = []
    for name, unit, col, _ in SUMMARY:
        if col in rec.wide:
            s = rec.wide[col].dropna()
            rows.append((name, unit, float(s.min()), float(s.mean()), float(s.max()), int(s.size)))
    return rows


def _last_row(rec: Recording, message: str) -> pd.Series | None:
    df = rec.messages.get(message)
    return None if df is None or df.empty else df.iloc[-1]


def _ascii(rec: Recording, message: str, prefix: str, first: int, n: int) -> str:
    row = _last_row(rec, message)
    if row is None:
        return ""
    chars = []
    for i in range(first, first + n):
        v = row.get(normalize_name(f"{prefix}{i}"))
        if v is not None and np.isfinite(v) and 32 <= int(v) < 127:
            chars.append(chr(int(v)))
    return "".join(chars).strip()


def pack_info(rec: Recording) -> list[tuple[str, str]]:
    """Baris (label, nilai) untuk tab Info pack. Kosong bila log tidak memuat pesan terkait."""
    w, rows = rec.wide, []
    model = _ascii(rec, "BMS_Pack_Model_Str", "PackModelChar_", 1, 8)
    cell = _ascii(rec, "BMS_Cell_Model_Str", "CellModelChar_", 1, 8)
    serial = _ascii(rec, "BMS_Pack_Serial_Part1", "PackSerialChar_", 1, 8) \
        + _ascii(rec, "BMS_Pack_Serial_Part2", "PackSerialChar_", 9, 8)
    for label, val in (("Model pack", model), ("Model sel", cell), ("Serial pack", serial)):
        rows.append((label, val or "—"))
    for label, col, unit, dec in (("Kapasitas desain", "design_ah", "Ah", 2), ("SOH terakhir", "soh", "%", 1),
                                  ("Jumlah siklus", "cycle", "", 0)):
        if col in w and w[col].notna().any():
            rows.append((label, f"{fmt_num(float(w[col].dropna().iloc[-1]), dec)} {unit}".strip()))
    last = _last_row(rec, "BMS_Design_Limits")
    if last is not None:
        for label, col, unit, dec in (("Tegangan pack maks (desain)", "DesignMaxPackVoltage", "V", 2),
                                      ("Arus charge maks (desain)", "DesignMaxChargeCurrent", "A", 0),
                                      ("Arus discharge maks (desain)", "DesignMaxDischargeCurrent", "A", 0),
                                      ("Tegangan sel maks (desain)", "DesignMaxCellVoltage", "V", 2),
                                      ("Tegangan sel min (desain)", "DesignMinCellVoltage", "V", 2)):
            if col in last and np.isfinite(last[col]):
                rows.append((label, f"{fmt_num(float(last[col]), dec)} {unit}"))
    return rows


def control_rows(rec: Recording, dbc: Dbc) -> list[tuple[str, str, str, str, str]]:
    """(pesan, sinyal, nilai, arti, satuan) — nilai terakhir di rekaman (baca-saja)."""
    rows = []
    for name in CONTROL_MESSAGES:
        try:
            msg = dbc.by_name(name)
        except KeyError:
            continue
        last = _last_row(rec, name)
        for s in msg.signals:
            v = None if last is None else last.get(normalize_name(s.name))
            if v is None or not np.isfinite(v):
                rows.append((name, s.name, "—", "", s.unit))
                continue
            meaning = s.choices.get(int(round(v)), "") if s.choices else ""
            rows.append((name, s.name, fmt_num(float(v), 0 if float(v).is_integer() else 2), meaning, s.unit))
    return rows
