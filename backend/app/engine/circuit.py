"""Arus dan drop tegangan sirkuit satu fase lewat pandapower (F10, modul wajib).

pandapower menghitung beban tiga fase seimbang. Untuk daya dan kabel yang sama, drop persen satu fase
(kabel fase + netral) = 6 × drop persen tiga fase, jadi R dan X kabel dikali 6 sebelum dimasukkan.
Tidak ada rumus tangan pengganti: bila pandapower gagal, galatnya dilaporkan apa adanya.
"""
from __future__ import annotations

import math

import numpy as np

from .model import DesignError

# Data kabel tembaga — asumsi PRD (R dari IEC 60228 pada 20 °C, dari ingatan penulis PRD, belum diverifikasi;
# X adalah asumsi). Bisa ditimpa per sirkuit lewat parameter r_ohm_per_km / x_ohm_per_km.
CABLE_R_OHM_PER_KM = {1.5: 12.1, 2.5: 7.41}
DEFAULT_X_OHM_PER_KM = 0.08
SINGLE_PHASE_FACTOR = 6.0   # PRD: ΔV%(1 fase) = 6 × ΔV%(3 fase)
V_PHASE = 230.0             # V, satu fase
V_LINE_KV = 0.4             # kV, bus tiga fase pada model pandapower


def _import_pandapower():
    try:
        import pandapower as pp
    except Exception as exc:  # pandapower wajib: laporkan galat asli, jangan ganti rumus tangan
        raise RuntimeError(f"pandapower wajib tetapi tidak bisa dimuat: {exc!r}") from exc
    return pp


def analyze_circuit(power_w: float, reactive_var: float, length_m: float, cross_section_mm2: float,
                    *, r_ohm_per_km: float | None = None, x_ohm_per_km: float | None = None,
                    max_drop_percent: float = 5.0) -> dict:
    """Arus (A) dan drop tegangan (V dan %) satu sirkuit.

    Langkah: bus 0,4 kV + ext_grid, satu line ke bus beban (R, X × 6), satu load P dan Q, runpp,
    drop = (1 − vm_pu bus beban) × 100%. Arus satu fase diturunkan dari arus saluran hasil pandapower
    dengan konversi daya setara: I(1 fase) = I(3 fase) × √3 · 400 V / 230 V.
    """
    if power_w < 0:
        raise DesignError("Daya sirkuit tidak boleh negatif.")
    if length_m <= 0:
        raise DesignError("Panjang kabel harus lebih besar dari 0 m.")
    if r_ohm_per_km is None:
        if cross_section_mm2 not in CABLE_R_OHM_PER_KM:
            raise DesignError("Penampang kabel yang tersedia: 1,5 mm² atau 2,5 mm² (atau isi nilai R kabel sendiri).")
        r_ohm_per_km = CABLE_R_OHM_PER_KM[cross_section_mm2]
    if x_ohm_per_km is None:
        x_ohm_per_km = DEFAULT_X_OHM_PER_KM
    if r_ohm_per_km <= 0 or x_ohm_per_km < 0:
        raise DesignError("Nilai R kabel harus lebih besar dari 0 dan X kabel tidak boleh negatif.")

    pp = _import_pandapower()
    net = pp.create_empty_network(f_hz=50.0)
    b_src = pp.create_bus(net, vn_kv=V_LINE_KV, name="sumber")
    b_load = pp.create_bus(net, vn_kv=V_LINE_KV, name="beban")
    pp.create_ext_grid(net, bus=b_src, vm_pu=1.0)
    pp.create_line_from_parameters(
        net, b_src, b_load, length_km=length_m / 1000.0,
        r_ohm_per_km=r_ohm_per_km * SINGLE_PHASE_FACTOR,
        x_ohm_per_km=x_ohm_per_km * SINGLE_PHASE_FACTOR,
        c_nf_per_km=0.0, max_i_ka=1.0,  # max_i_ka hanya syarat pandapower; kapasitas hantar arus tidak dinilai di MVP
        name="kabel")
    pp.create_load(net, b_load, p_mw=power_w / 1e6, q_mvar=reactive_var / 1e6)
    pp.runpp(net, numba=False)  # galat konvergensi dibiarkan naik apa adanya
    if not bool(net.converged):
        raise RuntimeError("pandapower tidak konvergen untuk sirkuit ini.")

    vm_load = float(net.res_bus.at[b_load, "vm_pu"])
    drop_percent = (1.0 - vm_load) * 100.0
    i3_a = float(net.res_line.at[0, "i_ka"]) * 1000.0
    i1_a = i3_a * math.sqrt(3.0) * (V_LINE_KV * 1000.0) / V_PHASE
    return {
        "current_a": i1_a,
        "drop_percent": drop_percent,
        "drop_v": drop_percent / 100.0 * V_PHASE,
        "max_drop_percent": max_drop_percent,
        "exceeds_limit": drop_percent > max_drop_percent,
        "power_w": power_w,
        "reactive_var": reactive_var,
        "length_m": length_m,
        "cross_section_mm2": cross_section_mm2,
        "r_ohm_per_km": r_ohm_per_km,
        "x_ohm_per_km": x_ohm_per_km,
        "pandapower_version": pp.__version__,
    }


def reactive_from_pf(power_w: float, power_factor: float) -> float:
    """Q = P · tan φ, φ = arccos(faktor daya)."""
    return power_w * float(np.tan(np.arccos(power_factor)))
