"""Fase 5: desain demo dan kesiapan menjalankan dari salinan baru."""
import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(), base_url="http://127.0.0.1")   # data dan desain asli, hanya dibaca


def test_dua_desain_demo_ada_dan_bisa_dibuka(client):
    ids = {d["id"]: d for d in client.get("/api/designs").json()["designs"]}
    assert {"demo-ruang-kelas-10x8", "demo-kamar-tidur"} <= set(ids)
    assert ids["demo-ruang-kelas-10x8"]["lamp_count"] == 38 and ids["demo-kamar-tidur"]["lamp_count"] == 6


def test_demo_ruang_kelas_sni_6197_lulus_semua_butir(client):
    d = client.get("/api/designs/demo-ruang-kelas-10x8").json()
    assert d["standard_id"] == "sni_6197_2020" and d["room"]["type_id"] == "ruang_kelas" and d["room"]["polygon_m"] == [[0, 0], [10, 0], [10, 8], [0, 8]]
    r = client.post("/api/analyze", json=d).json()
    items = r["compliance"]["items"]
    assert [items[k]["label"] for k in ("lux", "lpd", "cri")] == ["Lulus", "Lulus", "Lulus"]
    assert 350 <= r["lux"]["avg"] < 365 and r["room"]["area_m2"] == 80
    assert r["energy"]["total_watt"] == 38 * 17 and r["energy"]["rp_month"] == 223986
    assert [c["id"] for c in r["circuits"]] == ["S1", "S2"] and not any(c["exceeds_limit"] for c in r["circuits"])
    assert sorted(i for c in r["circuits"] for i in c["lamp_indices"]) == list(range(38))      # tiap lampu tepat satu sirkuit


def test_demo_kamar_tidur_sni_03_6575_nilai_kosong_tidak_ditebak_dan_dimming_membuat_gagal(client):
    d = client.get("/api/designs/demo-kamar-tidur").json()
    assert d["standard_id"] == "sni_03_6575_2001" and d["room"]["type_id"] == "kamar_tidur"
    r = client.post("/api/analyze", json=d).json()
    items = r["compliance"]["items"]
    assert items["lux"]["label"] == "Lulus" and items["lux"]["limit"] == 120 and items["lux"]["limit_max"] == 250
    assert items["lpd"]["label"] == items["cri"]["label"] == "Tidak dapat dinilai"        # SNI 03-6575 tidak memuat nilainya
    assert r["compliance"]["overall"]["status"] != "gagal"
    for lamp in d["lamps"]:
        lamp["dim_level"] = 0.8            # WiZ bisa diredupkan; 80% membuat terang turun di bawah 120 lux
    dim = client.post("/api/analyze", json=d).json()
    assert dim["compliance"]["items"]["lux"]["label"] == "Gagal" and dim["lux"]["avg"] < 120 <= r["lux"]["avg"]
    assert dim["energy"]["total_watt"] < r["energy"]["total_watt"]


def test_demo_bisa_menjadi_pdf(client):
    for did in ("demo-ruang-kelas-10x8", "demo-kamar-tidur"):
        r = client.post("/api/export/pdf", json=client.get(f"/api/designs/{did}").json())
        assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_build_antarmuka_yang_disertakan_sesuai_sumbernya():
    """Bila gagal: sumber antarmuka berubah tanpa build ulang. Jalankan `python run.py --rebuild`."""
    spec = importlib.util.spec_from_file_location("run_py", ROOT / "run.py")
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)
    stamp = ROOT / "frontend" / "dist" / ".src-hash"
    assert stamp.is_file(), "frontend/dist/.src-hash tidak ada; jalankan python run.py --rebuild"
    assert stamp.read_text().strip() == run.source_hash(), "frontend/dist tidak sesuai sumber; jalankan python run.py --rebuild"


def test_run_py_hanya_localhost_dan_semua_pilihan_terdokumentasi():
    src = (ROOT / "run.py").read_text(encoding="utf-8")
    assert 'HOST = "127.0.0.1"' in src and "0.0.0.0" not in src
    for opt in ("--port", "--no-browser", "--rebuild", "--check", "--test"):
        assert opt in src
    assert json.loads((ROOT / "frontend" / "package.json").read_text())["scripts"]["build"] == "vite build"
