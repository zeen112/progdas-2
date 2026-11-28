# Planner Pencahayaan SNI

> **Estimasi desain, bukan sertifikasi.**

Aplikasi localhost untuk menghitung lux, heatmap, efek dimming, daya, biaya listrik, dan drop tegangan sirkuit per ruangan,
lalu menilainya terhadap SNI. Mesin hitung Python (numpy + **pandapower**), backend FastAPI di `127.0.0.1`, antarmuka React.
Hanya untuk localhost, tanpa login.

## Menjalankan (satu perintah)

```bash
python run.py
```

(Di Windows: `py run.py`.) Perintah ini mengerjakan semuanya berurutan dan membuka browser di `http://127.0.0.1:8000`:

1. membuat `.venv` di folder ini dan menjalankan ulang dirinya di dalamnya (Python sistem tidak disentuh);
2. memasang `backend/requirements.txt` bila perlu. **Bila gagal, berhenti dan menampilkan galat asli pip.** pandapower wajib dan tidak diganti rumus tangan;
3. memastikan `pandapower.runpp` berjalan pada jaringan uji; bila gagal, berhenti dan menampilkan galat aslinya;
4. memakai build antarmuka yang disertakan (`frontend/dist`). Node.js **tidak** dibutuhkan kecuali sumber antarmuka diubah;
5. menjalankan server di `127.0.0.1` yang juga menyajikan antarmuka web.

Kebutuhan: **Python 3.10 atau lebih baru** (diuji hanya pada 3.12) dan koneksi internet pada saat pertama (memasang dependensi, beberapa menit). Setelah itu berjalan offline.

| Pilihan | Fungsi |
| --- | --- |
| `--port 8010` | port awal (bawaan 8000; bila terpakai dicoba port berikutnya) |
| `--no-browser` | jangan buka browser otomatis |
| `--check` | siapkan dan verifikasi saja (venv, dependensi, pandapower, antarmuka), tanpa server |
| `--test` | jalankan seluruh tes pytest |
| `--rebuild` | bangun ulang antarmuka (perlu Node.js 20+); otomatis bila sumber di `frontend/src` berubah |

Untuk pengembangan antarmuka: jalankan `python run.py --no-browser` di satu terminal, lalu `npm run dev` di `frontend/` (Vite di `127.0.0.1:5173`, meneruskan `/api` ke backend).

## Langkah demo (sekitar 5 menit)

Langkah-langkah ini dijalankan otomatis sebagai tes (`backend/tests/e2e/test_ui_fase5.py`).

**A. Ruang kelas 10 × 8 m, SNI 6197:2020**

1. Klik **Buka** lalu pilih *Demo: Ruang kelas 10 x 8 m (SNI 6197:2020)*.
2. Terlihat 38 lampu PH-EC17, peta lux, **358 lux** rata-rata, tiga butir *Lulus* (lux, W/m², CRI), 155,0 kWh dan **Rp 223.986** per bulan (tarif B-2), serta dua sirkuit dengan arus dan drop tegangan dari pandapower.
3. Seret satu lampu ke luar denah: ditolak dan posisinya dikembalikan. Panah keyboard menggeser lampu terpilih.
4. Ubah *Jenis ruangan* menjadi **Laboratorium**: SNI 6197:2020 tidak punya nilainya, jadi tampil *Tidak dapat dinilai* (tidak ditebak) dan ada tombol **Pindah ke SNI 03-6575-2001** (tidak pindah sendiri). Kembalikan ke Ruang kelas.
5. Klik **Ringkasan** (satu layar), lalu **Ekspor PDF**. Angka di PDF sama dengan layar.

**B. Kamar tidur 4 × 3,5 m, SNI 03-6575-2001 (lampu WiZ yang bisa diredupkan)**

1. **Buka** → *Demo: Kamar tidur 4 x 3,5 m (SNI 03-6575-2001)*. Standar ini memberi rentang 120–250 lux; hasil di luar rentang dinilai *Gagal*. W/m² dan CRI *Tidak dapat dinilai* karena standar ini tidak memuatnya, jadi status keseluruhan juga tidak diklaim *Lulus*.
2. Geser **Redupkan semua lampu** ke 80%: lux turun di bawah 120 dan status menjadi *Gagal*, daya turun (lebih kecil dari penurunan cahaya karena driver punya daya minimum, asumsi f). Kembalikan ke 100%: *Lulus* lagi.

**C. Dari ruangan kosong**

