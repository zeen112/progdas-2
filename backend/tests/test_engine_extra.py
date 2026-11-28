"""Tes tambahan mesin (di luar T1–T10): validasi masukan, saran otomatis via heatmap, dimming, kinerja, CSV."""
import json
import time

import pytest

from app import store
from app.engine import lumen, standards as std
from app.engine.analysis import analyze_design
from app.engine.geometry import polygon_area, validate_polygon
from app.engine.model import DesignError, Params

from .test_t01_t10 import CATALOG, RECT_10x8, STANDARDS, TARIFFS, t6_design


def test_poligon_valid_dan_luas():
    assert polygon_area(validate_polygon(RECT_10x8)) == 80.0
    assert validate_polygon([[0, 0], [4, 0], [4, 3], [0, 0]]) == [(0, 0), (4, 0), (4, 3)]  # titik penutup berulang dibuang


def test_standar_boleh_disimpan_sebagai_satu_objek_tanpa_pembungkus(tmp_path):
    source = tmp_path / "standards.json"
    source.write_text(json.dumps({
        "id": "sni_satu",
        "name": "SNI satu",
        "rooms": [{"id": "kelas", "name": "Ruang kelas", "lux_min": 350}],
    }), encoding="utf-8")
    loaded = store.load_standards(source)
    assert loaded["sni_satu"]["rooms"]["kelas"]["lux_min"] == 350


@pytest.mark.parametrize("poly,pesan", [
    ([[0, 0], [1, 1]], "minimal punya 3"),
    ([[0, 0], [4, 4], [4, 0], [0, 4]], "berpotongan"),             # bentuk dasi kupu-kupu
    ([[0, 0], [2, 0], [4, 0]], "Luas denah nol"),
    ([[0, 0], [0, 0], [4, 0], [4, 4]], "posisi yang sama"),
    ([["a", 0], [1, 0], [1, 1]], "pasangan angka"),
])
def test_poligon_tidak_valid_ditolak_dengan_pesan_indonesia(poly, pesan):
    with pytest.raises(DesignError, match=pesan):
        validate_polygon(poly)


def test_tinggi_plafon_harus_lebih_besar_dari_bidang_kerja():
    d = t6_design()
    d["room"]["ceiling_height_m"] = 0.75
    with pytest.raises(DesignError, match="Tinggi plafon harus lebih besar"):
        analyze_design(d, CATALOG, STANDARDS, TARIFFS)


def test_level_dimming_di_luar_rentang_ditolak():
    d = t6_design()
    d["lamps"][0]["dim_level"] = 0.05
    with pytest.raises(DesignError, match="0,1 dan 1,0"):
        analyze_design(d, CATALOG, STANDARDS, TARIFFS)


def test_dimming_menurunkan_lux_daya_dan_biaya_dan_bisa_membuat_gagal():
    cat = dict(CATALOG)
    d = t6_design()
    for l in d["lamps"]:
        l["catalog_id"] = "PH-WIZ9"  # satu-satunya lampu katalog yang bisa diredupkan
    full = analyze_design(d, cat, STANDARDS, TARIFFS)
    for l in d["lamps"]:
        l["dim_level"] = 0.3
    dim = analyze_design(d, cat, STANDARDS, TARIFFS)
    assert dim["lux"]["avg"] < full["lux"]["avg"]
    assert dim["energy"]["kwh_month"] < full["energy"]["kwh_month"]
    assert dim["energy"]["rp_month"] < full["energy"]["rp_month"]
    # W/m² memakai daya nominal tanpa dimming (PRD)
    assert dim["compliance"]["items"]["lpd"]["value"] == full["compliance"]["items"]["lpd"]["value"]
    # lux dinilai pada level dimming saat ini: 0,3 membuatnya gagal terhadap 350 lux
    assert dim["compliance"]["items"]["lux"]["status"] == "gagal"


