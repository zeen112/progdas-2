"""Dimming, energi (kWh), dan biaya listrik (PRD: Dimming; Energi dan biaya)."""
from __future__ import annotations

from .model import DesignError, LampSpec

LEVEL_MIN = 0.1
LEVEL_MAX = 1.0


def validate_level(level: float) -> float:
    if not (LEVEL_MIN - 1e-12 <= level <= LEVEL_MAX + 1e-12):
        raise DesignError("Level dimming harus antara 0,1 dan 1,0 (10%–100%).")
    return float(level)


def effective_level(spec: LampSpec, requested: float) -> float:
    """Lampu yang tidak bisa diredupkan atau datanya kosong tetap di level 1,0."""
    validate_level(requested)
    return float(requested) if spec.dimmable is True else 1.0


def lamp_power(p_nominal_w: float, level: float, f: float) -> float:
    """P = P_nom · (f + (1 − f) · level)."""
    return p_nominal_w * (f + (1.0 - f) * level)


def lamp_lumen(lumen_nominal: float, level: float) -> float:
    """Φ = level · Φ_nominal."""
    return level * lumen_nominal


def energy_cost(powers_w: list[float], hours_per_day: float, days_per_month: float, rp_per_kwh: float) -> dict:
    """kWh/bulan = Σ P · jam/hari · hari/bulan / 1000; biaya = kWh · tarif; per tahun = per bulan × 12."""
    if hours_per_day < 0 or hours_per_day > 24:
        raise DesignError("Jam pakai per hari harus antara 0 dan 24.")
    if days_per_month < 0 or days_per_month > 31:
        raise DesignError("Hari per bulan harus antara 0 dan 31.")
    if rp_per_kwh < 0:
        raise DesignError("Tarif listrik tidak boleh negatif.")
    kwh_month = sum(powers_w) * hours_per_day * days_per_month / 1000.0
    rp_month = kwh_month * rp_per_kwh
    rp_year = rp_month * 12.0
    return {
        "total_watt": float(sum(powers_w)),
        "kwh_month": kwh_month,
        "rp_month_exact": rp_month,
        "rp_month": int(round(rp_month)),   # rupiah utuh, dipakai di layar dan PDF
        "rp_year": int(round(rp_year)),
        "rp_per_kwh": float(rp_per_kwh),
        "hours_per_day": float(hours_per_day),
        "days_per_month": float(days_per_month),
    }
