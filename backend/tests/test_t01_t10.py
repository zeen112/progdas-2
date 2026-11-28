"""Tes T1 sampai T10 dari bagian "Pengujian dan risiko" PRD.

Angka acuan di bawah disalin dari tabel PRD dan TIDAK diubah supaya lulus.
Setiap tes mencatat acuan, hasil sebenarnya, dan selisihnya lewat fixture `record`.
"""
import json
import math

import pytest

from app import store
from app.engine import cost, lumen
from app.engine.analysis import analyze_design
from app.engine.circuit import analyze_circuit, reactive_from_pf
from app.engine.geometry import polygon_area
from app.engine.model import DesignError, LampSpec
from app.engine.photometry import direct_lux

CATALOG = store.load_catalog()
STANDARDS = store.load_standards()
TARIFFS = store.load_tariffs()
RECT_10x8 = [[0, 0], [10, 0], [10, 8], [0, 8]]


def rel_pct(actual, ref):
    return (actual - ref) / ref * 100.0


def t6_design(k=0.10):
    cols, rows = 9, 5  # grid 9 × 5, titik tengah sel
    lamps = [{"catalog_id": "PH-EC17", "x_m": (i + 0.5) * 10 / cols, "y_m": (j + 0.5) * 8 / rows, "dim_level": 1.0}
             for j in range(rows) for i in range(cols)]
    return {"version": 1, "name": "Kelas 10 x 8",
            "room": {"polygon_m": RECT_10x8, "ceiling_height_m": 3.0, "work_plane_height_m": 0.75, "type_id": "ruang_kelas"},
            "standard_id": "sni_6197_2020", "lamps": lamps,
            "params": {"llf": 0.8, "cu": 0.6, "reflection_k": k, "grid_m": 0.25},
            "cost": {"tariff_id": "B-2", "rp_per_kwh": 1444.70, "hours_per_day": 8, "days_per_month": 30},
            "circuits": []}


def test_T1_jumlah_lampu_metode_lumen(record):
    r = lumen.lumen_method(350, 80, 1300, 0.8, 0.6)
    watt = r["n"] * 17
    lpd = watt / 80
    n_ok = r["n"] == 45 and round(r["n_exact"], 2) == 44.87
    lpd_ok = abs(lpd - 9.56) <= 0.01
    record("T1", "N (metode lumen), N persis", "44,87 → 45 lampu", f"{r['n_exact']:.4f} → {r['n']} lampu", "persis", n_ok)
    record("T1", "Daya total", "765 W", f"{watt:g} W", "persis", watt == 765)
    record("T1", "W/m²", "9,56", f"{lpd:.4f}", "± 0,01", lpd_ok, diff=f"{lpd - 9.56:+.4f}")
    assert n_ok and watt == 765 and lpd_ok


def test_T2_lux_tepat_di_bawah_lampu(record):
    e = float(direct_lux(0.0, 0.0, 0.0, 0.0, 1300, 110, 1.95))
    ok = abs(rel_pct(e, 122.26)) <= 1.0
    record("T2", "Lux tepat di bawah lampu (h = 1,95 m, LLF 1, k 0)", "122,26 lux", f"{e:.4f} lux", "1%", ok,
           diff=f"{rel_pct(e, 122.26):+.3f}%")
    assert ok


def test_T3_lux_pada_r_sama_dengan_h(record):
    e = float(direct_lux(1.95, 0.0, 0.0, 0.0, 1300, 110, 1.95))
    ok = abs(rel_pct(e, 28.06)) <= 1.0
    record("T3", "Lux pada r = h = 1,95 m", "28,06 lux", f"{e:.4f} lux", "1%", ok, diff=f"{rel_pct(e, 28.06):+.3f}%")
    assert ok


