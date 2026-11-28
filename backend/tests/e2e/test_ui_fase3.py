"""Fase 3: antarmuka. Alur dari denah kosong sampai hasil, tanpa galat konsol."""
import json

from playwright.sync_api import expect


def idn(x, d=0):
    """Format angka gaya Indonesia: 1.234,5."""
    return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def rect(page, length=None, width=None):
    page.get_by_role("button", name="Buat persegi panjang").click()
    expect(page.locator(".facts div", has_text="Luas denah")).to_contain_text("m²")


def pick_catalog(page, lamp_id):
    page.locator("table.catalog tbody tr", has_text=lamp_id).first.click()


def m2px(page, x, y):
    return page.evaluate("""([x, y]) => {
        const svg = document.querySelector('svg.plan'); const pt = svg.createSVGPoint(); pt.x = x; pt.y = y;
        const r = pt.matrixTransform(svg.getScreenCTM()); return [r.x, r.y]; }""", [x, y])


def lamp_label(page, i=0):
    return page.locator("g.lamp").nth(i).get_attribute("aria-label")


def test_antarmuka_menampilkan_disclaimer_dan_denah_kosong(page):
    expect(page.get_by_text("Estimasi desain, bukan sertifikasi").first).to_be_visible()
    expect(page.get_by_text("Denah masih kosong.")).to_be_visible()
    expect(page.get_by_text("Gambar denah untuk melihat hasil perhitungan.")).to_be_visible()


def test_alur_lengkap_denah_kosong_sampai_hasil_simpan_dan_buka(page):
    page.get_by_label("Nama proyek").fill("Kelas A")
    rect(page)
    expect(page.locator(".facts div", has_text="Luas denah")).to_contain_text("80,00 m²")
    page.get_by_label("Jenis ruangan").select_option("ruang_kelas")
    pick_catalog(page, "PH-EC17")
    page.get_by_role("button", name="Saran otomatis").click()
    expect(page.locator("g.lamp")).to_have_count(38)
    expect(page.locator(".overall")).to_contain_text("Lulus")
    expect(page.locator(".checks")).to_contain_text("≥ 350 lux")
    lux_text = page.locator(".lux-hero .big span").inner_text()
    assert 350 <= float(lux_text.replace(",", ".")) < 400

    # biaya: 38 x 17 W = 646 W; 8 jam x 30 hari; tarif B-2 Rp 1.444,70
    page.get_by_label("Golongan tarif PLN").select_option("B-2")
    kwh = 646 * 8 * 30 / 1000
    rp = round(kwh * 1444.70)
    expect(page.locator(".facts div", has_text="Energi per bulan")).to_contain_text(f"{idn(kwh, 1)} kWh")
    expect(page.locator(".facts div", has_text="Biaya per bulan")).to_contain_text(f"Rp {idn(rp)}")

    # sirkuit lewat /api/circuit (pandapower); angka layar = angka API untuk masukan yang sama
    page.get_by_role("button", name="Tambah sirkuit").click()
    page.get_by_role("button", name="Semua lampu bebas").click()
    box = page.get_by_label("Hasil sirkuit S1")
    expect(box).to_contain_text("Drop tegangan")
    api = page.request.post(page.base + "/api/circuit", data={"power_w": 646, "length_m": 10, "cross_section_mm2": 2.5}).json()
    expect(box).to_contain_text(f"{idn(api['current_a'], 2)} A")
    expect(box).to_contain_text(f"{idn(api['drop_v'], 2)} V ({idn(api['drop_percent'], 2)}%)")

    # simpan, mulai proyek baru, buka lagi: hasil sama
    page.get_by_role("button", name="Simpan").click()
    expect(page.locator(".notice")).to_contain_text("kelas-a.json")
    saved = json.loads(page.request.get(page.base + "/api/designs/kelas-a").text())
    assert len(saved["lamps"]) == 38 and saved["circuits"][0]["lamp_indices"] == list(range(38))
    page.get_by_role("button", name="Baru", exact=True).click()
    expect(page.locator("g.lamp")).to_have_count(0)
    page.get_by_role("button", name="Buka", exact=True).click()
    page.get_by_role("dialog").get_by_role("button", name="Kelas A").click()
    expect(page.locator("g.lamp")).to_have_count(38)
    expect(page.locator(".lux-hero .big span")).to_have_text(lux_text)
    expect(page.get_by_label("Hasil sirkuit S1")).to_contain_text(f"{idn(api['current_a'], 2)} A")


