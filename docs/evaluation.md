# Evaluasi SafeKTP pada KTP sintetis

Dibuat oleh `tools/eval_pipeline.py` pada 2026-12-19 dengan engine `rapidocr`. 15 KTP fiktif (seed 5000) x 7 variasi = 105 gambar. Mesin: Windows 11, CPU. Durasi 3.9 menit.

| Metrik | Hasil | Target SPEC |
|---|---|---|
| Recall deteksi NIK | **100.0%** | >= 95% |
| Lolos sensor (NIK terbaca ulang setelah sensor) | **0.0%** | 0% |
| Kotak NIK asli tidak tertutup (cek ground truth, 75 kartu tegak) | **0.0%** | 0% |

## Per variasi

| Variasi | n | Recall NIK | Lolos sensor | Tidak tertutup (GT) |
|---|---|---|---|---|
| clean | 15 | 100.0% | 0.0% | 0.0% |
| rotate | 15 | 100.0% | 0.0% | n/a (miring) |
| dark | 15 | 100.0% | 0.0% | 0.0% |
| blur | 15 | 100.0% | 0.0% | 0.0% |
| lowres | 15 | 100.0% | 0.0% | 0.0% |
| noise | 15 | 100.0% | 0.0% | 0.0% |
| berat | 15 | 100.0% | 0.0% | n/a (miring) |

## Catatan

- Preset `maksimal`, mode hitam solid. Lolos sensor = verifikasi OCR ulang menemukan NIK
  utuh atau potongan >= 6 digit, dihitung atas kartu yang NIK-nya terdeteksi.
- Kartu yang NIK-nya tidak terdeteksi tidak disensor otomatis; aplikasi menampilkan
  peringatan agar pengguna menggambar kotak manual.
- Variasi `berat` = gabungan rotate, lowres, dark, noise.
- KTP sintetis lebih bersih daripada foto asli; angka ini batas atas, bukan jaminan.
