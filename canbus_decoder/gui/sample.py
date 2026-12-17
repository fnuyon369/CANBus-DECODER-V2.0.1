"""Pembuat data CSV sintetis (format CAN recorder) untuk uji otomatis dan selftest.

Nilai fisik di-encode kembali ke byte memakai definisi DBC, jadi hasilnya bisa
dibandingkan dengan hasil decode (uji bolak-balik).
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from pathlib import Path

from .dbc import Dbc, Message
from .dataset import normalize_name

# urutan frame dalam satu siklus (cell_1-4 sebagai jangkar)
CYCLE_IDS = [0x0E640D09, 0x0E650D09, 0x0E660D09, 0x0E670D09, 0x0E680D09, 0x0E690D09,
             0x0E6C0D09, 0x0A6D0D09, 0x0A6E0D09, 0x0A6F0D09, 0x0A700D09]
N_CELLS = 23
HEADER = "Index,System Time,Time Stamp,Channel,Direction,ID,Type,Format,DLC,Data"


def encode(msg: Message, values: dict[str, float]) -> bytes:
    """Encode nilai fisik (kunci = nama sinyal DBC) menjadi byte frame."""
    sigs = [s for s in msg.signals if s.name in values]
    if not sigs:
        return b""
    buf = bytearray(max(s.max_byte for s in sigs) + 1)
    for s in sigs:
        raw = round((values[s.name] - s.offset) / s.scale)
        raw &= (1 << s.length) - 1
        for i, p in enumerate(s.bit_positions()):  # MSB lebih dulu
            if (raw >> (s.length - 1 - i)) & 1:
                buf[p >> 3] |= 1 << (p & 7)
    return bytes(buf)


def cycle_values(k: int, n: int) -> dict[str, float]:
    """Nilai fisik sintetis untuk siklus ke-k dari n."""
    f = k / max(n - 1, 1)
    v = 75.6 - 12.0 * f + 0.4 * math.sin(k / 9)
    cur = -9 + 6 * math.sin(k / 15) + (5 if k % 97 < 6 else 0)
    soc = 99.0 - 50.0 * f
    base = v / N_CELLS * 1000
    vals: dict[str, float] = {}
    cells = [base + 3 * math.sin(i + k / 20) for i in range(N_CELLS)]
    for i, c in enumerate(cells, start=1):
        vals[f"cell{i}" if i <= 8 else f"cell_{i}"] = round(c)
    temps = [27 + 6 * f + i * 0.8 for i in range(5)]
    for i, t in enumerate(temps, start=1):
        vals[f"tempSensing{i}"] = round(t)
    vals.update(
        totalVoltage=v, totalCurrent=cur, remainCap=53.0 * soc / 100, fullCharge=53.0,
        soc=soc, soh=103.8, cycle=2977,
        higest=max(cells), lowest=min(cells), aveCellVoltage=sum(cells) / N_CELLS,
        highestCellNumber=cells.index(max(cells)), lowestCellNumber=cells.index(min(cells)),
        maxTempCell=max(temps), minTempCell=min(temps), maxTempCellNumber=4, minTempCellNumber=0,
        highCellVoltDiff=0, highTempDiff=0, lowTempDiff=0,
    )
    return vals


def write_sample_csv(path: str | Path, dbc: Dbc, n_cycles: int = 300, *, start: str = "08:00:00.000",
                     first_index: int = 1, gap_after: int | None = None, gap_s: float = 40.0,
                     period_ms: int = 300) -> int:
    """Tulis file CSV sintetis. Mengembalikan Index terakhir yang ditulis."""
    t = datetime.strptime(start, "%H:%M:%S.%f")
    idx, ticks = first_index, 50000
    lines = [HEADER]

    def row(ts: datetime, cid: int, data: bytes) -> None:
        nonlocal idx, ticks
        hexs = " ".join(f"{b:02X}" for b in data)
        stamp = f'="{ts.strftime("%H:%M:%S.%f")[:-3]}"'
        lines.append(f"{idx:010d},{stamp},{ticks:08X},ch2,recv,0x{cid:08X},data,extend,0x{len(data):02X},x| {hexs} ")
        idx += 1
        ticks += 10

    for k in range(n_cycles):
        vals = cycle_values(k, n_cycles)
        for j, cid in enumerate(CYCLE_IDS):
            data = encode(dbc.messages[cid], vals)
            if data:
                row(t + timedelta(milliseconds=j), cid, data)
        row(t + timedelta(milliseconds=12), 0x0A750D09, b"H:v21"[:5])  # ID di luar DBC
        t += timedelta(milliseconds=period_ms)
        if gap_after is not None and k == gap_after:
            t += timedelta(seconds=gap_s)
    Path(path).write_bytes(("\r\n".join(lines) + "\r\n").encode("latin1"))   # byte persis sama di semua OS
    return idx - 1


# ----------------------------------------------------------------------------------------------
# Data sintetis untuk DBC V2.0 (API_CAN_Protocol_R1_VCU): INV + BMS + METER, siklus 250 ms
# ----------------------------------------------------------------------------------------------
N_CELLS_V2 = 24
CYCLE_NAMES_V2 = ["BMS_SOC_Current_Cycle", "INV_Status_Telemetry", "BMS_Status_Temp",
                  "BMS_Cell_Voltages_1_8", "BMS_Cell_Voltages_9_16", "BMS_Cell_Voltages_17_24",
                  "METER_Control_Command"]
_STRINGS_V2 = (("BMS_Pack_Model_Str", "PackModelChar_", 1, "PACK-24S"),
               ("BMS_Cell_Model_Str", "CellModelChar_", 1, "CELL-LFP"),
               ("BMS_Pack_Serial_Part1", "PackSerialChar_", 1, "SN202612"),
               ("BMS_Pack_Serial_Part2", "PackSerialChar_", 9, "00000042"))
_WHEEL_M = (14 * 25.4 + 2 * 90.0) / 1000.0     # pelek 14", sidewall 90 mm (sama dengan Settings default)


def _speed_v2(t: float) -> float:
    if 300.0 < t < 330.0:
        return 0.0
    return max(0.0, 25 + 18 * math.sin(t / 45) + 4 * math.sin(t / 7))


def cycle_values_v2(k: int, n: int, dt: float = 0.25) -> dict[str, float]:
    """Nilai fisik sintetis (nama sinyal DBC V2.0) untuk siklus ke-k dari n."""
    t, f = k * dt, k / max(n - 1, 1)
    spd = _speed_v2(t)
    accel = (_speed_v2(t + dt) - _speed_v2(t - dt)) / (2 * dt)        # km/h per detik
    cur = -(spd * 1.8) + 1.5 * math.sin(k * 1.3)                        # negatif = discharge
    if accel < -0.8:
        cur = min(28.0, -accel * 6.0)                                   # positif = regen
    if spd == 0:
        cur = -0.2
    soc = 90.0 - 40.0 * f
    vals: dict[str, float] = {
        "BatteryCurrent": cur, "BatterySOC": soc, "BatterySOH": 98.0, "BatteryCycleCount": 214,
        "MeasuredPackVoltage": N_CELLS_V2 * 3.3 - cur * 0.02,
        "MotorRPM": round(spd * 1000 / 60 / (math.pi * _WHEEL_M)), "RimSize": 14,
        "PRND_Status": 3 if spd > 0 else 2, "GearModeStatus": 2,
        "InverterTemp": 40 + 12 * f, "MotorTemp": 45 + 15 * f,
        "MeterSpeedKmh": round(spd), "DesignPackCapacity": 30.0, "DesignMaxPackVoltage": 84.0,
        "DesignMaxChargeCurrent": 30, "DesignMaxDischargeCurrent": 120,
        "DesignMaxCellVoltage": 3.65, "DesignMinCellVoltage": 2.5,
    }
    for i in range(1, N_CELLS_V2 + 1):
        vals[f"CellVoltage_{i}"] = 3.0 + 0.0035 * soc + i * 0.0004 + cur * 0.00003
    for i in range(1, 7):
        vals[f"BatteryTemp{i}"] = 27 + 6 * f + 0.5 * i
    return vals


def write_sample_csv_v2(path: str | Path, dbc: Dbc, n_cycles: int = 300, *, start: str = "08:00:00.000",
                        first_index: int = 1, gap_after: int | None = None, gap_s: float = 40.0,
                        period_ms: int = 250) -> int:
    """Tulis CSV sintetis untuk DBC V2.0 (format CAN recorder). Mengembalikan Index terakhir."""
    t = datetime.strptime(start, "%H:%M:%S.%f")
    idx, ticks = first_index, 50000
    lines = [HEADER]
    msgs = {n: dbc.by_name(n) for n in CYCLE_NAMES_V2 + ["BMS_Design_Limits"]}
    msgs.update({n: dbc.by_name(n) for n, *_ in _STRINGS_V2})

    def row(ts: datetime, cid: int, data: bytes) -> None:
        nonlocal idx, ticks
        hexs = " ".join(f"{b:02X}" for b in data)
        stamp = f'="{ts.strftime("%H:%M:%S.%f")[:-3]}"'
        lines.append(f"{idx:010d},{stamp},{ticks:08X},ch2,recv,0x{cid:08X},data,extend,0x{len(data):02X},x| {hexs} ")
        idx += 1
        ticks += 10

    for k in range(n_cycles):
        vals = cycle_values_v2(k, n_cycles)
        names = list(CYCLE_NAMES_V2) + (["BMS_Design_Limits"] if k % 4 == 0 else [])
        for j, name in enumerate(names):
            data = encode(msgs[name], vals)
            if data:
                row(t + timedelta(milliseconds=j), msgs[name].can_id, data)
        if k == 0:
            for name, prefix, first, text in _STRINGS_V2:
                data = encode(msgs[name], {f"{prefix}{first + i}": ord(c) for i, c in enumerate(text)})
                row(t + timedelta(milliseconds=20), msgs[name].can_id, data)
        row(t + timedelta(milliseconds=15), 0x18FF50E5, b"H:v21"[:5])   # ID di luar DBC
        t += timedelta(milliseconds=period_ms)
        if gap_after is not None and k == gap_after:
            t += timedelta(seconds=gap_s)
    Path(path).write_bytes(("\r\n".join(lines) + "\r\n").encode("latin1"))   # byte persis sama di semua OS
    return idx - 1


def write_sample_csv_mixed(path: str | Path, dbc: Dbc, n_cycles: int = 300, *, start: str = "08:00:00.000",
                           first_index: int = 1, gap_after: int | None = None, gap_s: float = 40.0,
                           period_ms: int = 300) -> int:
    """CSV sintetis seperti kendaraan sungguhan: BMS Bestway (23 sel) + INV + METER pada bus yang sama.

    Dipakai untuk menguji DBC gabungan (Combined_BMS_VCU_CAN_Protocol.dbc).
    """
    t = datetime.strptime(start, "%H:%M:%S.%f")
    idx, ticks = first_index, 50000
    lines = [HEADER]
    veh = ["INV_Status_Telemetry", "METER_Control_Command"]

    def row(ts: datetime, cid: int, data: bytes) -> None:
        nonlocal idx, ticks
        hexs = " ".join(f"{b:02X}" for b in data)
        stamp = f'="{ts.strftime("%H:%M:%S.%f")[:-3]}"'
        lines.append(f"{idx:010d},{stamp},{ticks:08X},ch2,recv,0x{cid:08X},data,extend,0x{len(data):02X},x| {hexs} ")
        idx += 1
        ticks += 10

    for k in range(n_cycles):
        vals = cycle_values(k, n_cycles)
        vals.update({n: v for n, v in cycle_values_v2(k, n_cycles, period_ms / 1000).items()
                     if n in ("MotorRPM", "RimSize", "PRND_Status", "GearModeStatus", "InverterTemp",
                              "MotorTemp", "MeterSpeedKmh")})
        for j, cid in enumerate(CYCLE_IDS):
            data = encode(dbc.messages[cid], vals)
            if data:
                row(t + timedelta(milliseconds=j), cid, data)
        for j, name in enumerate(veh):
            msg = dbc.by_name(name)
            row(t + timedelta(milliseconds=20 + j), msg.can_id, encode(msg, vals))
        row(t + timedelta(milliseconds=40), 0x0A750D09, b"H:v21"[:5])      # ID di luar DBC
        t += timedelta(milliseconds=period_ms)
        if gap_after is not None and k == gap_after:
            t += timedelta(seconds=gap_s)
    Path(path).write_bytes(("\r\n".join(lines) + "\r\n").encode("latin1"))   # byte persis sama di semua OS
    return idx - 1
