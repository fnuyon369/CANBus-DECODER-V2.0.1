"""Penamaan sinyal acuan aplikasi (tabel yang ditetapkan pemilik proyek)."""
from __future__ import annotations

from dataclasses import dataclass

MAX_SELECTED = 3  # maksimal data yang boleh dicentang di grafik


@dataclass(frozen=True)
class SeriesDef:
    key: str
    label: str
    unit: str
    column: str     # nama kolom di Recording.wide
    decimals: int

    @property
    def title(self) -> str:
        return f"{self.label} ({self.unit})"


# 13 data yang bisa dipilih di grafik (8 data V1.1 + 5 data baru V2.0); urutan = urutan checklist
SERIES: tuple[SeriesDef, ...] = (
    SeriesDef("vpack", "Vpack", "V", "totalVoltage", 1),
    SeriesDef("current", "Current", "A", "totalCurrent", 1),
    SeriesDef("power", "Power", "kW", "power_kw", 2),
    SeriesDef("remain", "Remain Cap", "Ah", "remainCap", 1),
    SeriesDef("full", "FullCharge", "Ah", "fullCharge", 1),
    SeriesDef("soc", "SOC", "%", "soc", 1),
    SeriesDef("soh", "SOH", "%", "soh", 1),
    SeriesDef("temp", "Temperature Max", "°C", "temp_max_c", 0),
    SeriesDef("speed", "Speed", "km/h", "speed_kmh", 0),
    SeriesDef("diff", "Diff Voltage", "mV", "cell_delta_mv", 0),
    SeriesDef("inv", "Inverter", "°C", "inv_temp", 0),
    SeriesDef("motor", "BLDC Motor", "°C", "motor_temp", 0),
    SeriesDef("rpm", "Motor RPM", "rpm", "rpm", 0),
)
SERIES_BY_KEY = {s.key: s for s in SERIES}
DEFAULT_SELECTION = ("soc", "current", "power")

# Tabel ringkasan: (nama tampilan, satuan, kolom, desimal) - nama persis acuan
SUMMARY: tuple[tuple[str, str, str, int], ...] = (
    ("Vpack", "V", "totalVoltage", 1),
    ("Current", "A", "totalCurrent", 1),
    ("SOC", "%", "soc", 1),
    ("SOH", "%", "soh", 1),
    ("Cycle", "siklus", "cycle", 0),
    ("VCell MAX", "mV", "cell_max_mv", 0),
    ("VCell MIN", "mV", "cell_min_mv", 0),
    ("Diff Voltage", "mV", "cell_delta_mv", 0),
    ("Temperature", "°C", "temp_max_c", 0),
    ("Power (KW)", "kW", "power_kw", 1),
)

# Kartu KPI (baris kecil di bawah kartu utama): (nama, satuan, kolom, desimal)
KPI = (
    ("Voltage Diff Cell", "mV", "cell_delta_mv", 0),
    ("Max Battery Temp", "°C", "temp_max_c", 0),
    ("VCU InverterTemp", "°C", "inv_temp", 0),
    ("BLDC Motor Temp", "°C", "motor_temp", 0),
    ("Distance Trip", "km", "trip_km", 2),
)

# Alias: kolom acuan V1.1 <- nama sinyal di DBC lain (mis. DBC V2.0 'API_CAN_Protocol_R1_VCU').
# Dipakai hanya bila kolom acuan belum ada, jadi DBC lama tetap bekerja apa adanya.
ALIASES: dict[str, tuple[str, ...]] = {
    "totalVoltage": ("MeasuredPackVoltage", "Vpack", "PackVoltage"),
    "totalCurrent": ("BatteryCurrent", "PackCurrent", "Current"),
    "soc": ("BatterySOC", "SOC"),
    "soh": ("BatterySOH", "SOH"),
    "cycle": ("BatteryCycleCount",),
    "rpm": ("MotorRPM",),
    "rim": ("RimSize",),
    "inv_temp": ("InverterTemp",),
    "motor_temp": ("MotorTemp",),
    "prnd": ("PRND_Status",),
    "gear_mode": ("GearModeStatus",),
    "speed_meter": ("MeterSpeedKmh",),
    "design_ah": ("DesignPackCapacity",),
}