1. **Baru** → **Buat persegi panjang** (10 × 8 m) atau **Gambar bentuk bebas** (klik titik-titik sudut; klik titik pertama untuk menutup).
2. Pilih jenis ruangan *Ruang kelas*, pilih satu atau beberapa tipe lampu untuk saran (atau pilih satu lampu di katalog), lalu klik **Saran otomatis**. Sistem mencari susunan yang memenuhi lux rata-rata, batas daya per luas, dan CRI dari standar; posisi lampu mengikuti denah yang sedang dibuat.
3. Pilih golongan tarif, kelompokkan lampu ke sirkuit, isi panjang kabel dan penampang. **Simpan** menulis satu berkas JSON di `backend/designs/`.

## Struktur folder

```
lighting-planner/
  run.py                    # satu perintah untuk semuanya
  backend/
    app/
      main.py               # FastAPI, semua rute /api/*
      store.py              # baca katalog/standar/tarif, simpan desain
      pdf.py                # laporan PDF (matplotlib + reportlab), hanya menyusun ulang hasil analisis
      engine/
        photometry.py       # lux titik-demi-titik dan grid heatmap
        lumen.py            # jumlah lampu (metode lumen) dan saran grid
        standards.py        # cek kepatuhan; nilai kosong = "Tidak dapat dinilai"
        cost.py             # dimming, kWh, biaya
        circuit.py          # pandapower (wajib): arus dan drop tegangan
        analysis.py         # satu pintu: desain masuk, semua hasil keluar
    data/                   # lamps.csv, standards.json, tariffs.json
    designs/                # satu JSON per desain (termasuk dua desain demo)
    tools/make_demo_designs.py
    tests/                  # T1-T10, API, UI (e2e/), hasil_tes.md
  frontend/                 # React + Vite; hasil build di frontend/dist
```

## Tes

```bash
python run.py --test
```

Menjalankan tes mesin (T1–T10), API, dan data. Tes antarmuka di browser (`backend/tests/e2e`) bersifat opsional dan dilewati otomatis bila Playwright tidak ada:

```bash
.venv/bin/pip install -r backend/requirements-dev.txt     # Windows: .venv\Scripts\pip
.venv/bin/python -m playwright install chromium
cd backend && ../.venv/bin/python -m pytest -q
```

Angka hasil T1–T10 di samping angka acuan ditulis ulang ke `backend/tests/hasil_tes.md` setiap tes dijalankan. Angka acuan tidak pernah diubah supaya tes lulus.

## Data dan sumber (nilai kosong tidak pernah ditebak)

- `backend/data/lamps.csv`: 7 lampu Philips, kolom PRD ditambah kolom `notes` untuk keterbatasan sumber (mis. lumen panel dihitung 100 lm/W × 24 W, bukan angka datasheet; PH-T8-18 dan PH-PNL24 hanya dari cuplikan pencarian dan belum dikonfirmasi tersedia di Indonesia). Sel kosong tampil sebagai "–". Hanya sudut sebar dan faktor daya yang punya nilai bawaan, dan pemakaiannya diumumkan sebagai asumsi.
- `backend/data/standards.json`: daftar standar yang tersedia beserta sumber nilainya. Berkas bisa berisi beberapa standar di dalam kunci `standards`, atau satu objek standar langsung; hanya standar yang tercantum yang muncul di aplikasi. Nilai kosong tidak ditebak.
- `backend/data/tariffs.json`: 21 golongan tarif PLN triwulan IV 2026 (1 Okt–31 Des 2026) mengikuti satu sumber media; media lain memuat angka berbeda untuk B-3, I-3, I-4, dan P-2. Tarif manual selalu tersedia.
- Impor katalog: tombol *Impor katalog CSV* di langkah 3 (kolom wajib sama dengan `lamps.csv`; baris rusak ditolak dengan nomor baris dan alasannya, baris valid tetap masuk; id yang sudah ada tidak ditimpa).

## Asumsi yang dipakai (tampil di layar dan PDF, bisa diubah di langkah 7)

| Asumsi | Bawaan | Catatan |
| --- | --- | --- |
| LLF (faktor kehilangan cahaya) | 0,8 | |
| CU (koefisien pemanfaatan) | 0,6 | dipakai metode lumen dan saran otomatis |
| k (pantulan sederhana) | 0,10 | 0 = cahaya langsung saja |
| f (daya minimum driver saat redup) | 0,1 | P = P nominal × (f + (1 − f) × level) |
| Sudut sebar bawaan | 120° | hanya bila sudut sebar lampu kosong |
| Faktor daya bawaan | 0,9 | hanya bila faktor daya lampu kosong |
| Batas drop tegangan | 5% | **belum dicocokkan dengan PUIL 2011** |
| Data kabel tembaga | 1,5 mm² = 12,1 Ω/km; 2,5 mm² = 7,41 Ω/km; X = 0,08 Ω/km | R dari IEC 60228 (20 °C) menurut ingatan penulis PRD, **belum diverifikasi**; X adalah asumsi |

