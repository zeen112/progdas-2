"""Fase 4: ringkasan satu layar dan PDF. 'Selesai jika PDF terbuka normal dan angkanya sama dengan layar.'"""
import re
import shutil
import subprocess

import pytest
from playwright.sync_api import expect


def idn(x, d=0):
    return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def build_kelas(page, name="Kelas A"):
    page.get_by_label("Nama proyek").fill(name)
    page.get_by_role("button", name="Buat persegi panjang").click()
    page.get_by_label("Jenis ruangan").select_option("ruang_kelas")
    page.locator("table.catalog tbody tr", has_text="PH-EC17").first.click()
    page.get_by_role("button", name="Saran otomatis").click()
    expect(page.locator("g.lamp")).to_have_count(38)
    page.get_by_label("Golongan tarif PLN").select_option("B-2")


def add_circuits(page):
    page.get_by_role("button", name="Tambah sirkuit").click()
    page.get_by_role("button", name="Semua lampu bebas").click()
    expect(page.get_by_label("Hasil sirkuit S1")).to_contain_text("Drop tegangan")


def pdf_text(path):
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext (poppler) tidak terpasang; pemeriksaan teks PDF dilewati")
    out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout
    return re.sub(r"\s+", " ", out)


def test_ringkasan_satu_layar_memuat_semua_bagian_dan_disclaimer(page):
    build_kelas(page)
    add_circuits(page)
    page.get_by_role("button", name="Ringkasan", exact=True).click()
    s = page.locator("section.summary")
    expect(s).to_be_visible()
    for judul in ("Ruangan", "Terang", "Denah dan peta lux", "Kepatuhan terhadap standar", "Daya dan biaya listrik", "Daftar lampu", "Sirkuit dan drop tegangan", "Asumsi yang dipakai"):
        expect(s.get_by_role("heading", name=judul, exact=True)).to_be_visible()
    expect(s.get_by_text("Estimasi desain, bukan sertifikasi").first).to_be_visible()
    expect(s).to_contain_text("Ruang kelas")
    expect(s).to_contain_text("SNI 6197:2020")
    bb = s.bounding_box()
    assert bb["y"] + bb["height"] <= 1000, f"ringkasan melewati satu layar: bawah di {bb['y'] + bb['height']:.0f}px"
    page.get_by_role("button", name="Kembali ke perancangan").click()
    expect(page.locator("g.lamp")).to_have_count(38)       # kembali ke perancangan tanpa kehilangan desain


def test_ringkasan_tanpa_denah_memberi_pesan_bukan_galat(page):
    page.get_by_role("button", name="Ringkasan", exact=True).click()
    expect(page.get_by_text("Gambar denah dulu untuk melihat ringkasan.")).to_be_visible()
    expect(page.get_by_role("button", name="Ekspor PDF").first).to_be_disabled()


def test_pdf_terbuka_normal_dan_angkanya_sama_dengan_layar(page, tmp_path):
    build_kelas(page)
    add_circuits(page)
    page.get_by_role("button", name="Ringkasan", exact=True).click()
    expected = page.locator("section.summary [data-pdf]").evaluate_all("els => els.map(e => e.getAttribute('data-pdf'))")
    assert len(expected) > 25, expected     # banyak angka diperiksa, bukan segelintir

    with page.expect_download() as dl:
        page.locator("section.summary").get_by_role("button", name="Ekspor PDF").click()
    download = dl.value
    assert download.suggested_filename == "kelas-a.pdf"
    path = tmp_path / "hasil.pdf"
    download.save_as(path)
    data = path.read_bytes()
    assert data.startswith(b"%PDF") and data.rstrip().endswith(b"%%EOF")

    if shutil.which("pdfinfo"):
        info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, check=True).stdout
        assert "Pages:" in info and "A4" in info and "Laporan pencahayaan: Kelas A" in info
    text = pdf_text(path)
    missing = [e for e in expected if re.sub(r"\s+", " ", e) not in text]
    assert not missing, f"angka/teks di layar yang tidak ada di PDF: {missing}"
    assert text.count("Estimasi desain, bukan sertifikasi") >= 2          # banner di awal dan akhir (+ kaki halaman)
    assert "Denah dan peta lux" in text and "Daftar lampu" in text and "Sirkuit dan drop tegangan (pandapower)" in text
    assert "Asumsi yang dipakai" in text and "Sumber data" in text


def test_denah_dengan_sisi_berpotongan_memberi_pesan_dan_pdf_tidak_bisa_diekspor(page):
    page.expected_errors.append("status of 422")   # API menolak denah rusak dengan 422; itu jalur yang diuji
    page.get_by_role("button", name="Buat persegi panjang").click()
    expect(page.locator(".facts div", has_text="Luas denah")).to_contain_text("80,00 m²")
    page.locator("details.vertices summary").click()
    page.get_by_label("y titik 2").fill("8")      # titik 2 dan 3 bertukar tempat -> sisi berpotongan (bentuk dasi kupu-kupu)
    page.get_by_label("y titik 3").fill("0")
    expect(page.locator(".stage-error")).to_contain_text("berpotongan")
    expect(page.get_by_role("button", name="Ekspor PDF").first).to_be_disabled()
    page.get_by_role("button", name="Ringkasan", exact=True).click()
    expect(page.locator("section.summary .field-error")).to_contain_text("berpotongan")
    page.get_by_role("button", name="Kembali ke perancangan").click()
    page.get_by_label("y titik 3").fill("8")      # kembalikan: denah valid lagi
    page.get_by_label("y titik 2").fill("0")
    expect(page.locator(".stage-error")).to_have_count(0)
    expect(page.locator(".facts div", has_text="Luas denah")).to_contain_text("80,00 m²")


def test_perubahan_bentuk_yang_membuat_lampu_di_luar_denah_ditolak(page):
    build_kelas(page)
    page.locator("details.vertices summary").click()
    page.get_by_label("x titik 2").fill("5")      # sisi kanan dipersempit sampai lampu jatuh di luar
    expect(page.locator(".notice")).to_contain_text("Perubahan bentuk ditolak")
    expect(page.locator("g.lamp")).to_have_count(38)
    expect(page.locator(".facts div", has_text="Luas denah")).to_contain_text("80,00 m²")   # denah tidak berubah
