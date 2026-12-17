"""Dekode Capture menjadi tabel sinyal (per pesan dan satu tabel lebar per siklus)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .dbc import Dbc, decode_signal
from .recorder_csv import Capture, read_capture
from .settings import Settings
from .signals import ALIASES, STRING_MESSAGES

# Pesan jangkar (satu baris tabel lebar per frame jangkar). Urutan = prioritas; bila tidak
# ada yang cocok dipakai pesan dengan frame terbanyak.
ANCHOR_MESSAGES = ("cell_1-4", "BMS_SOC_Current_Cycle")
ANCHOR_MESSAGE = ANCHOR_MESSAGES[0]  # dipertahankan untuk kompatibilitas
_RE_CELL = re.compile(r"^cell_?(\d+)$")
_RE_TEMP = re.compile(r"^tempSensing(\d+)$")
_RE_CELLV = re.compile(r"^CellVoltage_(\d+)$")        # DBC V2.0: dalam volt -> dikonversi ke mV
_RE_BTEMP = re.compile(r"^BatteryTemp(\d+)$")


def normalize_name(name: str) -> str:
    """cell1 / cell_9 -> cell_01 / cell_09; tempSensing3 -> temp_3."""
    if m := _RE_CELL.match(name):
        return f"cell_{int(m[1]):02d}"
    if m := _RE_CELLV.match(name):
        return f"cell_{int(m[1]):02d}"
    if m := _RE_TEMP.match(name):
        return f"temp_{int(m[1])}"
    if m := _RE_BTEMP.match(name):
        return f"temp_{int(m[1])}"
    return name


def decode_capture(dbc: Dbc, cap: Capture) -> dict[str, pd.DataFrame]:
    """Dekode semua frame dikenal -> {nama_pesan: DataFrame(time + sinyal)}."""
    out: dict[str, pd.DataFrame] = {}
    for cid, msg in dbc.messages.items():
        sel = cap.ids == cid
        if not sel.any():
            continue
        data, dlc = cap.data[sel], cap.dlc[sel]
        cols = {"time": cap.time[sel].astype("datetime64[ns]")}
        for sig in msg.signals:
            vals = decode_signal(sig, data, dlc)
            if _RE_CELLV.match(sig.name):      # volt -> mV agar seragam dengan V1.1
                vals = vals * 1000.0
            cols[normalize_name(sig.name)] = vals
        out[msg.name] = pd.DataFrame(cols).sort_values("time", kind="stable").reset_index(drop=True)
    return out


def _tolerance(df: pd.DataFrame, base_ms: int, cap_ms: int = 2000) -> pd.Timedelta:
    """Toleransi penggabungan: minimal base_ms, naik mengikuti periode kirim pesan (1,5x)."""
    if len(df) < 3:
        return pd.Timedelta(milliseconds=base_ms)
    t = df["time"].to_numpy().astype("datetime64[ms]").astype(np.int64)
    med = float(np.median(np.diff(t)))
    return pd.Timedelta(milliseconds=int(min(max(base_ms, 1.5 * med), cap_ms)))


def build_wide(messages: dict[str, pd.DataFrame], tolerance_ms: int = 100) -> pd.DataFrame:
    """Gabungkan semua pesan ke satu baris per siklus, berpatokan pada pesan jangkar."""
    messages = {k: v for k, v in messages.items() if k not in STRING_MESSAGES}
    if not messages:
        return pd.DataFrame()
    anchor_name = next((a for a in ANCHOR_MESSAGES if a in messages), None) \
        or max(messages, key=lambda k: len(messages[k]))
    wide = messages[anchor_name]
    for name, df in messages.items():
        if name == anchor_name:
            continue
        # buang kolom yang seluruhnya kosong (mis. sel 24 saat DLC pendek) agar tidak menimpa
        df = df.dropna(axis=1, how="all")
        wide = pd.merge_asof(wide, df, on="time", direction="nearest", tolerance=_tolerance(df, tolerance_ms),
                             suffixes=("", f"__{name}"))
    # sel/sensor yang tidak pernah ada di data dibuang
    return wide.dropna(axis=1, how="all")


def apply_aliases(wide: pd.DataFrame) -> pd.DataFrame:
    """Buat kolom acuan V1.1 dari nama sinyal DBC lain (hanya bila kolom acuan belum ada)."""
    new = {}
    for canon, names in ALIASES.items():
        if canon in wide:
            continue
        src = next((n for n in names if n in wide), None)
        if src is not None:
            new[canon] = wide[src]
    return pd.concat([wide, pd.DataFrame(new, index=wide.index)], axis=1) if new else wide


def cells_contiguous(cells: list[str]) -> bool:
    """True bila sel yang ada berurutan 1..N (tanpa lubang) sehingga min/maks/selisih sah."""
    return sorted(int(c[-2:]) for c in cells) == list(range(1, len(cells) + 1))


def add_derived(wide: pd.DataFrame, settings: Settings | None = None, gap_s: float = 5.0) -> pd.DataFrame:
    """Kolom turunan yang dihitung aplikasi (bukan dari BMS)."""
    st = settings or Settings()
    w = wide.copy()
    cells = [c for c in w.columns if re.fullmatch(r"cell_\d\d", c)]
    temps = [c for c in w.columns if re.fullmatch(r"temp_\d", c)]
    if cells and not cells_contiguous(cells):
        cells = []      # ada pesan sel yang tidak muncul: statistik sel tidak dihitung (hasilnya menyesatkan)
    if cells:
        cv = w[cells]
        w["cell_sum_v"] = cv.sum(axis=1, min_count=1) / 1000.0
        w["cell_min_mv"] = cv.min(axis=1)
        w["cell_max_mv"] = cv.max(axis=1)
        w["cell_avg_mv"] = cv.mean(axis=1)
        w["cell_delta_mv"] = w["cell_max_mv"] - w["cell_min_mv"]
        arr = cv.to_numpy(dtype=float)
        empty = np.isnan(arr).all(axis=1)
        nums = np.array([int(c[-2:]) for c in cells])
        lo = nums[np.argmin(np.where(np.isnan(arr), np.inf, arr), axis=1)]
        hi = nums[np.argmax(np.where(np.isnan(arr), -np.inf, arr), axis=1)]
        w["cell_min_no"] = pd.array(np.where(empty, 0, lo), dtype="Int64").astype("Int64")
        w["cell_max_no"] = pd.array(np.where(empty, 0, hi), dtype="Int64").astype("Int64")
        w.loc[empty, ["cell_min_no", "cell_max_no"]] = pd.NA
    if temps:
        tv = w[temps]
        w["temp_min_c"] = tv.min(axis=1)
        w["temp_max_c"] = tv.max(axis=1)
        w["temp_delta_c"] = w["temp_max_c"] - w["temp_min_c"]
    if {"totalVoltage", "totalCurrent"} <= set(w.columns):
        # Konvensi: arus negatif = discharge, positif = charge/regen; daya mengikuti tanda arus.
        w["power_kw"] = w["totalVoltage"] * w["totalCurrent"] / 1000.0
    if "design_ah" in w:
        design = w["design_ah"].ffill().bfill()
        if "remainCap" not in w and "soc" in w:
            w["remainCap"] = w["soc"] / 100.0 * design
        if "fullCharge" not in w and "soh" in w:
            w["fullCharge"] = w["soh"] / 100.0 * design
    speed = w["speed_meter"] if "speed_meter" in w and w["speed_meter"].notna().any() else None
    if speed is None and "rpm" in w:
        rim = w["rim"].where(w["rim"] > 0).fillna(st.default_rim_inch) if "rim" in w else st.default_rim_inch
        dia_m = (rim * 25.4 + 2 * st.tire_sidewall_mm) / 1000.0
        speed = w["rpm"] / st.gear_ratio * np.pi * dia_m * 60.0 / 1000.0
    if speed is not None:
        w["speed_kmh"] = speed
        t = w["time"].to_numpy().astype("datetime64[ns]").astype(np.int64) / 1e9
        dt = np.diff(t, prepend=t[0]) if len(t) else t
        dt = np.where(dt > gap_s, 0.0, dt)                       # jarak tidak diintegralkan melewati celah data
        w["trip_km"] = np.cumsum(np.nan_to_num(speed.to_numpy(float)) / 3600.0 * dt)
    return w


def data_warnings(wide: pd.DataFrame) -> list[str]:
    """Peringatan untuk pengguna bila data tidak lengkap (mis. pesan sel tidak muncul)."""
    out = []
    cells = sorted(int(c[-2:]) for c in wide.columns if re.fullmatch(r"cell_\d\d", c))
    if cells and cells != list(range(1, len(cells) + 1)):
        missing = sorted(set(range(1, cells[-1] + 1)) - set(cells))
        out.append("Sel tidak lengkap di log (hilang: " + ", ".join(map(str, missing))
                   + "). Selisih tegangan tidak dihitung; periksa ID pesan sel di DBC.")
    dup = sorted({c.split("__")[0] for c in wide.columns if "__" in c})
    if dup:
        out.append("Sinyal bernama sama datang dari lebih dari satu pesan (" + ", ".join(dup[:4])
                   + (" …" if len(dup) > 4 else "") + "), mis. dua jenis BMS aktif di log yang sama. "
                   "Nilai dari pesan pertama yang dipakai.")
    return out


def find_gaps(time: pd.Series, threshold_s: float) -> pd.DataFrame:
    """Celah waktu antar-sampel yang lebih besar dari threshold."""
    dt = time.diff().dt.total_seconds()
    idx = dt.index[dt > threshold_s]
    return pd.DataFrame({
        "start": [time[i - 1] for i in idx],
        "end": [time[i] for i in idx],
        "duration_s": [float(dt[i]) for i in idx],
    })


@dataclass
class Recording:
    name: str
    files: list[dict]
    total_frames: int
    messages: dict[str, pd.DataFrame]
    wide: pd.DataFrame
    gaps: pd.DataFrame
    id_stats: pd.DataFrame
    units: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def start(self) -> pd.Timestamp:
        return self.wide["time"].iloc[0]

    @property
    def end(self) -> pd.Timestamp:
        return self.wide["time"].iloc[-1]

    @property
    def coverage(self) -> float:
        """Porsi frame yang bisa didekode oleh DBC (0..1)."""
        s = self.id_stats
        return float(s.loc[s["known"], "frames"].sum() / max(s["frames"].sum(), 1))


def load_recording(paths: list[str | Path], dbc: Dbc, gap_threshold_s: float = 5.0,
                   chunksize: int = 250_000, settings: Settings | None = None) -> Recording:
    """Baca file CSV berurutan -> Recording siap pakai."""
    cap = read_capture(paths, dbc.ids, chunksize=chunksize)
    messages = decode_capture(dbc, cap)
    raw_wide = apply_aliases(build_wide(messages))
    wide = add_derived(raw_wide, settings, gap_threshold_s)
    units = {normalize_name(s.name): ("mV" if _RE_CELLV.match(s.name) else s.unit)
             for m in dbc.messages.values() for s in m.signals}
    return Recording(
        name=Path(paths[0]).stem, files=cap.files, total_frames=cap.total_frames,
        messages=messages, wide=wide, gaps=find_gaps(wide["time"], gap_threshold_s),
        id_stats=cap.id_stats, units=units, warnings=data_warnings(raw_wide),
    )