## Batasan yang diketahui

- Model cahaya sederhana: tanpa pantulan detail, tanpa penghalang, tanpa distribusi asimetris (IES/LDT). Hasilnya estimasi.
- Rekomendasi hanya bisa menjamin butir standar yang angkanya tersedia. Kalau data lux, daya per luas, atau CRI kosong, sistem menjelaskan butir yang hilang dan tidak mengarang nilainya.
- Sirkuit: hanya kabel tembaga 1,5 dan 2,5 mm², model satu fase di pandapower, satu lampu hanya boleh di satu sirkuit. Pilihan seri tersedia untuk melihat skema, tetapi bukan saran instalasi LED; perhitungan arus dan drop tegangan tetap menganggap beban paralel.
- Perubahan bentuk denah yang membuat lampu jatuh di luar denah ditolak (lampu tidak dihapus diam-diam). Saran otomatis menimpa daftar lampu dan mengosongkan nomor lampu di sirkuit.
- Belum diuji di Windows dan macOS (hanya Ubuntu 24.04). Belum ada mode gelap dan belum ada tes aksesibilitas otomatis.

## Cara kerja fitur (ringkas)

- **Denah** — panjang dan lebar di panel mengikuti ukuran denah yang sedang terlihat. Denah persegi panjang maupun bentuk bebas memakai titik sudut yang sama untuk menghitung luas dan menempatkan lampu.
- **Saran otomatis** — centang semua tipe lampu yang ingin dipakai. Setiap tipe terpilih dipakai minimal satu kali; lampu lain ditambahkan atau dikurangi berdasarkan heatmap, bukan tebakan jumlah saja. Sistem menolak rekomendasi yang melewati batas daya atau CRI, dan memberi tahu bila angka standar tidak tersedia.
- **Standar** — lux rata-rata harus memenuhi batas bawah dan, bila ada, batas atas. Status keseluruhan hanya *Lulus* kalau semua butir yang diminta punya angka dan lolos. Nilai yang memang tidak dicantumkan standar tetap *Tidak dapat dinilai*.
- **Rangkaian kabel** — pilih seri atau paralel pada panel sirkuit. Pilihan dan penjelasan sederhananya muncul di hasil; PDF juga menggambar skemanya dengan nomor lampu yang sama seperti di denah.
- **Geser lampu** — pratinjau saat menyeret lampu dari katalog dibuat transparan supaya tidak menutup denah. Saat lampu yang sudah terpasang digeser, lampu lain tetap di tempatnya.
- **PDF** — gambar denah, peta lux, angka hasil, dan skema kabel disusun dari analisis yang sama dengan layar agar nilainya tidak berbeda.

## Pemecahan masalah

- *pip gagal*: baca galat asli yang tercetak; biasanya koneksi, atau Python di luar rentang yang didukung pandapower. Di Debian/Ubuntu mungkin perlu `sudo apt install python3-venv`.
- *Peringatan `numba`*: pandapower menampilkannya karena numba tidak dipasang. Tidak berbahaya; jaringan sirkuit sangat kecil dan dihitung dengan `numba=False`.
- *Port terpakai*: `python run.py --port 8010`.
- *Node.js tidak ditemukan*: tidak masalah selama `frontend/dist` sesuai sumber. Bila Anda mengubah `frontend/src`, pasang Node.js 20+ lalu `python run.py --rebuild`.

## Lingkungan yang diuji

| Komponen | Versi |
| --- | --- |
| OS | Ubuntu 24.04 |
| Python | 3.12.3 |
| Node / npm (hanya untuk build) | 22.23.5 / 10.9.9 |
| pandapower (wajib) | 3.5.6 (`runpp` pada jaringan uji berhasil) |
| numpy / pandas | 2.4.6 / 2.3.3 (dipilih otomatis oleh pip bersama pandapower) |
| fastapi / uvicorn | 0.165.0 / 0.54.0 |
| matplotlib / reportlab | 3.11.2 / 5.0.1 (instalasi bersih memasang reportlab 5.1.0; tes backend, termasuk PDF, lulus juga di sana) |
| React / Vite | 19.3 / 8.3 |
| Chromium (tes UI) | 157 lewat Playwright 1.63 |