def test_lampu_tak_bisa_diredupkan_tetap_100_persen_dengan_peringatan():
    d = t6_design()
    d["lamps"][0]["dim_level"] = 0.5   # PH-EC17 tidak bisa diredupkan
    res = analyze_design(d, CATALOG, STANDARDS, TARIFFS)
    assert res["lamps"][0]["dim_level"] == 1.0 and res["lamps"][0]["dim_level_requested"] == 0.5
    assert any("tetap di level 100%" in w for w in res["warnings"])


def test_asumsi_tampil_di_hasil():
    keys = {a["key"] for a in analyze_design(t6_design(), CATALOG, STANDARDS, TARIFFS)["assumptions"]}
    assert {"llf", "cu", "k", "f", "grid"} <= keys
    d = t6_design()
    d["lamps"] = [{"catalog_id": "PH-SB9", "x_m": 5, "y_m": 4, "dim_level": 1.0}]  # sudut sebar kosong -> bawaan 120°
    d["circuits"] = [{"id": "S1", "lamp_indices": [0], "length_m": 20, "cross_section_mm2": 1.5}]
    res = analyze_design(d, CATALOG, STANDARDS, TARIFFS)
    keys2 = {a["key"] for a in res["assumptions"]}
    assert {"beam", "pf", "drop_limit", "cable"} <= keys2
    assert res["lamps"][0]["assumed_beam"] is True
    assert res["circuits"][0]["pandapower_version"]


def test_saran_otomatis_menyesuaikan_jumlah_lewat_heatmap():
    poly = validate_polygon(RECT_10x8)
    s = lumen.suggest(poly, 3.0, 0.75, CATALOG["PH-EC17"], 350, Params())
    trace = {t["n"]: t["avg_lux"] for t in s["trace"]}
    assert s["n_lumen"] == 45
    assert s["n_final"] < s["n_lumen"]                       # heatmap menunjukkan jumlah lebih sedikit sudah cukup
    assert trace[s["n_final"]] >= 350                        # di atas target
    assert trace[s["n_final"] - 1] < 350                     # dan paling dekat di atas target
    assert len(s["positions"]) == s["n_final"]
    d = t6_design()
    d["lamps"] = [{"catalog_id": "PH-EC17", "x_m": x, "y_m": y, "dim_level": 1.0} for x, y in s["positions"]]
    assert analyze_design(d, CATALOG, STANDARDS, TARIFFS)["lux"]["avg"] == pytest.approx(s["avg_lux_final"])


def test_saran_di_dalam_poligon_bentuk_L():
    L = validate_polygon([[0, 0], [10, 0], [10, 4], [6, 4], [6, 8], [0, 8]])
    s = lumen.suggest(L, 3.0, 0.75, CATALOG["PH-EC17"], 350, Params())
    d = t6_design()
    d["room"]["polygon_m"] = [list(p) for p in L]
    d["lamps"] = [{"catalog_id": "PH-EC17", "x_m": x, "y_m": y, "dim_level": 1.0} for x, y in s["positions"]]
    assert analyze_design(d, CATALOG, STANDARDS, TARIFFS)["lux"]["avg"] >= 350  # semua lampu di dalam (tidak ada yang ditolak)


def test_saran_tanpa_lumen_ditolak():
    from app.engine.model import LampSpec
    with pytest.raises(DesignError, match="tidak punya nilai lumen"):
        lumen.suggest(validate_polygon(RECT_10x8), 3.0, 0.75, LampSpec(id="x", name="x", watt=9), 350, Params())


def test_saran_tanpa_standar_menampilkan_cri_kosong_tanpa_gagal_hitung():
    from app.engine.model import LampSpec
    lamp = LampSpec(id="tanpa-cri", name="Lampu tanpa data CRI", watt=10, lumen=1000)
    result = lumen.suggest_multiple(validate_polygon(RECT_10x8), 3.0, 0.75, [lamp], 50, Params())
    assert result["cri_min_used"] is None


def test_kinerja_analisis_ruangan_10x8_di_bawah_1_detik():
    d = t6_design()
    analyze_design(d, CATALOG, STANDARDS, TARIFFS)   # pemanasan
    t0 = time.perf_counter()
    analyze_design(d, CATALOG, STANDARDS, TARIFFS)
    assert time.perf_counter() - t0 < 1.0


