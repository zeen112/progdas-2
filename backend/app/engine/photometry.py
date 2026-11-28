"""Heatmap lux titik demi titik pada bidang kerja (PRD: "Heatmap lux").

Intensitas I(θ) = I0·cos^m(θ), m = ln 0,5 / ln cos(θ½), I0 = (m+1)·Φ/(2π),
E = I0·h^(m+1) / (h² + r²)^((m+3)/2). Lux = Σ E · level · LLF + k · rata-rata lux langsung.
"""
from __future__ import annotations

import math

import numpy as np

from .geometry import cell_center_grid
from .model import DesignError


def beam_exponent(beam_deg: float) -> float:
    """Eksponen m dari sudut sebar penuh (intensitas turun ke 50% pada θ½ = sudut/2)."""
    if not (0 < beam_deg < 180):
        raise DesignError("Sudut sebar lampu harus antara 0° dan 180°.")
    half = math.radians(beam_deg / 2.0)
    return math.log(0.5) / math.log(math.cos(half))


def direct_lux(px, py, lamp_x: float, lamp_y: float, lumen: float, beam_deg: float, h_m: float):
    """Lux langsung satu lampu di titik (px, py) pada bidang kerja; h_m = tinggi plafon − tinggi bidang kerja."""
    if h_m <= 0:
        raise DesignError("Tinggi plafon harus lebih besar dari tinggi bidang kerja.")
    m = beam_exponent(beam_deg)
    i0 = (m + 1.0) * lumen / (2.0 * math.pi)
    r2 = (np.asarray(px, dtype=float) - lamp_x) ** 2 + (np.asarray(py, dtype=float) - lamp_y) ** 2
    return i0 * h_m ** (m + 1.0) / (h_m * h_m + r2) ** ((m + 3.0) / 2.0)


def compute_heatmap(poly, sources, h_m: float, llf: float, k: float, grid_m: float) -> dict:
    """Heatmap pada titik tengah sel grid yang berada di dalam poligon.

    sources: daftar (x, y, lumen_efektif, sudut_sebar) — lumen_efektif sudah memuat level dimming.
    Mengembalikan dict dengan sumbu, mask, matriks lux (nan di luar poligon) dan statistik.
    """
    xs, ys, mask = cell_center_grid(poly, grid_m)
    gx, gy = np.meshgrid(xs, ys)
    px = gx[mask]
    py = gy[mask]
    if px.size == 0:
        raise DesignError("Denah terlalu kecil untuk jarak grid ini; kecilkan jarak grid.")
    direct = np.zeros(px.shape, dtype=float)
    for (lx, ly, lm, beam) in sources:
        direct += direct_lux(px, py, lx, ly, lm, beam, h_m)
    direct *= llf
    direct_mean = float(direct.mean())
    lux = direct + k * direct_mean
    full = np.full(mask.shape, np.nan)
    full[mask] = lux
    avg = float(lux.mean())
    mn = float(lux.min())
    mx = float(lux.max())
    return {
        "xs": xs, "ys": ys, "mask": mask, "lux": full,
        "stats": {
            "avg": avg, "min": mn, "max": mx,
            "u0": (mn / avg) if avg > 0 else None,
            "direct_avg": direct_mean,
            "points": int(px.size),
        },
    }