# Chip status (aktif bila nilai = 1): (sinyal, label)
STATUS_FLAGS = (
    ("LockMotorState", "Motor Locked"),
    ("BrakeState", "Rem aktif"),
    ("SideStandState", "Side stand turun"),
    ("PowerSavingModeFlag", "Saving Mode"),
    ("LimpHomeMode", "Emergency"),
    ("BatteryChargeStatus", "Charging"),
)

# Dihitung sebagai peringatan bila bernilai 1: (sinyal, label)
FAULT_FLAGS = (
    ("MotorError", "Motor error"), ("HallError", "Hall sensor error"),
    ("ThrottleError", "Throttle error"), ("ControllerError", "Controller error"),
    ("BrakeError", "Brake error"), ("OverCurrentFlag", "Over current"),
    ("OverVoltageFlag", "Over voltage"), ("UnderVoltageFlag", "Under voltage"),
    ("InverterOverTempFlag", "Inverter over temp"), ("MotorOverTempFlag", "Motor over temp"),
    ("BatteryOverChargeStatus", "Baterai over charge"),
    ("BatteryOverDischargeStatus", "Baterai over discharge"),
    ("BatteryChargeOverCurrent", "Charge over current"),
    ("BatteryDischargeOverCurrent", "Discharge over current"),
    ("BatteryOverTempStatus", "Baterai over temp"), ("BatteryUnderTempStatus", "Baterai under temp"),
)

PRND_LABEL = {
    0: "P",
    1: "R",
    2: "S",
    3: "D",
}
GEAR_MODE_LABEL = {0: "Parking", 1: "Mode (Drive)", 2: "Mode (Sport)", 3: "Reverse"}

# Pesan yang ditampilkan (baca-saja) di tab Kontrol
CONTROL_MESSAGES = ("VCU_Control_Command_V2", "METER_Control_Command")

# Pesan string ASCII (model/serial pack): tidak dimasukkan ke tabel lebar, dipakai tab Info pack
STRING_MESSAGES = ("BMS_Pack_Model_Str", "BMS_Cell_Model_Str", "BMS_Pack_Serial_Part1", "BMS_Pack_Serial_Part2")

# Nama kolom di file ekspor (kolom lain memakai nama DBC + satuan)
HEADER_NAMES = {
    "time": "Waktu",
    "totalVoltage": "Vpack (V)",
    "totalCurrent": "Current (A)",
    "soc": "SOC (%)",
    "soh": "SOH (%)",
    "cycle": "Cycle",
    "cell_max_mv": "VCell MAX (mV)",
    "cell_min_mv": "VCell MIN (mV)",
    "cell_delta_mv": "Diff Voltage (mV)",
    "temp_max_c": "Temperature (°C)",
    "power_kw": "Power (kW)",
    "speed_kmh": "Speed (km/h)",
    "trip_km": "Distance Trip (km)",
}

DERIVED_UNITS = {
    "power_kw": "kW", "cell_sum_v": "V", "cell_min_mv": "mV", "cell_max_mv": "mV",
    "cell_avg_mv": "mV", "cell_delta_mv": "mV", "temp_min_c": "°C", "temp_max_c": "°C",
    "temp_delta_c": "°C", "speed_kmh": "km/h", "trip_km": "km", "remainCap": "Ah", "fullCharge": "Ah",
}


def fmt_num(x: float, decimals: int = 1) -> str:
    """Angka gaya Indonesia: koma desimal, minus tipografis; NaN -> tanda hubung."""
    if x != x:  # NaN
        return "—"
    return f"{x:.{decimals}f}".replace(".", ",").replace("-", "−")
