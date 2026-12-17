"""Pembaca CSV hasil CAN recorder.

Format kolom: Index, System Time, Time Stamp, Channel, Direction, ID, Type,
Format, DLC, Data.  Contoh baris:
  0000000002,="08:33:03.380",0000C88D,ch2,recv,0x0E640D09,data,extend,0x08,x| 0D 19 0D 18 0D 08 0D 3E

File dibaca per potongan (chunk) agar file 100 MB tidak membebani memori.
Hanya frame yang ID-nya dikenal DBC yang datanya di-parse; statistik semua ID
tetap dikumpulkan supaya ID yang belum terdefinisi bisa ditampilkan.
"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["Index", "System Time", "ID", "DLC", "Data"]
_RE_NAME_DATE = re.compile(r"^(\d{4})_(\d{2})_(\d{2})_(\d{6})_")
_RE_TIME = re.compile(r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})")
MS_PER_DAY = 86_400_000


@dataclass
class Capture:
    """Hasil baca satu atau lebih file yang berurutan."""
    time: np.ndarray            # datetime64[ms], hanya frame dikenal DBC
    ids: np.ndarray             # uint32
    dlc: np.ndarray             # uint8
    data: np.ndarray            # (N, 8) uint8
    id_stats: pd.DataFrame      # statistik semua ID (dikenal maupun tidak)
    files: list[dict] = field(default_factory=list)
    total_frames: int = 0
    bad_rows: int = 0


def file_date(path: str | Path) -> np.datetime64:
    """Tanggal rekaman dari nama file (YYYY_MM_DD_HHMMSS_...)."""
    m = _RE_NAME_DATE.match(Path(path).name)
    if not m:
        warnings.warn(f"Tanggal tidak ada di nama file {Path(path).name}; dipakai 1970-01-01")
        return np.datetime64("1970-01-01")
    return np.datetime64(f"{m[1]}-{m[2]}-{m[3]}")


def _parse_ms(series: pd.Series) -> np.ndarray:
    """'="08:33:03.376"' -> milidetik sejak tengah malam (int64)."""
    p = series.str.extract(_RE_TIME).astype("float64")
    if p.isna().any().any():
        raise ValueError("Format System Time tidak dikenali")
    p = p.to_numpy(np.int64)
    return ((p[:, 0] * 60 + p[:, 1]) * 60 + p[:, 2]) * 1000 + p[:, 3]


def _hex_map(values: pd.Series) -> np.ndarray:
    uniq = values.unique()
    mapping = {u: int(u, 16) for u in uniq}
    return values.map(mapping).to_numpy(np.int64)


def _parse_data(data: pd.Series) -> np.ndarray:
    """'x| 0D 19 ...   ' -> array (N, 8) uint8, sisa byte diisi 0."""
    hexs = (
        data.str.slice(3).str.replace(" ", "", regex=False).str.pad(16, side="right", fillchar="0")
    )
    return np.frombuffer(bytes.fromhex("".join(hexs)), dtype=np.uint8).reshape(-1, 8)


def read_capture(paths: list[str | Path], known_ids: np.ndarray, chunksize: int = 250_000) -> Capture:
    """Baca file berurutan menjadi satu Capture (waktu kontinu lintas file)."""
    known_ids = np.asarray(known_ids, dtype=np.int64)
    times, ids_l, dlc_l, data_l = [], [], [], []
    stats: dict[int, dict] = {}
    files, total, bad = [], 0, 0

    for path in paths:
        day_ms = file_date(path).astype("datetime64[ms]").astype(np.int64)
        carry, prev_last, n_file, first_t, last_t = 0, None, 0, None, None
        reader = pd.read_csv(path, usecols=COLUMNS, dtype=str, skipinitialspace=True,
                             chunksize=chunksize, encoding="latin1")
        for chunk in reader:
            chunk = chunk.dropna(subset=["System Time", "ID", "DLC", "Data"])
            if chunk.empty:
                continue
            ms = _parse_ms(chunk["System Time"])
            d = np.diff(ms, prepend=ms[0] if prev_last is None else prev_last)
            rolls = np.cumsum(d < -MS_PER_DAY // 2)
            t = day_ms + ms + (carry + rolls) * MS_PER_DAY
            carry += int(rolls[-1])
            prev_last = ms[-1]

            ids = _hex_map(chunk["ID"].str.strip())
            dlc = _hex_map(chunk["DLC"].str.strip())
            n_file += len(chunk)
            first_t = t[0] if first_t is None else first_t
            last_t = t[-1]

            # statistik per ID (semua frame)
            df = pd.DataFrame({"id": ids, "t": t, "dlc": dlc, "data": chunk["Data"].str.strip().to_numpy()})
            g = df.groupby("id")
            agg = pd.DataFrame({
                "n": g.size(), "first": g["t"].min(), "last": g["t"].max(),
                "dlcs": g["dlc"].agg(lambda s: set(s.unique())), "sample": g["data"].last(),
            })
            for cid, r in agg.iterrows():
                s = stats.get(cid)
                if s is None:
                    stats[cid] = dict(r)
                else:
                    s["n"] += r["n"]
                    s["last"] = max(s["last"], r["last"])
                    s["dlcs"] |= r["dlcs"]
                    s["sample"] = r["sample"]

            # parse data hanya untuk frame yang dikenal DBC
            keep = np.isin(ids, known_ids)
            if keep.any():
                try:
                    arr = _parse_data(chunk["Data"][keep])
                except ValueError:
                    bad += int(keep.sum())
                    continue
                times.append(t[keep])
                ids_l.append(ids[keep].astype(np.uint32))
                dlc_l.append(np.minimum(dlc[keep], 8).astype(np.uint8))
                data_l.append(arr)

        total += n_file
        files.append(dict(path=str(path), frames=n_file,
                          start=np.datetime64(int(first_t), "ms") if first_t is not None else None,
                          end=np.datetime64(int(last_t), "ms") if last_t is not None else None))

    if times:
        time = np.concatenate(times).astype("datetime64[ms]")
        ids_a, dlc_a, data_a = np.concatenate(ids_l), np.concatenate(dlc_l), np.concatenate(data_l)
    else:
        time = np.empty(0, "datetime64[ms]")
        ids_a, dlc_a, data_a = np.empty(0, np.uint32), np.empty(0, np.uint8), np.empty((0, 8), np.uint8)

    rows = []
    for cid, s in sorted(stats.items()):
        span = (s["last"] - s["first"]) / max(s["n"] - 1, 1)
        rows.append(dict(
            id=cid, id_hex=f"0x{cid:08X}", frames=int(s["n"]),
            mean_period_ms=round(float(span), 1),
            dlc=",".join(str(x) for x in sorted(s["dlcs"])), sample=s["sample"],
            known=bool(np.isin(cid, known_ids)),
        ))
    return Capture(time, ids_a, dlc_a, data_a, pd.DataFrame(rows), files, total, bad)


# --- pengelompokan file menjadi rekaman kontinu --------------------------------

def _peek(path: Path) -> tuple[int, int, int, int]:
    """(index_awal, ms_awal, index_akhir, ms_akhir) tanpa membaca seluruh file."""
    day_ms = int(file_date(path).astype("datetime64[ms]").astype(np.int64))
    with open(path, "rb") as f:
        f.readline()
        first = f.readline().decode("latin1")
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 8192))
        tail = f.read().decode("latin1").splitlines()
    last = next(x for x in reversed(tail) if x.strip() and x.split(",")[0].strip().isdigit())

    def conv(line: str) -> tuple[int, int]:
        parts = line.split(",")
        m = _RE_TIME.search(parts[1])
        h, mi, s, ms = (int(x) for x in m.groups())
        return int(parts[0]), ((h * 60 + mi) * 60 + s) * 1000 + ms

    i0, t0 = conv(first)
    i1, t1 = conv(last)
    if t1 < t0:
        t1 += MS_PER_DAY
    return i0, day_ms + t0, i1, day_ms + t1


def group_files(paths: list[str | Path], max_gap_s: float = 5.0) -> list[list[Path]]:
    """Kelompokkan file yang merupakan lanjutan satu rekaman.

    File B melanjutkan file A bila Index-nya menyambung (A.akhir + 1) dan jeda
    waktunya kecil. File yang berdiri sendiri menjadi kelompok tersendiri.
    """
    paths = sorted((Path(p) for p in paths), key=lambda p: p.name)
    groups: list[list[Path]] = []
    prev = None
    for p in paths:
        i0, t0, i1, t1 = _peek(p)
        if prev is not None and i0 == prev[0] + 1 and 0 <= (t0 - prev[1]) <= max_gap_s * 1000:
            groups[-1].append(p)
        else:
            groups.append([p])
        prev = (i1, t1)
    return groups