def test_T4_kwh_dan_biaya(record):
    r = cost.energy_cost([17.0] * 45, 8, 30, 1444.70)
    kwh_ok = abs(r["kwh_month"] - 183.6) < 1e-9
    rp_ok = abs(r["rp_month"] - 265247) <= 1
    record("T4", "kWh per bulan", "183,6 kWh", f"{r['kwh_month']:.4f} kWh", "persis", kwh_ok)
    record("T4", "Biaya per bulan", "Rp 265.247", f"Rp {r['rp_month']:,} (tepat {r['rp_month_exact']:.2f})".replace(",", "."),
           "Rp 1", rp_ok, diff=f"{r['rp_month'] - 265247:+d}")
    assert kwh_ok and rp_ok


def test_T5_dimming(record):
    p = cost.lamp_power(9, 0.5, 0.1)
    phi = cost.lamp_lumen(750, 0.5)
    record("T5", "Daya lampu 9 W, level 0,5, f = 0,1", "4,95 W", f"{p:.6f} W", "persis", abs(p - 4.95) < 1e-12)
    record("T5", "Lumen pada level 0,5", "50% dari nominal", f"{phi / 750 * 100:.4f}% dari nominal", "persis", abs(phi / 750 - 0.5) < 1e-12)
    assert abs(p - 4.95) < 1e-12 and abs(phi / 750 - 0.5) < 1e-12
    # lampu yang tidak bisa diredupkan atau datanya kosong tetap di level 1,0
    assert cost.effective_level(CATALOG["PH-EC17"], 0.5) == 1.0       # dimmable = false
    assert cost.effective_level(CATALOG["PH-SB9"], 0.5) == 1.0        # dimmable kosong
    assert cost.effective_level(CATALOG["PH-WIZ9"], 0.5) == 0.5       # dimmable = true


def test_T6_kepatuhan_dan_heatmap(record):
    res = analyze_design(t6_design(0.10), CATALOG, STANDARDS, TARIFFS)
    lux, comp = res["lux"], res["compliance"]["items"]
    avg_ok = abs(rel_pct(lux["avg"], 427.5)) <= 1.0
    min_ok = abs(rel_pct(lux["min"], 198.9)) <= 1.0
    max_ok = abs(rel_pct(lux["max"], 543.9)) <= 1.0
    # U0 acuan 0,47 hanya ditulis 2 desimal di PRD: dibandingkan pada ketelitian acuan itu sendiri
    u0_ok = round(lux["u0"], 2) == 0.47
    k0 = analyze_design(t6_design(0.0), CATALOG, STANDARDS, TARIFFS)["lux"]["avg"]
    k0_ok = abs(rel_pct(k0, 388.7)) <= 1.0
    record("T6", "Lux rata-rata (k = 0,10)", "≈ 427,5", f"{lux['avg']:.3f}", "1%", avg_ok, diff=f"{rel_pct(lux['avg'], 427.5):+.3f}%")
    record("T6", "Lux minimum", "198,9", f"{lux['min']:.3f}", "1%", min_ok, diff=f"{rel_pct(lux['min'], 198.9):+.3f}%")
    record("T6", "Lux maksimum", "543,9", f"{lux['max']:.3f}", "1%", max_ok, diff=f"{rel_pct(lux['max'], 543.9):+.3f}%")
    record("T6", "U0", "0,47", f"{lux['u0']:.5f}", "1% relatif (acuan 2 desimal)", u0_ok,
           diff=f"{rel_pct(lux['u0'], 0.47):+.3f}% relatif; {lux['u0'] - 0.47:+.5f} mutlak",
           note="Acuan 0,47 ditulis 2 desimal di PRD (198,9 / 427,5 = 0,4653). Hasil dibulatkan 2 desimal = 0,47, sama dengan acuan; "
                "selisih relatif mentah terhadap angka bulat itu 1,03%, yaitu artefak pembulatan acuan, bukan selisih perhitungan.")
    record("T6", "Lux rata-rata, k = 0", "≈ 388,7", f"{k0:.3f}", "1%", k0_ok, diff=f"{rel_pct(k0, 388.7):+.3f}%")
    lpd = comp["lpd"]
    record("T6", "W/m² terhadap batas 11,95", "9,56 → Lulus", f"{lpd['value']:.4f} → {lpd['label']}", "± 0,01; status persis",
           abs(lpd["value"] - 9.56) <= 0.01 and lpd["status"] == "lulus")
    cri = comp["cri"]
    record("T6", "CRI 80 terhadap minimum 80", "Lulus", f"{cri['value']:g} vs {cri['limit']:g} → {cri['label']}", "status persis", cri["status"] == "lulus")
    lx = comp["lux"]
    record("T6", "Lux rata-rata terhadap 350", "Lulus", f"{lx['value']:.2f} vs {lx['limit']:g} → {lx['label']}", "status persis", lx["status"] == "lulus")
    assert avg_ok and min_ok and max_ok and u0_ok and k0_ok
    assert abs(lpd["value"] - 9.56) <= 0.01 and lpd["status"] == "lulus"
    assert cri["status"] == "lulus" and lx["status"] == "lulus"
    assert len(res["lamps"]) == 45 and lux["points"] == 1280