def test_lampu_di_luar_denah_ditolak_saat_diseret_dan_saat_diketik(page):
    rect(page)
    pick_catalog(page, "PH-EC17")
    page.get_by_role("button", name="Tambah ke denah").click()
    expect(page.locator("g.lamp")).to_have_count(1)
    before = lamp_label(page)
    cx, cy = page.locator("g.lamp circle.lamp-dot").first.evaluate("e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }")
    ox, oy = m2px(page, -0.6, -0.6)
    page.mouse.move(cx, cy); page.mouse.down(); page.mouse.move(ox, oy, steps=10); page.mouse.up()
    expect(page.locator(".notice")).to_contain_text("di luar denah dan ditolak")
    assert lamp_label(page) == before   # posisi dikembalikan

    page.locator(".notice .icon").click()
    page.get_by_label("x lampu 1").fill("50")
    expect(page.locator(".notice")).to_contain_text("berada di luar denah dan ditolak")
    assert lamp_label(page) == before


def test_lampu_dari_katalog_diseret_ke_denah_dan_di_luar_ditolak(page):
    rect(page)
    pick_catalog(page, "PH-EC13")
    src = page.locator("table.catalog tbody tr", has_text="PH-EC13").first
    inside = m2px(page, 3.0, 2.0)
    src.drag_to(page.locator("svg.plan"), target_position={"x": inside[0] - page.locator("svg.plan").bounding_box()["x"], "y": inside[1] - page.locator("svg.plan").bounding_box()["y"]})
    expect(page.locator("g.lamp")).to_have_count(1)
    assert "PH-EC13" in lamp_label(page)
    outside = m2px(page, -0.6, 4.0)
    bb = page.locator("svg.plan").bounding_box()
    src.drag_to(page.locator("svg.plan"), target_position={"x": outside[0] - bb["x"], "y": outside[1] - bb["y"]})
    expect(page.locator(".notice")).to_contain_text("di luar denah dan ditolak")
    expect(page.locator("g.lamp")).to_have_count(1)


def test_bentuk_bebas_L_menghasilkan_luas_64(page):
    page.get_by_role("button", name="Gambar bentuk bebas").click()
    for x, y in [(0, 0), (10, 0), (10, 4), (6, 4), (6, 8), (0, 8)]:
        px, py = m2px(page, x, y)
        page.mouse.click(px, py)
    px, py = m2px(page, 0, 0)
    page.mouse.click(px, py)  # klik titik pertama menutup bentuk
    expect(page.locator(".facts div", has_text="Luas denah")).to_contain_text("64,00 m²")
    expect(page.locator("details.vertices summary")).to_contain_text("(6)")
    # lampu di sisi yang hilang (x 8, y 6) ditolak lewat ketikan
    pick_catalog(page, "PH-EC17")
    page.get_by_role("button", name="Tambah ke denah").click()
    page.get_by_label("x lampu 1").fill("8")
    page.get_by_label("y lampu 1").fill("6")
    expect(page.locator(".notice")).to_contain_text("di luar denah dan ditolak")


def test_nilai_standar_kosong_tidak_dapat_dinilai_dan_tidak_pindah_diam_diam(page):
    rect(page)
    page.get_by_label("Jenis ruangan").select_option("laboratorium")
    pick_catalog(page, "PH-EC17")
    page.get_by_role("button", name="Tambah ke denah").click()
    expect(page.locator(".checks")).to_contain_text("Tidak dapat dinilai")
    expect(page.get_by_text("Nilai belum tersedia di standar ini").first).to_be_visible()
    assert page.locator("label", has_text="Jenis ruangan").locator("xpath=preceding-sibling::label//select").input_value() == "sni_6197_2020"   # tidak pindah sendiri
    page.get_by_role("button", name="Pindah ke SNI 03-6575-2001").click()
    expect(page.locator(".std")).to_contain_text("500")
    expect(page.locator(".checks")).to_contain_text("≥ 500 lux")


