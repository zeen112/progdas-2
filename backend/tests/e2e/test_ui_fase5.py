"""Fase 5: langkah demo di README dijalankan persis lewat antarmuka."""
import shutil
import subprocess

from playwright.sync_api import expect


def open_demo(page, name_part):
    page.get_by_role("button", name="Buka", exact=True).click()
    page.get_by_role("dialog").get_by_role("button", name=name_part).click()


def test_demo_a_ruang_kelas_langkah_readme(page, tmp_path):
    open_demo(page, "Ruang kelas 10 x 8")
    expect(page.locator("g.lamp")).to_have_count(38)
    expect(page.locator(".lux-hero .big span")).to_have_text("358")
    expect(page.locator(".overall")).to_contain_text("SNI 6197:2020 · Ruang kelas")
    expect(page.locator(".checks .status.lulus")).to_have_count(3)
    expect(page.locator(".facts div", has_text="Biaya per bulan")).to_contain_text("Rp 223.986")
    expect(page.get_by_label("Hasil sirkuit S1")).to_contain_text("Drop tegangan")
    expect(page.get_by_label("Hasil sirkuit S2")).to_contain_text("Drop tegangan")

    # langkah: ganti jenis ruangan ke Laboratorium -> nilai kosong tidak ditebak, ada tawaran pindah standar
    page.get_by_label("Jenis ruangan").select_option("laboratorium")
    expect(page.locator(".checks")).to_contain_text("Tidak dapat dinilai")
    expect(page.get_by_role("button", name="Pindah ke SNI 03-6575-2001")).to_be_visible()
    page.get_by_label("Jenis ruangan").select_option("ruang_kelas")
    expect(page.locator(".overall")).to_contain_text("Lulus")

    # langkah: Ringkasan lalu Ekspor PDF
    page.get_by_role("button", name="Ringkasan", exact=True).click()
    with page.expect_download() as dl:
        page.locator("section.summary").get_by_role("button", name="Ekspor PDF").click()
    assert dl.value.suggested_filename == "demo-ruang-kelas-10-x-8-m-sni-6197-2020.pdf"
    path = tmp_path / "demo.pdf"
    dl.value.save_as(path)
    assert path.read_bytes().startswith(b"%PDF")
    if shutil.which("pdftotext"):
        text = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True, check=True).stdout
        assert "Estimasi desain, bukan sertifikasi" in text and "Rp 223.986" in text


def test_demo_b_kamar_tidur_redup_membuat_lux_gagal_lalu_lulus_lagi(page):
    open_demo(page, "Kamar tidur")
    expect(page.locator("g.lamp")).to_have_count(6)
    expect(page.locator(".std")).to_contain_text("120–250")
    rows = page.locator(".checks tbody tr")
    expect(rows.nth(0)).to_contain_text("Lulus")                     # lux
    expect(rows.nth(1)).to_contain_text("Tidak dapat dinilai")       # W/m2: tidak ada di SNI 03-6575-2001
    expect(rows.nth(2)).to_contain_text("Tidak dapat dinilai")       # CRI
    page.get_by_label("Level redup semua lampu").fill("80")
    expect(rows.nth(0)).to_contain_text("Gagal")
    page.get_by_label("Level redup semua lampu").fill("100")
    expect(rows.nth(0)).to_contain_text("Lulus")


def test_demo_c_dari_ruangan_kosong_ke_hasil(page):
    page.get_by_role("button", name="Baru", exact=True).click()
    page.get_by_role("button", name="Buat persegi panjang").click()      # 10 x 8 m
    page.get_by_label("Jenis ruangan").select_option("ruang_kelas")
    page.locator("table.catalog tbody tr", has_text="PH-EC17").first.click()
    page.get_by_role("button", name="Saran otomatis").click()
    expect(page.locator("g.lamp")).to_have_count(38)
    expect(page.locator(".overall")).to_contain_text("Lulus")
