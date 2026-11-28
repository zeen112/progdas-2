"""Membuat dua desain contoh untuk demo (Fase 5) dengan mesin yang sama dengan aplikasi.

    python backend/tools/make_demo_designs.py

Posisi lampu berasal dari saran otomatis (metode lumen + penyesuaian heatmap), bukan ditulis tangan, sehingga angka
di desain contoh selalu konsisten dengan mesin. Tarif, panjang kabel, dan jam pakai di bawah adalah contoh, bukan data.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import store  # noqa: E402
from app.engine import analysis, lumen  # noqa: E402

DATA = store.DATA_DIR
OUT = Path(__file__).resolve().parents[1] / "designs"


def build(name, poly, ceiling, plane, standard_id, type_id, lamp_id, target, cost, circuits_spec):
    catalog = store.load_catalog(DATA / "lamps.csv")
    params = {"llf": 0.8, "cu": 0.6, "reflection_k": 0.10, "grid_m": 0.25}
    s = lumen.suggest(poly, ceiling, plane, catalog[lamp_id], target, analysis.parse_params(params))
    lamps = [{"catalog_id": lamp_id, "x_m": round(x, 2), "y_m": round(y, 2), "dim_level": 1.0} for x, y in s["positions"]]
    circuits, start = [], 0
    for cid, count, length, section in circuits_spec(len(lamps)):
        circuits.append({"id": cid, "name": f"Sirkuit {cid[1:]}", "lamp_indices": list(range(start, start + count)), "length_m": length, "cross_section_mm2": section})
        start += count
    return {"version": 1, "name": name,
            "room": {"polygon_m": poly, "ceiling_height_m": ceiling, "work_plane_height_m": plane, "type_id": type_id},
            "standard_id": standard_id, "lamps": lamps,
            "params": {**params, "dim_min_power_f": 0.1, "default_beam_deg": 120, "default_power_factor": 0.9, "max_drop_percent": 5},
            "cost": cost, "circuits": circuits}, s


def main():
    tariffs = store.load_tariffs(DATA / "tariffs.json")
    catalog, standards = store.load_catalog(DATA / "lamps.csv"), store.load_standards(DATA / "standards.json")
    specs = [
        ("demo-ruang-kelas-10x8", build(
            "Demo: Ruang kelas 10 x 8 m (SNI 6197:2020)", [[0, 0], [10, 0], [10, 8], [0, 8]], 3.0, 0.75,
            "sni_6197_2020", "ruang_kelas", "PH-EC17", 350,
            {"tariff_id": "B-2", "rp_per_kwh": tariffs["tariffs"]["B-2"]["rp_per_kwh"], "hours_per_day": 8, "days_per_month": 30},
            lambda n: [("S1", n // 2, 12, 2.5), ("S2", n - n // 2, 15, 2.5)])),
        ("demo-kamar-tidur", build(
            "Demo: Kamar tidur 4 x 3,5 m (SNI 03-6575-2001)", [[0, 0], [4, 0], [4, 3.5], [0, 3.5]], 2.8, 0.75,
            "sni_03_6575_2001", "kamar_tidur", "PH-WIZ9", 120,
            {"tariff_id": "R-1-1300", "rp_per_kwh": tariffs["tariffs"]["R-1-1300"]["rp_per_kwh"], "hours_per_day": 6, "days_per_month": 30},
            lambda n: [("S1", n, 8, 1.5)])),
    ]
    for design_id, (design, sug) in specs:
        res = analysis.analyze_design(design, catalog, standards, tariffs, include_grid=False)
        store.save_design(OUT, design_id, design)
        c = res["compliance"]["items"]
        print(f"{design_id}: {len(design['lamps'])} lampu (metode lumen {sug['n_lumen']}), lux rata-rata {res['lux']['avg']:.1f}, "
              f"lux {c['lux']['label']}, W/m2 {c['lpd']['label']}, CRI {c['cri']['label']}, {res['energy']['kwh_month']:.1f} kWh/bulan, Rp {res['energy']['rp_month']:,}")


if __name__ == "__main__":
    main()