def test_status_keseluruhan():
    r6 = analyze_design(t6_design(), CATALOG, STANDARDS, TARIFFS)["compliance"]
    assert r6["overall"]["status"] == "lulus"
    d = t6_design()
    d["lamps"] = d["lamps"][:5]  # terlalu sedikit lampu -> lux gagal
    assert analyze_design(d, CATALOG, STANDARDS, TARIFFS)["compliance"]["overall"]["status"] == "gagal"
    d = t6_design()
    d["standard_id"] = "standar_uji"
    room = {**STANDARDS["sni_6197_2020"]["rooms"]["ruang_kelas"], "lpd_max_w_m2": None, "cri_min": None}
    standards = {"standar_uji": {**STANDARDS["sni_6197_2020"], "id": "standar_uji",
                                  "rooms": {"ruang_kelas": room}}}
    c = analyze_design(d, CATALOG, standards, TARIFFS)["compliance"]
    assert c["items"]["lux"]["status"] == "lulus" and c["items"]["lpd"]["status"] == "tidak_dapat_dinilai"
    assert c["overall"]["status"] == "tidak_dapat_dinilai"


def test_rentang_lux_batas_bawah_dan_atas_wajib_dipenuhi():
    room = {"lux_min": 120, "lux_max": 250}
    assert std.check_lux(room, 250)["status"] == "lulus"
    assert std.check_lux(room, 300)["status"] == "gagal"
    assert "melewati batas atas" in std.check_lux(room, 300)["note"]
    assert std.check_lux(room, 100)["status"] == "gagal"


def test_cri_lampu_di_bawah_minimum_gagal_dan_kosong_tidak_dapat_dinilai():
    room = {"cri_min": 80}
    assert std.check_cri(room, [{"id": "PH-T8-18", "cri": 70}])["status"] == "gagal"   # tabung CRI 70 ditandai
    assert std.check_cri(room, [{"id": "X", "cri": None}])["status"] == "tidak_dapat_dinilai"
    assert std.check_cri(room, [{"id": "A", "cri": 80}, {"id": "X", "cri": None}])["status"] == "tidak_dapat_dinilai"
    assert std.check_cri(room, [{"id": "A", "cri": 70}, {"id": "X", "cri": None}])["status"] == "gagal"


def test_csv_baris_valid_dan_baris_tidak_valid_ditolak_dengan_pesan():
    teks = ("id,brand,name,watt,lumen,beam_deg,dimmable\n"
            "OK1,Uji,Lampu bagus,10,900,100,true\n"
            "BAD1,Uji,Watt huruf,sepuluh,900,100,true\n"
            "BAD2,Uji,Sudut 200,10,900,200,true\n"
            ",Uji,Tanpa id,10,900,100,true\n"
            "OK1,Uji,Dobel,10,900,100,true\n"
            "OK2,Uji,Kosong ok,10,,,\n")
    ok, err = store.read_lamp_rows(teks)
    assert [r["id"] for r in ok] == ["OK1", "OK2"]
    assert ok[1]["lumen"] is None and ok[1]["beam_deg"] is None and ok[1]["dimmable"] is None   # kosong tetap None
    assert [e["line"] for e in err] == [3, 4, 5, 6]
    assert "bukan angka" in err[0]["message"]
    assert "kurang dari 180" in err[1]["message"]
    assert "wajib" in err[2]["message"]
    assert "dobel" in err[3]["message"]


def test_katalog_awal_memuat_rentang_dan_boolean():
    rows = {r["id"]: r for r in store.load_lamps()}
    assert (rows["PH-WIZ9"]["cct_min_k"], rows["PH-WIZ9"]["cct_max_k"]) == (2700, 6500)
    assert (rows["PH-EC13"]["life_min_h"], rows["PH-EC13"]["life_max_h"]) == (15000, 25000)
    assert rows["PH-EC17"]["dimmable"] is False and rows["PH-WIZ9"]["dimmable"] is True and rows["PH-SB9"]["dimmable"] is None
