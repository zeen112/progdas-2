"""Tipe data inti mesin hitung (tanpa ketergantungan ke FastAPI).

Nilai kosong (None) berarti data tidak tersedia di sumber. Mesin tidak pernah
menebaknya; yang boleh hanya sudut sebar bawaan 120° dan faktor daya bawaan 0,9,
dan keduanya selalu ditandai sebagai asumsi di hasil.
"""
from __future__ import annotations

from dataclasses import dataclass, field


class DesignError(ValueError):
    """Masukan desain tidak valid. Pesan selalu berbahasa Indonesia agar bisa tampil apa adanya."""


@dataclass(frozen=True)
class LampSpec:
    id: str
    name: str
    watt: float | None = None
    lumen: float | None = None
    cri: float | None = None
    beam_deg: float | None = None
    dimmable: bool | None = None
    power_factor: float | None = None
    cct_min_k: float | None = None
    cct_max_k: float | None = None


@dataclass
class PlacedLamp:
    spec: LampSpec
    x: float
    y: float
    dim_level: float = 1.0


@dataclass
class Params:
    """Asumsi perhitungan. Semuanya ditampilkan sebagai asumsi di layar dan PDF."""
    llf: float = 0.8              # faktor kehilangan cahaya (asumsi PRD)
    cu: float = 0.6               # koefisien pemanfaatan, hanya untuk metode lumen (asumsi PRD)
    reflection_k: float = 0.10    # faktor pantulan sederhana (asumsi PRD)
    grid_m: float = 0.25          # jarak titik heatmap
    dim_min_power_f: float = 0.1  # daya minimum driver saat diredupkan (asumsi PRD)
    default_beam_deg: float = 120.0  # dipakai bila sudut sebar lampu kosong (asumsi PRD)
    default_power_factor: float = 0.9  # dipakai bila faktor daya lampu kosong (asumsi PRD)
    max_drop_percent: float = 5.0  # batas drop tegangan, belum dicocokkan dengan PUIL 2011 (asumsi PRD)

    def validate(self) -> None:
        if not (0 < self.llf <= 1):
            raise DesignError("LLF harus lebih besar dari 0 dan paling besar 1.")
        if not (0 < self.cu <= 1):
            raise DesignError("CU harus lebih besar dari 0 dan paling besar 1.")
        if not (0 <= self.reflection_k <= 1):
            raise DesignError("Faktor pantulan (k) harus antara 0 dan 1.")
        if not (0.05 <= self.grid_m <= 2.0):
            raise DesignError("Jarak grid heatmap harus antara 0,05 m dan 2 m.")
        if not (0 <= self.dim_min_power_f < 1):
            raise DesignError("Daya minimum driver (f) harus antara 0 dan kurang dari 1.")
        if not (0 < self.default_beam_deg < 180):
            raise DesignError("Sudut sebar bawaan harus antara 0° dan 180°.")
        if not (0 < self.default_power_factor <= 1):
            raise DesignError("Faktor daya bawaan harus lebih besar dari 0 dan paling besar 1.")
        if self.max_drop_percent <= 0:
            raise DesignError("Batas drop tegangan harus lebih besar dari 0.")


@dataclass
class Assumption:
    key: str
    label: str
    value: str
    note: str = ""


@dataclass
class Notes:
    """Penampung peringatan/asumsi yang terpakai saat analisis."""
    assumptions: list[Assumption] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_assumption(self, key: str, label: str, value: str, note: str = "") -> None:
        if not any(a.key == key for a in self.assumptions):
            self.assumptions.append(Assumption(key, label, value, note))

    def warn(self, msg: str) -> None:
        if msg not in self.warnings:
            self.warnings.append(msg)