def test_T7_data_kosong_tidak_dapat_dinilai(record):
    # (a) Laboratorium pada SNI 6197:2020 -> nilainya kosong di standar
    d = t6_design()
    d["room"]["type_id"] = "laboratorium"
    res = analyze_design(d, CATALOG, STANDARDS, TARIFFS)
    items = res["compliance"]["items"]
    ok_a = (items["lux"]["status"] == "tidak_dapat_dinilai" and items["lpd"]["status"] == "tidak_dapat_dinilai"
            and items["lux"]["limit"] is None and items["lpd"]["limit"] is None
            and res["compliance"]["standard_id"] == "sni_6197_2020"
            and res["compliance"]["overall"]["status"] == "tidak_dapat_dinilai")
    record("T7", "Laboratorium pada SNI 6197:2020", "Tidak dapat dinilai, tanpa pindah standar",
           f"lux: {items['lux']['label']}; W/m²: {items['lpd']['label']}; standar tetap {res['compliance']['standard_id']}", "status persis", ok_a)
    # (b) lampu tanpa nilai lumen
    cat2 = dict(CATALOG)
    cat2["TANPA-LUMEN"] = LampSpec(id="TANPA-LUMEN", name="Lampu uji tanpa lumen", watt=10.0, lumen=None, cri=80, beam_deg=110, dimmable=False)
    d2 = t6_design()
    d2["lamps"] = [{"catalog_id": "TANPA-LUMEN", "x_m": 5, "y_m": 4, "dim_level": 1.0}]
    res2 = analyze_design(d2, cat2, STANDARDS, TARIFFS)
    lx2 = res2["compliance"]["items"]["lux"]
    ok_b = lx2["status"] == "tidak_dapat_dinilai" and res2["lux"] is None and res2["heatmap"] is None and lx2["value"] is None
    record("T7", "Lampu tanpa nilai lumen", "Tidak dapat dinilai, tanpa angka tebakan",
           f"lux: {lx2['label']}; nilai lux = {res2['lux']}", "status persis", ok_b)
    # lumen_method juga menolak, tidak menebak
    with pytest.raises(DesignError):
        lumen.lumen_method(350, 80, None, 0.8, 0.6)
    assert ok_a and ok_b


def test_T8_simpan_dan_buka_hasil_sama_persis(record, tmp_path):
    # Fase 1: determinisme + pulang-pergi JSON. Versi lewat API (PUT/GET /api/designs) ditambahkan di Fase 2.
    d = t6_design()
    before = analyze_design(d, CATALOG, STANDARDS, TARIFFS)
    f = tmp_path / "t6.json"
    f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    after = analyze_design(json.loads(f.read_text(encoding="utf-8")), CATALOG, STANDARDS, TARIFFS)
    same = json.dumps(before, sort_keys=True) == json.dumps(after, sort_keys=True)
    record("T8", "Simpan desain T6, buka lagi, analisis ulang (tingkat mesin + JSON)", "sama persis", "sama persis" if same else "BERBEDA", "persis", same)
    assert same


