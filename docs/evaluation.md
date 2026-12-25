# Evaluasi SafeKTP pada dokumen sintetis

Dibuat oleh `tools/eval_pipeline.py` pada 2026-12-25 dengan engine `rapidocr 1.4.4`. 10 dokumen fiktif per jenis x 7 variasi foto = 280 gambar. Jenis dokumen ditebak otomatis (tanpa `--doc`). Mesin: Windows 11, CPU. Durasi 13.0 menit.

| Dokumen | Nomor identitas | Jenis dokumen benar | Recall nomor | Lolos sensor | Nomor tidak tertutup (GT) | Tanpa peringatan | Foto tidak tertutup (GT) |
|---|---|---|---|---|---|---|---|
| KTP | NIK | 100.0% | **100.0%** | **0.0%** | 0.0% | 0.0% | 0.0% |
| SIM | No. SIM | 100.0% | **100.0%** | **0.0%** | 0.0% | 0.0% | 0.0% |
| NPWP | NPWP + NIK | 100.0% | **94.3%** | **0.0%** | 0.0% | 0.0% | tanpa foto |
| KK | No. KK + NIK semua anggota | 100.0% | **84.3%** | **0.0%** | 0.0% | 0.0% | tanpa foto |

Target SPEC: recall >= 95%, lolos sensor 0%.

## KTP per variasi

| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) | Tanpa peringatan |
|---|---|---|---|---|---|---|
| clean | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| rotate | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| dark | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| blur | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| lowres | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| noise | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| berat | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |

## SIM per variasi

| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) | Tanpa peringatan |
|---|---|---|---|---|---|---|
| clean | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| rotate | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| dark | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| blur | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| lowres | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| noise | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| berat | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |

## NPWP per variasi

| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) | Tanpa peringatan |
|---|---|---|---|---|---|---|
| clean | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| rotate | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| dark | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| blur | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| lowres | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| noise | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| berat | 10 | 100.0% | 60.0% | 0.0% | 0.0% | 0.0% |

## KK per variasi

| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) | Tanpa peringatan |
|---|---|---|---|---|---|---|
| clean | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| rotate | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| dark | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| blur | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| lowres | 10 | 100.0% | 90.0% | 0.0% | 0.0% | 0.0% |
| noise | 10 | 100.0% | 100.0% | 0.0% | 0.0% | 0.0% |
| berat | 10 | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |

## Catatan

- Preset `maksimal`, mode hitam solid. Lolos sensor = verifikasi OCR ulang menemukan
  nomor identitas utuh/potongan >= 6 digit, atau detektor wajah masih menemukan wajah;
  dihitung atas dokumen yang nomornya terdeteksi.
- Recall nomor = SEMUA nomor identitas dokumen itu ditemukan (untuk KK: No. KK dan NIK
  setiap anggota keluarga).
- Cek ground truth (GT) memeriksa piksel kotak asli tertutup hitam, termasuk pada kartu
  miring, dan dihitung atas SEMUA dokumen (juga yang nomornya tidak terdeteksi).
- Tanpa peringatan = ada nomor yang tidak tertutup dan aplikasi tidak memperingatkan.
- Pas foto pada dokumen sintetis adalah wajah kartun gambaran kode, bukan foto orang.
- Variasi `berat` = gabungan rotate, lowres, dark, noise.
- Dokumen sintetis lebih bersih dan tata letaknya hanya meniru struktur umum; angka ini
  batas atas, bukan jaminan untuk foto dokumen asli.
