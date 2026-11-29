"""Dimming, energi (kWh), dan biaya listrik (PRD: Dimming; Energi dan biaya)."""
from __future__ import annotations

from .model import DesignError, LampSpec

# ==================================================================================================
# KONSTANTA BATAS LEVEL PEREDUPAN (DIMMING)
# Fungsi: Menetapkan rentang nilai faktor peredupan yang diizinkan sistem, yaitu minimum 10% (0.1)
# hingga maksimum 100% / menyala penuh (1.0).
# ==================================================================================================
LEVEL_MIN = 0.1
LEVEL_MAX = 1.0


def validate_level(level: float) -> float:
    """
    Fitur: Validasi Rentang Level Dimming.
    Cara kerja: Memeriksa apakah nilai level peredupan yang diminta berada di antara 0,1 (10%)
    hingga 1,0 (100%) dengan toleransi floating-point (1e-12). Jika di luar rentang, fungsi
    melempar DesignError; jika valid, mengembalikan nilai dalam tipe float.
    """
    if not (LEVEL_MIN - 1e-12 <= level <= LEVEL_MAX + 1e-12):
        raise DesignError("Level dimming harus antara 0,1 dan 1,0 (10%–100%).")
    return float(level)


def effective_level(spec: LampSpec, requested: float) -> float:
    """
    Fitur: Penentuan Level Dimming Efektif Berdasarkan Spesifikasi Lampu.
    Cara kerja: Memvalidasi nilai dimming yang diminta pengguna, lalu mengecek atribut `dimmable`
    pada katalog lampu. Jika lampu mendukung peredupan (True), nilai permintaan dipakai; jika
    tidak mendukung atau datanya kosong (False/None), sistem memaksa level tetap di 1,0 (100%).
    """
    validate_level(requested)
    return float(requested) if spec.dimmable is True else 1.0


def lamp_power(p_nominal_w: float, level: float, f: float) -> float:
    """
    Fitur: Kalkulasi Daya Listrik Aktual Lampu Saat Diredupkan (Watt).
    Cara kerja: Menghitung konsumsi daya aktual dengan memperhitungkan beban dasar minimum driver
    LED (`f`) menggunakan rumus P = P_nom · (f + (1 − f) · level), sehingga penurunan daya tidak
    selalu linear hingga nol saat lampu diredupkan.
    """
    return p_nominal_w * (f + (1.0 - f) * level)


def lamp_lumen(lumen_nominal: float, level: float) -> float:
    """
    Fitur: Kalkulasi Fluks Cahaya Aktual Lampu Saat Diredupkan (Lumen).
    Cara kerja: Menghitung keluaran cahaya aktual secara proporsional linear terhadap level
    peredupan efektifnya menggunakan rumus Φ = level · Φ_nominal untuk input simulasi fotometri.
    """
    return level * lumen_nominal


def energy_cost(powers_w: list[float], hours_per_day: float, days_per_month: float, rp_per_kwh: float) -> dict:
    """
    Fitur: Kalkulator Konsumsi Energi (kWh) & Estimasi Biaya Listrik.
    Cara kerja: Memvalidasi parameter durasi pakai (jam/hari dan hari/bulan) serta tarif listrik,
    menjumlahkan daya aktual seluruh lampu terpasang, lalu mengonversinya menjadi pemakaian energi
    bulanan (kWh) serta estimasi tagihan biaya bulanan dan tahunan dalam satuan Rupiah.
    """
    # ==============================================================================================
    # 1. VALIDASI DURASI PEMAKAIAN & TARIF LISTRIK
    # Fungsi: Memastikan jam operasional berada di rentang 0–24 jam, jumlah hari dalam sebulan
    # antara 0–31 hari, dan tarif dasar listrik (Rp/kWh) tidak bernilai negatif.
    # ==============================================================================================
    if hours_per_day < 0 or hours_per_day > 24:
        raise DesignError("Jam pakai per hari harus antara 0 dan 24.")
    if days_per_month < 0 or days_per_month > 31:
        raise DesignError("Hari per bulan harus antara 0 dan 31.")
    if rp_per_kwh < 0:
        raise DesignError("Tarif listrik tidak boleh negatif.")

    # ==============================================================================================
    # 2. PERHITUNGAN KWH & AKUMULASI TAGIHAN RUPIAH
    # Fungsi: Mengalikan total daya (Watt) dengan durasi pakai bulanan lalu dibagi 1000 untuk
    # memperoleh kWh/bulan, kemudian dikalikan tarif per kWh untuk mendapatkan biaya bulanan
    # (nilai eksak dan pembulatan Rupiah utuh) serta proyeksi biaya tahunan (12 bulan).
    # ==============================================================================================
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
