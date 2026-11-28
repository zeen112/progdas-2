# Hasil tes T1–T10 (angka acuan PRD di samping hasil sebenarnya)

| ID | Yang diuji | Acuan PRD | Hasil sebenarnya | Selisih | Toleransi | Status |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | Daya total | 765 W | 765 W |  | persis | LULUS |
| T1 | N (metode lumen), N persis | 44,87 → 45 lampu | 44.8718 → 45 lampu |  | persis | LULUS |
| T1 | W/m² | 9,56 | 9.5625 | +0.0025 | ± 0,01 | LULUS |
| T10 | Heatmap hanya di dalam poligon | tidak ada titik di luar | 1024 titik di dalam (64 m² / 0,0625 m² = 1024), 0 di luar |  | persis | LULUS |
| T10 | Lampu di luar poligon ditolak | ditolak | ditolak: Lampu 3 (PH-EC17) di posisi (8; 6) m berada di luar denah dan ditolak. |  | persis | LULUS |
| T10 | Luas poligon L | 64 m² | 64 m² |  | persis | LULUS |
| T2 | Lux tepat di bawah lampu (h = 1,95 m, LLF 1, k 0) | 122,26 lux | 122.2621 lux | +0.002% | 1% | LULUS |
| T3 | Lux pada r = h = 1,95 m | 28,06 lux | 28.0581 lux | -0.007% | 1% | LULUS |
| T4 | Biaya per bulan | Rp 265.247 | Rp 265.247 (tepat 265246.92) | +0 | Rp 1 | LULUS |
| T4 | kWh per bulan | 183,6 kWh | 183.6000 kWh |  | persis | LULUS |
| T5 | Daya lampu 9 W, level 0,5, f = 0,1 | 4,95 W | 4.950000 W |  | persis | LULUS |
| T5 | Lumen pada level 0,5 | 50% dari nominal | 50.0000% dari nominal |  | persis | LULUS |
| T6 | CRI 80 terhadap minimum 80 | Lulus | 80 vs 80 → Lulus |  | status persis | LULUS |
| T6 | Lux maksimum | 543,9 | 543.852 | -0.009% | 1% | LULUS |
| T6 | Lux minimum | 198,9 | 198.857 | -0.022% | 1% | LULUS |
| T6 | Lux rata-rata (k = 0,10) | ≈ 427,5 | 427.523 | +0.005% | 1% | LULUS |
| T6 | Lux rata-rata terhadap 350 | Lulus | 427.52 vs 350 → Lulus |  | status persis | LULUS |
| T6 | Lux rata-rata, k = 0 | ≈ 388,7 | 388.657 | -0.011% | 1% | LULUS |
| T6 | U0 | 0,47 | 0.46514 | -1.035% relatif; -0.00486 mutlak | 1% relatif (acuan 2 desimal) | LULUS |
| T6 | W/m² terhadap batas 11,95 | 9,56 → Lulus | 9.5625 → Lulus |  | ± 0,01; status persis | LULUS |
| T7 | Laboratorium pada SNI 6197:2020 | Tidak dapat dinilai, tanpa pindah standar | lux: Tidak dapat dinilai; W/m²: Tidak dapat dinilai; standar tetap sni_6197_2020 |  | status persis | LULUS |
| T7 | Lampu tanpa nilai lumen | Tidak dapat dinilai, tanpa angka tebakan | lux: Tidak dapat dinilai; nilai lux = None |  | status persis | LULUS |
| T8 | Simpan desain T6, buka lagi, analisis ulang (tingkat mesin + JSON) | sama persis | sama persis |  | persis | LULUS |
| T9 | Arus (pandapower) | 3,70 A | 3.7197 A | +0.532% | ± 2% | LULUS |
| T9 | Drop tegangan (%) | ≈ 0,65% | 0.6457% | -0.664% | ± 2% | LULUS |
| T9 | Drop tegangan (V) | ≈ 1,49 V | 1.4851 V | -0.330% | ± 2% | LULUS |

Catatan:
- **T6 U0**: Acuan 0,47 ditulis 2 desimal di PRD (198,9 / 427,5 = 0,4653). Hasil dibulatkan 2 desimal = 0,47, sama dengan acuan; selisih relatif mentah terhadap angka bulat itu 1,03%, yaitu artefak pembulatan acuan, bukan selisih perhitungan.
- **T9 Drop tegangan (%)**: pandapower 3.5.6; R dan X × 6; arus satu fase = arus saluran pandapower × √3·400/230.