def test_dimming_hanya_untuk_lampu_yang_bisa_diredupkan(page):
    rect(page)
    for lamp in ("PH-WIZ9", "PH-EC17", "PH-WIZ9"):
        pick_catalog(page, lamp)
        page.get_by_role("button", name="Tambah ke denah").click()
    rows = page.locator(".lamp-list tbody tr")
    expect(rows).to_have_count(3)
    expect(rows.nth(1)).to_contain_text("tidak bisa")          # EC17 tidak bisa diredupkan
    page.get_by_label("Level redup lampu 1").fill("50")
    expect(rows.nth(0)).to_contain_text("4,95")                # 9 W, level 0,5, f = 0,1 -> 4,95 W (T5)
    expect(rows.nth(1)).to_contain_text("17,00")
    expect(rows.nth(2)).to_contain_text("9,00")
    expect(page.get_by_text("beragam")).to_be_visible()        # penggeser 'semua' mengikuti lampu sebenarnya
    page.get_by_role("button", name="Kembalikan semua ke 100%").click()
    expect(rows.nth(0)).to_contain_text("9,00")
    page.get_by_label("Level redup semua lampu").fill("60")
    expect(rows.nth(0)).to_contain_text("5,76")                # 9 x (0,1 + 0,9 x 0,6) = 5,76 W
    expect(rows.nth(2)).to_contain_text("5,76")
    expect(rows.nth(1)).to_contain_text("17,00")               # lampu yang tidak bisa diredupkan tidak berubah


def test_impor_csv_menambah_lampu_valid_dan_menampilkan_baris_ditolak(page):
    csv = ("id,brand,name,type,watt,lumen,cct_k,cri,beam_deg,dimmable,power_factor,life_hours,price_idr,source_url\n"
           "X-1,Acme,Downlight Uji 10 W,downlight,10,900,4000,80,100,ya,,20000,,\n"
           "X-2,Acme,Rusak,downlight,sepuluh,900,4000,80,100,ya,,20000,,\n").encode()
    page.set_input_files("input[type=file]", files=[{"name": "uji.csv", "mimeType": "text/csv", "buffer": csv}])
    expect(page.get_by_text("1 lampu ditambahkan, 1 baris ditolak.")).to_be_visible()
    expect(page.get_by_text("bukan angka")).to_be_visible()
    expect(page.locator("table.catalog tbody tr", has_text="X-1")).to_have_count(1)


def test_filter_katalog_dan_sel_kosong_tampil_strip(page):
    page.get_by_label("Redup").select_option("true")
    expect(page.locator("table.catalog tbody tr")).to_have_count(1)
    page.get_by_label("Redup").select_option("")
    page.get_by_label("Cari").fill("SmartBright")
    expect(page.locator("table.catalog tbody tr")).to_have_count(2)       # downlight DN027B dan panel
    expect(page.locator("table.catalog tbody tr", has_text="PH-SB9").locator(".na").first).to_be_visible()


def test_keyboard_menggeser_lampu_terpilih(page):
    rect(page)
    pick_catalog(page, "PH-EC17")
    page.get_by_role("button", name="Tambah ke denah").click()
    lamp = page.locator("g.lamp").first
    lamp.focus()
    before = lamp_label(page)
    page.keyboard.press("ArrowRight")
    after = lamp_label(page)
    assert before != after and "x 5,05" in after


def test_ukuran_ponsel_tanpa_scroll_horizontal(browser, server):
    pg = browser.new_page(viewport={"width": 390, "height": 844})
    pg.goto(server + "/")
    pg.get_by_role("button", name="Buat persegi panjang").click()
    expect(pg.locator("svg.plan")).to_be_visible()
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    pg.close()


def test_bacaan_lux_saat_kursor_di_denah_sama_dengan_nilai_api(page):
    rect(page)
    pick_catalog(page, "PH-EC17")
    page.get_by_role("button", name="Tambah ke denah").click()      # ditaruh di titik tengah (5; 4)
    design = {"version": 1, "name": "x", "room": {"polygon_m": [[0, 0], [10, 0], [10, 8], [0, 8]], "ceiling_height_m": 3, "work_plane_height_m": 0.75, "type_id": None},
              "standard_id": None, "lamps": [{"catalog_id": "PH-EC17", "x_m": 5.0, "y_m": 4.0, "dim_level": 1.0}],
              "params": {"llf": 0.8, "cu": 0.6, "reflection_k": 0.1, "grid_m": 0.25, "dim_min_power_f": 0.1, "default_beam_deg": 120, "default_power_factor": 0.9, "max_drop_percent": 5},
              "cost": {"tariff_id": None, "rp_per_kwh": None, "hours_per_day": 8, "days_per_month": 30}, "circuits": []}
    h = page.request.post(page.base + "/api/analyze", data=design).json()["heatmap"]
    for r, c in [(5, 7), (12, 30), (20, 12)]:                       # baris = y, kolom = x
        px, py = m2px(page, h["xs"][c], h["ys"][r])
        page.mouse.move(px, py)
        text = page.locator(".readout b").inner_text()
        assert abs(int(text.split()[0].replace(".", "")) - h["values"][r][c]) <= 0.51, (text, h["values"][r][c])
