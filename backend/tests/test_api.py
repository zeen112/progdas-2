"""Fase 2: API dan penyimpanan. Semua tes memakai salinan data di folder sementara agar data asli tidak berubah."""
import copy
import json
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

DATA = Path(__file__).resolve().parents[1] / "data"
RECT_10x8 = [[0, 0], [10, 0], [10, 8], [0, 8]]
L_SHAPE = [[0, 0], [10, 0], [10, 4], [6, 4], [6, 8], [0, 8]]


def t6_design():
    """Desain T6 (sama dengan test_t01_t10): 45 PH-EC17 pada grid 9 x 5, titik tengah sel."""
    lamps = [{"catalog_id": "PH-EC17", "x_m": (i + 0.5) * 10 / 9, "y_m": (j + 0.5) * 8 / 5, "dim_level": 1.0}
             for j in range(5) for i in range(9)]
    return {"version": 1, "name": "Kelas 10 x 8",
            "room": {"polygon_m": RECT_10x8, "ceiling_height_m": 3.0, "work_plane_height_m": 0.75, "type_id": "ruang_kelas"},
            "standard_id": "sni_6197_2020", "lamps": lamps,
            "params": {"llf": 0.8, "cu": 0.6, "reflection_k": 0.10, "grid_m": 0.25},
            "cost": {"tariff_id": "B-2", "rp_per_kwh": 1444.70, "hours_per_day": 8, "days_per_month": 30},
            "circuits": []}


