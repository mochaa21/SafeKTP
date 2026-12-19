# Benchmark OCR pada KTP sintetis

Dibuat oleh `tools/benchmark_ocr.py` pada 2026-12-19. 10 KTP fiktif (seed 1000) x 7 variasi (clean, rotate, dark, blur, lowres, noise, berat) = 70 gambar per engine.

Mesin: Windows 11, AMD64 Family 25 Model 68 Stepping 1, AuthenticAMD, Python 3.13.17, CPU saja (tanpa GPU).

## Ringkasan

| Engine | NIK mentah | NIK + koreksi | Kotak NIK tepat | Kolom lain | detik/gambar | Muat model (s) |
|---|---|---|---|---|---|---|
| rapidocr | 100% | 100% | 100% | 97% | 1.64 | 0.8 |
| easyocr | 100% | 100% | 100% | 91% | 4.24 | 11.7 |

## Per variasi (NIK + koreksi / kolom lain)

| Variasi | rapidocr | easyocr |
|---|---|---|
| clean | 100% / 100% | 100% / 92% |
| rotate | 100% / 100% | 100% / 80% |
| dark | 100% / 100% | 100% / 98% |
| blur | 100% / 100% | 100% / 95% |
| lowres | 100% / 100% | 100% / 98% |
| noise | 100% / 100% | 100% / 99% |
| berat | 100% / 80% | 100% / 72% |

## Definisi metrik

- **NIK mentah**: 16 digit NIK muncul persis di teks OCR tanpa koreksi.
- **NIK + koreksi**: NIK ditemukan `find_niks` (koreksi O/0, I/1, dll).
  Ini metrik *recall deteksi NIK* dari SPEC (target >= 95%).
- **Kotak NIK tepat**: kotak OCR berisi NIK tumpang tindih dengan kotak ground truth
  (variasi dengan rotasi hanya dicek teksnya).
- **berat**: gabungan rotate, lowres, dark, noise.
- **Kolom lain**: proporsi 13 kolom (nama, TTL, alamat, ...) yang terbaca dengan kemiripan >= 0.9.
- **detik/gambar**: waktu inferensi rata-rata, tanpa memuat model.
## Kesimpulan (ditulis manual)

- **Engine default: RapidOCR.** Sama-sama menemukan 100% NIK, tetapi kolom lain lebih akurat
  (97% vs 91%), ~2,6x lebih cepat per gambar, model dimuat <1 detik, dan hanya butuh
  ONNX Runtime (jauh lebih kecil dari PyTorch) sehingga cocok untuk `.exe` PyInstaller.
- EasyOCR tetap tersedia sebagai opsi, terutama lemah di kartu miring (80% kolom).
- Tesseract belum dibenchmark (program tidak terpasang di mesin uji); adapternya sudah ada.
- **Batasan jujur:** KTP sintetis jauh lebih bersih daripada foto asli (font seragam, tanpa
  hologram, pantulan, atau lipatan). Angka 100% di sini adalah batas atas, bukan janji akurasi
  di dunia nyata. Variasi `berat` (80% / 72% kolom) memberi gambaran awal penurunan akurasi.
  Set uji perlu diperberat (perspektif, pantulan cahaya, latar meja) di langkah berikutnya.
