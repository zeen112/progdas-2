"""Arus dan drop tegangan sirkuit satu fase lewat pandapower (F10, modul wajib).

pandapower menghitung beban tiga fase seimbang. Untuk daya dan kabel yang sama, drop persen satu fase
(kabel fase + netral) = 6 × drop persen tiga fase, jadi R dan X kabel dikali 6 sebelum dimasukkan.
Tidak ada rumus tangan pengganti: bila pandapower gagal, galatnya dilaporkan apa adanya.
"""
from __future__ import annotations

import math

import numpy as np

from .model import DesignError

# ==================================================================================================
# KONSTANTA PARAMETER KABEL & TEGANGAN SISTEM
# Fungsi: Menyimpan nilai referensi resistansi (R) dan reaktansi (X) kabel tembaga, faktor pengali
# konversi sistem tiga fase ke satu fase (6x), serta tegangan nominal kerja (230 V / 0,4 kV).
# ==================================================================================================
CABLE_R_OHM_PER_KM = {1.5: 12.1, 2.5: 7.41}
DEFAULT_X_OHM_PER_KM = 0.08
SINGLE_PHASE_FACTOR = 6.0   # PRD: ΔV%(1 fase) = 6 × ΔV%(3 fase)
V_PHASE = 230.0             # V, satu fase
V_LINE_KV = 0.4             # kV, bus tiga fase pada model pandapower


def _import_pandapower():
    """
    Fitur: Pemuat Library Simulasi Aliran Daya (pandapower).
    Cara kerja: Melakukan impor pustaka pandapower secara dinamis saat dibutuhkan. Jika pustaka
    tidak terpasang atau rusak, fungsi langsung melempar galat asli (RuntimeError) tanpa fallback
    ke rumus manual sesuai aturan modul wajib.
    """
    try:
        import pandapower as pp
    except Exception as exc:  # pandapower wajib: laporkan galat asli, jangan ganti rumus tangan
        raise RuntimeError(f"pandapower wajib tetapi tidak bisa dimuat: {exc!r}") from exc
    return pp


def analyze_circuit(power_w: float, reactive_var: float, length_m: float, cross_section_mm2: float,
                    *, r_ohm_per_km: float | None = None, x_ohm_per_km: float | None = None,
                    max_drop_percent: float = 5.0) -> dict:
    """
    Fitur: Simulasi Aliran Daya & Jatuh Tegangan (Voltage Drop) Sirkuit Satu Fase.
    Cara kerja: Memvalidasi spesifikasi kabel dan beban, membangun topologi jaringan 2-bus di
    pandapower dengan kompensasi impedansi 6x untuk sirkuit satu fase, menjalankan solver aliran
    daya (runpp), lalu mengonversi hasil tegangan pu dan arus saluran menjadi nilai arus aktual (A)
    serta drop tegangan (V dan %) pada sisi beban.
    """
    # ==============================================================================================
    # 1. VALIDASI INPUT BEBAN & IMPEDANSI KABEL
    # Fungsi: Memastikan nilai daya tidak negatif, panjang kabel > 0, dan menentukan nilai R serta X
    # kabel (dari tabel standar 1,5 mm² / 2,5 mm² atau nilai kustom yang diisi pengguna).
    # ==============================================================================================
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

    # ==============================================================================================
    # 2. PEMBENTUKAN MODEL TOPOLOGI JARINGAN DI PANDAPOWER
    # Fungsi: Membuat jaringan 50 Hz berisi dua bus (sumber dan beban), menghubungkan sumber tegangan
    # ideal (ext_grid 1,0 pu), memasang penghantar kabel dengan R dan X yang dikali 6 agar ekuivalen
    # dengan rugi-rugi fase + netral satu fase, lalu memasang beban P (MW) dan Q (MVAr).
    # ==============================================================================================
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

    # ==============================================================================================
    # 3. EKSEKUSI SOLVER POWER FLOW (RUNPP)
    # Fungsi: Menjalankan perhitungan iteratif aliran daya Newton-Raphson pada jaringan dan
    # memastikan solusi mencapai titik konvergen sebelum membaca hasil simulasi.
    # ==============================================================================================
    pp.runpp(net, numba=False)  # galat konvergensi dibiarkan naik apa adanya
    if not bool(net.converged):
        raise RuntimeError("pandapower tidak konvergen untuk sirkuit ini.")

    # ==============================================================================================
    # 4. KONVERSI HASIL SIMULASI KE BESARAN SATU FASE
    # Fungsi: Menghitung persentase dan selisih tegangan jatuh (drop_v) dari penurunan per-unit
    # bus beban, serta mengubah arus saluran 3-fase pandapower menjadi arus 1-fase (230 V)
    # dengan perbandingan daya setara, lalu mengecek apakah melewati batas toleransi.
    # ==============================================================================================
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
    """
    Fitur: Kalkulator Daya Reaktif Beban (Q).
    Cara kerja: Menghitung besar daya reaktif dalam satuan VAR dari daya aktif (Watt) dan
    faktor daya ($\cos \varphi$) menggunakan identitas segitiga daya $Q = P \cdot \tan(\arccos(\text{PF}))$
    sebagai input beban reaktif ke dalam solver pandapower.
    """
    return power_w * float(np.tan(np.arccos(power_factor)))
