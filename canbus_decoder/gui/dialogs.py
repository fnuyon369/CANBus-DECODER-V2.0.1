"""Dialog Pengaturan: parameter kendaraan untuk kecepatan, jarak trip, dan odometer."""
from __future__ import annotations

import copy

from PySide6 import QtWidgets

from ..settings import Settings


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, st: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Setting")
        self.st = copy.copy(st)
        form = QtWidgets.QFormLayout(self)
        self.gear = self._spin(st.gear_ratio, 0.1, 50, 2)
        self.side = self._spin(st.tire_sidewall_mm, 0, 300, 0)
        self.rim = self._spin(st.default_rim_inch, 6, 30, 0)
        self.odo = self._spin(st.start_odo_km, 0, 1_000_000, 1)
        form.addRow("Gear Ratio : Wheel", self.gear)
        form.addRow("Sidewall Height (mm)", self.side)
        form.addRow("Default Velg Size (inci)", self.rim)
        form.addRow("Odometer start (km)", self.odo)
        note = QtWidgets.QLabel("Kecepatan memakai sinyal OddometerKm bila ada; jika tidak, dihitung dari\n"
                                "RPM motor, ukuran pelek, sidewall, dan rasio gigi. Jarak trip = integral\n"
                                "kecepatan; Odo = odometer awal + trip. Berlaku saat data dimuat ulang.")
        note.setProperty("class", "m")
        form.addRow(note)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    @staticmethod
    def _spin(v: float, lo: float, hi: float, nd: int) -> QtWidgets.QDoubleSpinBox:
        s = QtWidgets.QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(nd)
        s.setValue(v)
        return s

    def values(self) -> Settings:
        s = self.st
        s.gear_ratio, s.tire_sidewall_mm = self.gear.value(), self.side.value()
        s.default_rim_inch, s.start_odo_km = self.rim.value(), self.odo.value()
        return s