@pytest.fixture
def env(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(DATA, data)
    designs = tmp_path / "designs"
    app = create_app(data_dir=data, designs_dir=designs)
    return TestClient(app, base_url="http://127.0.0.1"), data, designs


@pytest.fixture
def client(env):
    return env[0]


def test_semua_rute_di_tabel_prd_terdaftar(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    expected = {("get", "/api/lamps"), ("post", "/api/lamps/import"), ("get", "/api/standards"), ("get", "/api/tariffs"),
                ("post", "/api/suggest"), ("post", "/api/analyze"), ("post", "/api/circuit"), ("get", "/api/designs"),
                ("get", "/api/designs/{design_id}"), ("put", "/api/designs/{design_id}"), ("post", "/api/export/pdf")}
    got = {(m, p) for p, ms in paths.items() for m in ms}
    assert expected <= got


def test_katalog_standar_tarif_jumlah_baris(client):
    assert client.get("/api/lamps").json()["count"] == 7
    std = client.get("/api/standards").json()["standards"]
    assert [len(s["rooms"]) for s in std] == [23, 23]
    t = client.get("/api/tariffs").json()
    assert len(t["tariffs"]) == 21 and t["effective_from"] and t["effective_to"]


def test_filter_katalog_tidak_menebak_sel_kosong(client):
    ids = lambda **kw: {r["id"] for r in client.get("/api/lamps", params=kw).json()["lamps"]}
    assert ids(dimmable="true") == {"PH-WIZ9"}              # hanya yang jelas bisa diredupkan
    assert "PH-PNL24" not in ids(dimmable="false")           # status kosong tidak dianggap 'tidak'
    assert ids(watt_min=17, watt_max=18) == {"PH-EC17", "PH-T8-18"}
    assert ids(q="panel") == {"PH-PNL24"}
    assert ids(cct_min=2700, cct_max=3000) == {"PH-EC13", "PH-WIZ9"}  # rentang 2700-6500 beririsan
    row = {r["id"]: r for r in client.get("/api/lamps").json()["lamps"]}["PH-SB9"]
    assert "beam_deg" in row["missing_fields"] and "dimmable" in row["missing_fields"]


def test_impor_csv_menambah_yang_valid_dan_menolak_yang_tidak(env):
    client, data, _ = env
    csv_text = ("id,brand,name,type,watt,lumen,cct_k,cri,beam_deg,dimmable,power_factor,life_hours,price_idr,source_url\n"
                "X-1,Acme,Downlight 10 W,downlight,10,900,4000,80,100,ya,,20000,,\n"
                "X-2,Acme,Rusak,downlight,sepuluh,900,4000,80,100,ya,,20000,,\n"
                "PH-EC17,Acme,Dobel,downlight,10,900,4000,80,100,ya,,20000,,\n"
                "X-3,Acme,Beam salah,downlight,10,900,4000,80,200,ya,,20000,,\n")
    r = client.post("/api/lamps/import", files={"file": ("lampu.csv", csv_text.encode(), "text/csv")})
    assert r.status_code == 200
    body = r.json()
    assert body["added"] == ["X-1"]
    msgs = " | ".join(e["message"] for e in body["rejected"])
    assert "bukan angka" in msgs and "sudah ada di katalog" in msgs and "harus kurang dari" in msgs
    assert client.get("/api/lamps").json()["count"] == 8
    # lamps.csv di data asli tidak tersentuh
    assert len((DATA / "lamps.csv").read_text(encoding="utf-8").splitlines()) == 8  # header + 7


def test_impor_csv_header_salah_dan_bukan_utf8(client):
    r = client.post("/api/lamps/import", files={"file": ("a.csv", b"foo,bar\n1,2\n", "text/csv")})
    assert r.status_code == 200 and r.json()["added"] == [] and "kolom wajib" in r.json()["rejected"][0]["message"]
    r = client.post("/api/lamps/import", files={"file": ("a.csv", "id,name\nA,\xe9".encode("latin-1"), "text/csv")})
    assert r.status_code == 422 and "UTF-8" in r.json()["detail"]
    r = client.post("/api/lamps/import", files={"file": ("a.csv", b"   ", "text/csv")})
    assert r.status_code == 422 and "kosong" in r.json()["detail"]


def test_analyze_t6_lewat_api(client):
    r = client.post("/api/analyze", json=t6_design())
    assert r.status_code == 200
    d = r.json()
    assert abs(d["lux"]["avg"] - 427.5) / 427.5 <= 0.01
    assert d["compliance"]["items"]["lux"]["label"] == "Lulus"
    assert d["energy"]["rp_month"] == 265247 and d["energy"]["kwh_month"] == pytest.approx(183.6)
    assert "Estimasi desain, bukan sertifikasi" in d["disclaimer"]
    assert {a["key"] for a in d["assumptions"]} >= {"llf", "cu", "k", "f"}  # asumsi tampil


def test_saran_otomatis_f5_lebih_sedikit_dari_metode_lumen(client):
    body = {"room": {"polygon_m": RECT_10x8, "ceiling_height_m": 3.0, "work_plane_height_m": 0.75, "type_id": "ruang_kelas"},
            "standard_id": "sni_6197_2020", "catalog_id": "PH-EC17"}
    r = client.post("/api/suggest", json=body)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["n_lumen"] == 45 and s["n_final"] < 45          # heatmap menunjukkan jumlah lebih sedikit cukup
    assert s["avg_lux_final"] >= 350 and s["target_source"] == "SNI 6197:2020"
    trace = {t["n"]: t["avg_lux"] for t in s["trace"]}
    assert trace[s["n_final"] - 1] < 350 if (s["n_final"] - 1) in trace else True  # paling dekat di atas target
    assert len(s["lamps"]) == s["n_final"]
    # hasil saran bisa langsung dianalisis dan tetap lulus lux
    d = t6_design(); d["lamps"] = s["lamps"]
    assert client.post("/api/analyze", json=d).json()["compliance"]["items"]["lux"]["label"] == "Lulus"


def test_saran_bisa_mencampur_tipe_lampu_dan_lolos_semua_butir(client):
    body = {"room": {"polygon_m": RECT_10x8, "ceiling_height_m": 3.0, "work_plane_height_m": 0.75, "type_id": "ruang_kelas"},
            "standard_id": "sni_6197_2020", "catalog_ids": ["PH-EC17", "PH-EC13"]}
    response = client.post("/api/suggest", json=body)
    assert response.status_code == 200, response.text
    suggestion = response.json()
    used = {lamp["catalog_id"] for lamp in suggestion["lamps"]}
    assert used == {"PH-EC17", "PH-EC13"}
    assert suggestion["avg_lux_final"] >= 350
    assert suggestion["lpd_w_m2"] <= 11.95 and suggestion["cri_min_used"] >= 80
    design = t6_design()
    design["lamps"] = suggestion["lamps"]
    checks = client.post("/api/analyze", json=design).json()["compliance"]["items"]
    assert [checks[key]["label"] for key in ("lux", "lpd", "cri")] == ["Lulus", "Lulus", "Lulus"]


def test_saran_tidak_mengklaim_lulus_jika_nilai_standar_kosong(client):
    body = {"room": {"polygon_m": RECT_10x8, "ceiling_height_m": 3.0, "work_plane_height_m": 0.75, "type_id": "kamar_tidur"},
            "standard_id": "sni_6197_2020", "catalog_id": "PH-EC17"}
    response = client.post("/api/suggest", json=body)
    assert response.status_code == 422 and "CRI" in response.json()["detail"] and "tidak kami tebak" in response.json()["detail"]


def test_saran_menolak_lampu_dengan_cri_di_bawah_standar(client):
    body = {"room": {"polygon_m": RECT_10x8, "ceiling_height_m": 3.0, "work_plane_height_m": 0.75, "type_id": "ruang_kelas"},
            "standard_id": "sni_6197_2020", "catalog_id": "PH-T8-18"}
    response = client.post("/api/suggest", json=body)
    assert response.status_code == 422 and "CRI minimum 80" in response.json()["detail"]


def test_saran_target_kosong_ditolak_dengan_pesan_dan_tanpa_ganti_standar_diam_diam(client):
    body = {"room": {"polygon_m": RECT_10x8, "ceiling_height_m": 3.0, "work_plane_height_m": 0.75, "type_id": "laboratorium"},
            "standard_id": "sni_6197_2020", "catalog_id": "PH-EC17"}
    r = client.post("/api/suggest", json=body)
    assert r.status_code == 422 and "belum tersedia" in r.json()["detail"] and "target lux sendiri" in r.json()["detail"]
    body["target_lux"] = 500   # pengguna mengisi sendiri -> boleh
    r = client.post("/api/suggest", json=body)
    assert r.status_code == 422 and "daya per luas" in r.json()["detail"] and "CRI" in r.json()["detail"]


def test_sirkuit_t9_lewat_api_memakai_pandapower(client):
    r = client.post("/api/circuit", json={"power_w": 765, "power_factor": 0.9, "length_m": 30, "cross_section_mm2": 2.5})
    assert r.status_code == 200
    c = r.json()
    assert abs(c["current_a"] - 3.70) / 3.70 <= 0.02 and abs(c["drop_percent"] - 0.65) / 0.65 <= 0.02
    assert c["pandapower_version"] and c["exceeds_limit"] is False
    assert any("PUIL" in a["note"] for a in c["assumptions"])
    r = client.post("/api/circuit", json={"power_w": 765, "length_m": 500, "cross_section_mm2": 1.5})
    assert r.json()["exceeds_limit"] is True                  # peringatan di atas batas 5%
    assert any(a["label"] == "Faktor daya bawaan" for a in r.json()["assumptions"])
    r = client.post("/api/circuit", json={"power_w": 765, "length_m": 30, "cross_section_mm2": 4})
    assert r.status_code == 422 and "1,5 mm² atau 2,5 mm²" in r.json()["detail"]


@pytest.mark.parametrize("mutate, kata", [
    (lambda d: d["room"].update(polygon_m=[[0, 0], [1, 1]]), "minimal punya 3 titik"),
    (lambda d: d["room"].update(polygon_m=[[0, 0], [4, 4], [4, 0], [0, 4]]), "berpotongan"),
    (lambda d: d["room"].update(ceiling_height_m=0.75), "lebih besar"),
    (lambda d: d["lamps"][0].update(dim_level=0.05), "0,1"),
    (lambda d: d["lamps"][0].update(dim_level=1.5), "1,0"),
    (lambda d: d.update(standard_id="sni_ngawur"), "tidak dikenal"),
    (lambda d: d["lamps"][0].update(catalog_id="XYZ"), "tidak ada di katalog"),
    (lambda d: d["lamps"].append({"catalog_id": "PH-EC17", "x_m": 50, "y_m": 50, "dim_level": 1.0}), "di luar denah"),
])
def test_validasi_masukan_berbahasa_indonesia(client, mutate, kata):
    d = t6_design(); mutate(d)
    r = client.post("/api/analyze", json=d)
    assert r.status_code == 422, r.text
    assert kata in r.json()["detail"]


def test_t10_lampu_di_luar_poligon_L_ditolak_dan_luas_64(client):
    d = t6_design(); d["room"]["polygon_m"] = L_SHAPE; d["lamps"] = [{"catalog_id": "PH-EC17", "x_m": 2, "y_m": 2, "dim_level": 1}]
    ok = client.post("/api/analyze", json=d).json()
    assert ok["room"]["area_m2"] == 64
    xs, ys = ok["heatmap"]["xs"], ok["heatmap"]["ys"]
    assert any(v is None for row in ok["heatmap"]["values"] for v in row)  # sel di luar poligon kosong
    d["lamps"].append({"catalog_id": "PH-EC17", "x_m": 8, "y_m": 6, "dim_level": 1})
    r = client.post("/api/analyze", json=d)
    assert r.status_code == 422 and "di luar denah" in r.json()["detail"]


def test_body_bukan_objek_memberi_pesan_indonesia(client):
    r = client.post("/api/analyze", content=b"[1,2]", headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and r.json()["detail"].startswith("Masukan tidak valid")


def test_t8_simpan_buka_analisis_ulang_sama_persis_lewat_api(env):
    client, _, designs = env
    d = t6_design()
    before = client.post("/api/analyze", json=d).json()
    r = client.put("/api/designs/kelas-10x8", json=d)
    assert r.status_code == 200 and r.json() == {"id": "kelas-10x8", "name": "Kelas 10 x 8", "saved": True}
    files = list(designs.glob("*.json"))
    assert [f.name for f in files] == ["kelas-10x8.json"]          # satu berkas JSON per desain
    loaded = client.get("/api/designs/kelas-10x8").json()
    assert loaded == d
    after = client.post("/api/analyze", json=loaded).json()
    assert json.dumps(before, sort_keys=True) == json.dumps(after, sort_keys=True)   # persis
    lst = client.get("/api/designs").json()["designs"]
    assert lst[0]["id"] == "kelas-10x8" and lst[0]["lamp_count"] == 45


def test_desain_tidak_valid_tidak_ditulis_ke_disk(env):
    client, _, designs = env
    d = t6_design(); d["room"]["polygon_m"] = [[0, 0], [4, 4], [4, 0], [0, 4]]
    assert client.put("/api/designs/rusak", json=d).status_code == 422
    assert not list(designs.glob("*.json"))


@pytest.mark.parametrize("bad", ["..%2F..%2Fetc%2Fpasswd", "Besar", "a%20b", "-awal", "x" * 80])
def test_id_desain_berbahaya_ditolak(env, bad):
    client, data, designs = env
    # 405 muncul bila folder frontend/dist sudah ada: jalur dengan %2F jatuh ke berkas statis yang tidak menerima PUT
    assert client.get(f"/api/designs/{bad}").status_code in (404, 422)
    assert client.put(f"/api/designs/{bad}", json=t6_design()).status_code in (404, 405, 422)
    assert not list(designs.rglob("*")) or not list(designs.rglob("*.json"))     # tidak ada yang tertulis
    assert not (data.parent / "etc").exists() and not (data / "passwd").exists()


def test_desain_tidak_ada_memberi_404_berbahasa_indonesia(client):
    r = client.get("/api/designs/tidak-ada")
    assert r.status_code == 404 and "tidak ditemukan" in r.json()["detail"]


def test_host_selain_localhost_ditolak():
    app = create_app()
    assert TestClient(app, base_url="http://evil.example").get("/api/lamps").status_code == 400
    assert TestClient(app, base_url="http://localhost").get("/api/lamps").status_code == 200


def test_dimming_f7_hanya_lampu_yang_bisa_diredupkan_dan_di_bawah_1_detik(client):
    d = t6_design(); d["lamps"] = [{"catalog_id": "PH-WIZ9", "x_m": (i + 0.5) * 10 / 9, "y_m": (j + 0.5) * 8 / 5, "dim_level": 0.5}
                                   for j in range(5) for i in range(9)]
    t0 = time.perf_counter(); r = client.post("/api/analyze", json=d); dt = time.perf_counter() - t0
    assert r.status_code == 200 and dt < 1.0, f"{dt:.3f} s"
    lamp = r.json()["lamps"][0]
    assert lamp["watt"] == pytest.approx(4.95) and lamp["lumen"] == pytest.approx(375.0)
    # lampu yang tidak bisa diredupkan tetap di level 1,0 dan diberi peringatan
    d2 = copy.deepcopy(t6_design()); d2["lamps"][0]["dim_level"] = 0.5
    r2 = client.post("/api/analyze", json=d2).json()
    assert r2["lamps"][0]["dim_level"] == 1.0 and any("tetap di level 100%" in w for w in r2["warnings"])


def test_pdf_diekspor_dari_desain_dan_nama_berkas_aman(client):
    d = t6_design(); d["name"] = "Kelas A/B <1> é"
    r = client.post("/api/export/pdf", json=d)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 5000
    assert 'filename="kelas-a-b-1-e.pdf"' in r.headers["content-disposition"]


def test_pdf_menyertakan_susunan_kabel_yang_dipilih(client):
    d = t6_design()
    d["lamps"] = d["lamps"][:4]
    d["wiring_type"] = "series"
    result = client.post("/api/analyze", json=d).json()
    assert "terhubung seri" in result["wiring_description"]
    assert any("skema konsep" in warning for warning in result["warnings"])
    response = client.post("/api/export/pdf", json=d)
    assert response.status_code == 200 and response.content.startswith(b"%PDF")
    assert len(response.content) > 5000


def test_pdf_desain_tidak_valid_ditolak_berbahasa_indonesia(client):
    d = t6_design(); d["room"]["polygon_m"] = [[0, 0], [1, 1]]
    r = client.post("/api/export/pdf", json=d)
    assert r.status_code == 422 and "minimal punya 3 titik" in r.json()["detail"]
