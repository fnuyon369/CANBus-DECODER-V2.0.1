"""Parser DBC minimal dan dekoder sinyal (vektorisasi dengan numpy).

Hanya bagian DBC yang dibutuhkan yang diparsing: BO_ (pesan) dan SG_ (sinyal).
Mendukung Motorola (@0) dan Intel (@1), signed/unsigned, scale/offset.
Sinyal multiplexed belum didukung (dilewati dengan peringatan).
"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

EXT_ID_MASK = 0x1FFFFFFF  # DBC menyimpan ID extended dengan bit 31 menyala

_RE_BO = re.compile(r"^BO_\s+(\d+)\s+([^:\s]+)\s*:\s*(\d+)\s+(\S+)")
_RE_VAL = re.compile(r"^VAL_\s+(\d+)\s+(\S+)\s+(.*);\s*$")
_RE_VAL_PAIR = re.compile(r'(-?\d+)\s+"([^"]*)"')
_RE_SG = re.compile(
    r"^\s*SG_\s+([^\s:]+)\s*(?:(M|m\d+M?)\s*)?:\s*(\d+)\|(\d+)@([01])([+-])\s*"
    r"\(\s*([^,\s]+)\s*,\s*([^)\s]+)\s*\)\s*\[\s*([^|\s]*)\s*\|\s*([^\]\s]*)\s*\]\s*\"([^\"]*)\""
)


@dataclass(frozen=True)
class Signal:
    name: str
    start: int
    length: int
    little_endian: bool  # True = Intel (@1), False = Motorola (@0)
    signed: bool
    scale: float
    offset: float
    unit: str
    mux: str | None = None
    choices: dict = field(default_factory=dict, compare=False, hash=False)  # {nilai: teks} dari VAL_

    def bit_positions(self) -> list[int]:
        """Posisi bit (byte*8 + bit) dari MSB ke LSB."""
        if self.little_endian:
            return [self.start + i for i in range(self.length)][::-1]
        pos, cur = [], self.start
        for _ in range(self.length):
            pos.append(cur)
            cur = cur + 15 if cur % 8 == 0 else cur - 1
        return pos

    @property
    def max_byte(self) -> int:
        """Indeks byte tertinggi yang dipakai sinyal (untuk cek DLC)."""
        return max(p >> 3 for p in self.bit_positions())


@dataclass
class Message:
    can_id: int  # sudah di-mask (tanpa bit 31)
    name: str
    dlc: int
    sender: str
    signals: list[Signal] = field(default_factory=list)


@dataclass
class Dbc:
    messages: dict[int, Message]

    @property
    def ids(self) -> np.ndarray:
        return np.array(sorted(self.messages), dtype=np.uint32)

    def by_name(self, name: str) -> Message:
        for m in self.messages.values():
            if m.name == name:
                return m
        raise KeyError(name)

    @classmethod
    def load(cls, path: str | Path) -> "Dbc":
        messages: dict[int, Message] = {}
        cur: Message | None = None
        for line in Path(path).read_text(encoding="latin1").splitlines():
            m = _RE_BO.match(line)
            if m:
                cid = int(m[1]) & EXT_ID_MASK
                cur = Message(cid, m[2], int(m[3]), m[4])
                if cid in messages:
                    warnings.warn(f"ID DBC ganda: 0x{cid:08X}")
                messages[cid] = cur
                continue
            s = _RE_SG.match(line)
            if s and cur is not None:
                if s[2]:
                    warnings.warn(f"Sinyal multiplexed dilewati: {cur.name}.{s[1]}")
                    continue
                cur.signals.append(
                    Signal(
                        name=s[1], start=int(s[3]), length=int(s[4]),
                        little_endian=s[5] == "1", signed=s[6] == "-",
                        scale=float(s[7]), offset=float(s[8]), unit=s[11],
                    )
                )
                continue
            v = _RE_VAL.match(line)
            if v:
                msg = messages.get(int(v[1]) & EXT_ID_MASK)
                if msg is not None:
                    pairs = {int(a): b for a, b in _RE_VAL_PAIR.findall(v[3])}
                    for sig in msg.signals:
                        if sig.name == v[2]:
                            sig.choices.update(pairs)
        return cls(messages)


def decode_signal(sig: Signal, data: np.ndarray, dlc: np.ndarray) -> np.ndarray:
    """Dekode satu sinyal untuk banyak frame sekaligus.

    data: array (N, 8) uint8; dlc: array (N,). Frame yang DLC-nya terlalu
    pendek untuk sinyal ini menghasilkan NaN (bukan 0).
    """
    raw = np.zeros(len(data), dtype=np.uint64)
    for p in sig.bit_positions():
        bit = (data[:, p >> 3] >> np.uint8(p & 7)) & np.uint8(1)
        raw = (raw << np.uint64(1)) | bit.astype(np.uint64)
    val = raw.astype(np.int64)
    if sig.signed and sig.length < 64:
        val = np.where(val >= (1 << (sig.length - 1)), val - (1 << sig.length), val)
    phys = val.astype(np.float64) * sig.scale + sig.offset
    phys[dlc <= sig.max_byte] = np.nan
    return phys
