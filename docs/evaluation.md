# Evaluasi SafeKTP pada dokumen sintetis

Dibuat oleh `tools/eval_pipeline.py` pada 2026-12-20 dengan engine `rapidocr`. 10 dokumen fiktif per jenis x 7 variasi foto = 280 gambar. Jenis dokumen ditebak otomatis (tanpa `--doc`). Mesin: Windows 11, CPU. Durasi 14.4 menit.

| Dokumen | Nomor identitas | Jenis dokumen benar | Recall nomor | Lolos sensor | Nomor tidak tertutup (GT) | Foto tidak tertutup (GT) |
|---|---|---|---|---|---|---|
| KTP | NIK | 100.0% | **100.0%** | **0.0%** | 0.0% | 0.0% |
| SIM | No. SIM | 98.6% | **98.6%** | **0.0%** | 0.0% | 0.0% |
| NPWP | NPWP + NIK | 100.0% | **95.7%** | **0.0%** | 0.0% | tanpa foto |
| KK | No. KK + NIK semua anggota | 100.0% | **82.9%** | **0.0%** | 0.0% | tanpa foto |

Target SPEC: recall >= 95%, lolos sensor 0%.

## KTP per variasi

| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) |
|---|---|---|---|---|---|
| clean | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| rotate | 10 | 100.0% | 100.0% | 0.0% | n/a (miring) |
| dark | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| blur | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| lowres | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| noise | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| berat | 10 | 100.0% | 100.0% | 0.0% | n/a (miring) |

## SIM per variasi

| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) |
|---|---|---|---|---|---|
| clean | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| rotate | 10 | 100.0% | 100.0% | 0.0% | n/a (miring) |
| dark | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| blur | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| lowres | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| noise | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| berat | 10 | 90.0% | 90.0% | 0.0% | n/a (miring) |

## NPWP per variasi

| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) |
|---|---|---|---|---|---|
| clean | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| rotate | 10 | 100.0% | 100.0% | 0.0% | n/a (miring) |
| dark | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| blur | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| lowres | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| noise | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| berat | 10 | 100.0% | 70.0% | 0.0% | n/a (miring) |

## KK per variasi

| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) |
|---|---|---|---|---|---|
| clean | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| rotate | 10 | 100.0% | 100.0% | 0.0% | n/a (miring) |
| dark | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| blur | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| lowres | 10 | 100.0% | 80.0% | 0.0% | 0.0% |
| noise | 10 | 100.0% | 100.0% | 0.0% | 0.0% |
| berat | 10 | 100.0% | 0.0% | 0.0% | n/a (miring) |

## Catatan

- Preset `maksimal`, mode hitam solid. Lolos sensor = verifikasi OCR ulang menemukan
  nomor identitas utuh/potongan >= 6 digit, atau detektor wajah masih menemukan wajah;
  dihitung atas dokumen yang nomornya terdeteksi.
- Recall nomor = SEMUA nomor identitas dokumen itu ditemukan (untuk KK: No. KK dan NIK
  setiap anggota keluarga).
- Cek ground truth (GT) memeriksa piksel kotak asli tertutup hitam; hanya untuk gambar
  tegak (variasi `rotate` dan `berat` dilewati).
- Pas foto pada dokumen sintetis adalah wajah kartun gambaran kode, bukan foto orang.
- Variasi `berat` = gabungan rotate, lowres, dark, noise.
- Dokumen sintetis lebih bersih dan tata letaknya hanya meniru struktur umum; angka ini
  batas atas, bukan jaminan untuk foto dokumen asli.
