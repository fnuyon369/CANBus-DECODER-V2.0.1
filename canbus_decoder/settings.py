"""Pengaturan pengguna (JSON di folder home; lokasi bisa diganti lewat env BMS_SETTINGS_PATH)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def settings_path() -> Path:
    env = os.environ.get("BMS_SETTINGS_PATH")
    return Path(env) if env else Path.home() / ".canbus_reader" / "settings.json"


@dataclass
class Settings:
    gear_ratio: float = 1.0          # rasio motor:roda (hub motor = 1.0)
    tire_sidewall_mm: float = 90.0   # tinggi sidewall ban
    default_rim_inch: float = 14.0   # dipakai bila RimSize tidak ada/0
    start_odo_km: float = 0.0        # odometer awal untuk menghitung Odo = awal + trip

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        try:
            raw = json.loads((path or settings_path()).read_text(encoding="utf-8"))
            names = {f.name for f in fields(cls)}
            return cls(**{k: v for k, v in raw.items() if k in names})
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self, path: Path | None = None) -> None:
        p = path or settings_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        except OSError:
            pass