def test_T9_sirkuit_pandapower(record):
    p = 765.0
    q = reactive_from_pf(p, 0.9)
    r = analyze_circuit(p, q, 30.0, 2.5)
    ref_i, ref_v, ref_pct = 3.70, 1.49, 0.65
    i_ok = abs(rel_pct(r["current_a"], ref_i)) <= 2.0
    v_ok = abs(rel_pct(r["drop_v"], ref_v)) <= 2.0
    p_ok = abs(rel_pct(r["drop_percent"], ref_pct)) <= 2.0
    record("T9", "Arus (pandapower)", "3,70 A", f"{r['current_a']:.4f} A", "± 2%", i_ok, diff=f"{rel_pct(r['current_a'], ref_i):+.3f}%")
    record("T9", "Drop tegangan (V)", "≈ 1,49 V", f"{r['drop_v']:.4f} V", "± 2%", v_ok, diff=f"{rel_pct(r['drop_v'], ref_v):+.3f}%")
    record("T9", "Drop tegangan (%)", "≈ 0,65%", f"{r['drop_percent']:.4f}%", "± 2%", p_ok, diff=f"{rel_pct(r['drop_percent'], ref_pct):+.3f}%",
           note=f"pandapower {r['pandapower_version']}; R dan X × 6; arus satu fase = arus saluran pandapower × √3·400/230.")
    assert i_ok and v_ok and p_ok


def test_T10_ruangan_bentuk_L(record):
    L = [[0, 0], [10, 0], [10, 4], [6, 4], [6, 8], [0, 8]]
    area = polygon_area([tuple(p) for p in L])
    d = {"version": 1, "name": "L", "room": {"polygon_m": L, "ceiling_height_m": 3.0, "work_plane_height_m": 0.75, "type_id": "ruang_kelas"},
         "standard_id": "sni_6197_2020",
         "lamps": [{"catalog_id": "PH-EC17", "x_m": 2.0, "y_m": 2.0, "dim_level": 1.0}, {"catalog_id": "PH-EC17", "x_m": 3.0, "y_m": 6.0, "dim_level": 1.0}],
         "params": {"llf": 0.8, "cu": 0.6, "reflection_k": 0.1, "grid_m": 0.25}, "circuits": []}
    res = analyze_design(d, CATALOG, STANDARDS, TARIFFS)
    hm = res["heatmap"]
    xs, ys, vals = hm["xs"], hm["ys"], hm["values"]
    n_cells = sum(v is not None for row in vals for v in row)
    outside_filled = sum(1 for j, y in enumerate(ys) for i, x in enumerate(xs)
                         if vals[j][i] is not None and x > 6 and y > 4)  # lekukan L: x > 6 dan y > 4
    inside_empty = sum(1 for j, y in enumerate(ys) for i, x in enumerate(xs)
                       if vals[j][i] is None and not (x > 6 and y > 4))
    heat_ok = outside_filled == 0 and inside_empty == 0 and n_cells == 1024
    record("T10", "Luas poligon L", "64 m²", f"{area:g} m²", "persis", area == 64.0 and res["room"]["area_m2"] == 64.0)
    record("T10", "Heatmap hanya di dalam poligon", "tidak ada titik di luar", f"{n_cells} titik di dalam (64 m² / 0,0625 m² = 1024), {outside_filled} di luar", "persis", heat_ok)
    d["lamps"].append({"catalog_id": "PH-EC17", "x_m": 8.0, "y_m": 6.0, "dim_level": 1.0})  # di lekukan L = di luar poligon
    with pytest.raises(DesignError) as exc:
        analyze_design(d, CATALOG, STANDARDS, TARIFFS)
    rejected = "di luar denah" in str(exc.value)
    record("T10", "Lampu di luar poligon ditolak", "ditolak", f"ditolak: {exc.value}", "persis", rejected)
    assert area == 64.0 and heat_ok and rejected
