"""Lokasi resource, baik saat dijalankan dari source maupun dari .exe PyInstaller."""
from __future__ import annotations

import sys
from pathlib import Path


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / relative


DEFAULT_DBC = "definitions/Combined_BMS_VCU_CAN_Protocol.dbc"   # BMS Bestway + BMS V2 + VCU/INV/METER/CHG
V2_DBC = "definitions/API_CAN_Protocol_R1_VCU_0x05_Latest.dbc"
LEGACY_DBC = "definitions/bms_batt_pack.dbc"
