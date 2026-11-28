"""Fase 0: berkas data terbaca, jumlah baris sama dengan tabel PRD, pandapower jalan.

Jumlah acuan diambil dari tabel di PRD (bukan dari berkas yang diuji):
  katalog lampu = 7, ruangan per standar = 23 (x2 standar), tarif = 21.
"""
import csv
import json
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parents[1] / "data"
LAMP_COLS = ["id", "brand", "name", "type", "watt", "lumen", "cct_k", "cri", "beam_deg",
             "dimmable", "power_factor", "life_hours", "price_idr", "source_url"]


def _lamps():
    with open(DATA / "lamps.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_lamps_csv_terbaca_7_baris_dan_kolom_prd():
    rows = _lamps()
    assert len(rows) == 7
    header = list(rows[0].keys())
    assert header[: len(LAMP_COLS)] == LAMP_COLS  # kolom PRD utuh, 'notes' hanya tambahan di ujung
    assert [r["id"] for r in rows] == ["PH-EC9", "PH-EC13", "PH-EC17", "PH-SB9", "PH-WIZ9", "PH-T8-18", "PH-PNL24"]


def test_lamps_sel_strip_tetap_kosong_tidak_ditebak():
    by_id = {r["id"]: r for r in _lamps()}
    # tabel PRD: "–" untuk sudut sebar & bisa diredupkan
    assert by_id["PH-SB9"]["beam_deg"] == "" and by_id["PH-SB9"]["dimmable"] == ""
    assert by_id["PH-T8-18"]["beam_deg"] == ""
    assert by_id["PH-PNL24"]["dimmable"] == "" and by_id["PH-PNL24"]["life_hours"] == ""
    # harga tidak ditemukan -> kosong untuk semua lampu; power_factor tidak ada di sumber
    assert all(r["price_idr"] == "" and r["power_factor"] == "" for r in by_id.values())


def test_standards_json_terbaca_2_standar_x_23_ruangan():
    d = json.loads((DATA / "standards.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in d["standards"]] == ["sni_6197_2020", "sni_03_6575_2001"]
    for s in d["standards"]:
        assert len(s["rooms"]) == 23
        assert s["source_urls"]
        assert {"id", "name", "lux_min", "lux_max", "lpd_max_w_m2", "cri_min"} <= set(s["rooms"][0])


def test_standards_laboratorium_6197_kosong_dan_nilai_kunci_prd():
    d = {s["id"]: {r["id"]: r for r in s["rooms"]} for s in json.loads((DATA / "standards.json").read_text(encoding="utf-8"))["standards"]}
    lab = d["sni_6197_2020"]["laboratorium"]
    assert lab["lux_min"] is None and lab["lpd_max_w_m2"] is None and lab["cri_min"] is None
    assert d["sni_03_6575_2001"]["laboratorium"]["lux_min"] == 500
    kelas = d["sni_6197_2020"]["ruang_kelas"]
    assert (kelas["lux_min"], kelas["lpd_max_w_m2"], kelas["cri_min"]) == (350, 11.95, 80)
    kt = d["sni_03_6575_2001"]["kamar_tidur"]
    assert (kt["lux_min"], kt["lux_max"]) == (120, 250)
    assert d["sni_6197_2020"]["kamar_tidur"]["lux_min"] == 50


def test_tariffs_json_terbaca_21_tarif_dengan_tanggal_berlaku():
    d = json.loads((DATA / "tariffs.json").read_text(encoding="utf-8"))
    assert len(d["tariffs"]) == 21
    assert d["effective_from"] and d["effective_to"]
    assert {t["id"]: t["rp_per_kwh"] for t in d["tariffs"]}["B-2"] == 1444.70


def test_pandapower_runpp_jaringan_uji_konvergen():
    import pandapower as pp

    net = pp.create_empty_network(f_hz=50.0)
    b0 = pp.create_bus(net, vn_kv=0.4)
    b1 = pp.create_bus(net, vn_kv=0.4)
    pp.create_ext_grid(net, bus=b0, vm_pu=1.0)
    pp.create_line_from_parameters(net, b0, b1, length_km=0.03, r_ohm_per_km=7.41 * 6,
                                   x_ohm_per_km=0.08 * 6, c_nf_per_km=0, max_i_ka=0.05)
    pp.create_load(net, b1, p_mw=0.000765, q_mvar=0.000765 * np.tan(np.arccos(0.9)))
    pp.runpp(net, numba=False)
    assert net.converged
    assert 0.98 < net.res_bus.vm_pu.iloc[1] < 1.0
