"""Antarmuka baris perintah untuk menguji lapisan data.

  python -m bms_analyzer.cli info   FILE1.csv FILE2.csv ... --dbc definitions/bms_batt_pack.dbc
  python -m bms_analyzer.cli export FILE1.csv FILE2.csv ... --dbc ... --out hasil/
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .dbc import Dbc
from .dataset import load_recording
from .recorder_csv import group_files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bms_analyzer")
    ap.add_argument("command", choices=["info", "export"])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--dbc", required=True)
    ap.add_argument("--out", default="hasil")
    ap.add_argument("--gap", type=float, default=5.0, help="ambang celah waktu (detik)")
    args = ap.parse_args(argv)

    dbc = Dbc.load(args.dbc)
    groups = group_files(args.files)
    print(f"{len(args.files)} file -> {len(groups)} rekaman kontinu")
    for i, grp in enumerate(groups, 1):
        rec = load_recording(grp, dbc, gap_threshold_s=args.gap)
        print(f"\n[{i}] {rec.name}  ({len(grp)} file, {rec.total_frames:,} frame)")
        print(f"    {rec.start} -> {rec.end}  | siklus terdekode: {len(rec.wide):,}")
        print(f"    cakupan DBC: {rec.coverage:.1%} dari frame | celah > {args.gap}s: {len(rec.gaps)}")
        if args.command == "info":
            if len(rec.gaps):
                print(rec.gaps.to_string(index=False))
            unk = rec.id_stats[~rec.id_stats["known"]]
            print(f"    ID di luar DBC: {len(unk)}")
        else:
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            path = out / f"{rec.name}_decoded.csv"
            rec.wide.to_csv(path, index=False)
            rec.id_stats.drop(columns=["id"]).to_csv(out / f"{rec.name}_id_stats.csv", index=False)
            print(f"    ditulis: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
