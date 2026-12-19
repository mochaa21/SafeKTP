# SafeKTP - Spesifikasi Proyek (untuk Claude Code)

Aplikasi desktop Python 100% offline untuk mengamankan foto/scan dokumen identitas Indonesia (KTP, KK, NPWP, SIM) sebelum dikirim ke pihak lain.

> Tagline: "Kirim KTP tanpa deg-degan. Semua diproses di laptopmu, tidak ada yang diunggah."

## 1. Tujuan dan batasan

- Melindungi dokumen **milik sendiri** (anti penyalahgunaan: pinjol, KYC palsu, dll).
- Bukan alat pengekstrak data orang lain. Tulis ini jelas di README.
- Tidak ada koneksi internet saat berjalan. Tanpa telemetri.
- **Jangan pernah** commit KTP asli. Semua contoh/tes memakai dokumen sintetis buatan sendiri (nama fiktif, NIK acak yang tidak valid di dunia nyata).

## 2. Fitur MVP (v0.1)

1. Buka gambar (JPG/PNG/WEBP) lewat drag-and-drop atau tombol.
2. OCR bahasa Indonesia, lalu deteksi kolom: NIK, Nama, TTL, Alamat, RT/RW, Kel/Desa, Kecamatan, dll.
3. Validasi NIK (16 digit):
   - 2 digit provinsi, 2 digit kabupaten/kota, 2 digit kecamatan.
   - 6 digit tanggal lahir DDMMYY (perempuan: hari + 40).
   - 4 digit nomor urut.
   Dipakai untuk memastikan angka yang ditemukan memang NIK, dan memperbaiki salah baca OCR (O jadi 0, I jadi 1).
4. Panel pratinjau dengan kotak sensor yang bisa dicentang/digeser/digambar manual.
5. Mode sensor per kotak: hitam solid, blur kuat, pixelate. Default: hitam solid (blur lemah bisa dibalik).
6. Watermark diagonal berulang: "Untuk keperluan: <tujuan> - <tanggal>" (isi bebas).
7. Hapus metadata (EXIF, GPS, info kamera) saat ekspor.
8. Ekspor ke PNG/JPG. Output **diratakan** (flatten), bukan layer.
9. **Verifikasi pasca-sensor**: jalankan OCR lagi pada hasil; jika masih ada NIK/teks sensitif terbaca, tampilkan peringatan merah.
10. Preset: "Kirim untuk KYC fintech" (sensor sebagian + watermark), "Maksimal" (sensor semua kecuali jenis dokumen), "Kustom".

## 3. Fitur lanjutan (v0.2+)

- PDF (PyMuPDF): render halaman jadi gambar, sensor, simpan ulang sebagai PDF tanpa layer teks asli.
- Batch: proses satu folder sekaligus.
- Deteksi wajah/foto di KTP (OpenCV/YuNet) untuk opsi sensor foto.
- Dukungan KK, NPWP, SIM, paspor (template kolom per jenis).
- CLI: `safektp input.jpg --preset kyc --watermark "Bank X 19-12-2026"`.
- Pemindai teks bebas (regex) untuk nomor HP, email, nomor rekening di screenshot chat.
- Bahasa UI: Indonesia, English.
- Rilis `.exe` Windows lewat PyInstaller dan GitHub Releases.

## 4. Tech stack

| Bagian | Pilihan | Catatan |
|---|---|---|
| Bahasa | Python 3.11+ | |
| GUI | PySide6 | Alternatif: customtkinter kalau ingin lebih ringan |
| OCR | RapidOCR (ONNX) atau EasyOCR; Tesseract `ind` sebagai cadangan | Pilih setelah benchmark kecil di sampel sintetis |
| Gambar | OpenCV, Pillow, NumPy | Preprocessing: grayscale, threshold, deskew |
| PDF | PyMuPDF | v0.2 |
| Tes | pytest, pytest-qt | |
| Kualitas | ruff, mypy (longgar), pre-commit | |
| Paket | `pyproject.toml`, PyInstaller | |
| CI | GitHub Actions: lint, tes, build rilis | |

## 5. Struktur repo

```
safektp/
  pyproject.toml
  README.md
  LICENSE            (MIT)
  PRIVACY.md         (tidak ada jaringan, tidak ada telemetri)
  docs/
    architecture.md
    screenshots/
  src/safektp/
    __init__.py
    app.py           (entry GUI)
    cli.py           (entry CLI)
    ocr/
      engine.py      (abstraksi OCR, bisa ganti engine)
      preprocess.py
    detect/
      nik.py         (validasi + koreksi NIK)
      fields.py      (pemetaan label -> kotak nilai)
      patterns.py    (regex HP, email, rekening)
    redact/
      boxes.py       (model data kotak sensor)
      render.py      (hitam/blur/pixelate, flatten)
      watermark.py
      metadata.py    (strip EXIF)
      verify.py      (OCR ulang hasil)
    ui/
      main_window.py
      canvas.py      (pratinjau + edit kotak)
      presets.py
  tests/
    fixtures/        (KTP SINTETIS saja)
    test_nik.py
    test_redact.py
    test_verify.py
  tools/
    make_synthetic_ktp.py  (generator dokumen contoh fiktif)
```

## 6. Urutan pengerjaan

1. **Setup**: repo, pyproject, ruff, pytest, CI dasar.
2. **tools/make_synthetic_ktp.py**: buat KTP fiktif dengan Pillow (nama contoh, NIK acak valid secara format, tanpa foto asli). Ini dasar semua tes.
3. **detect/nik.py** + tes: parse, validasi, koreksi O/0 dan I/1/l.
4. **ocr/engine.py**: bungkus OCR, kembalikan teks + kotak + confidence. Benchmark 2 engine di sampel sintetis, catat hasilnya di docs.
5. **detect/fields.py**: cari label ("NIK", "Nama", "Alamat") lalu ambil kotak nilai di sebelahnya.
6. **redact/**: render sensor, watermark, strip EXIF, flatten.
7. **verify.py**: OCR ulang, cek NIK tidak terbaca.
8. **CLI** dulu (cepat diuji), lalu **GUI PySide6**.
9. Preset, pengaturan, ikon, drag-and-drop.
10. PyInstaller + GitHub Release + README bergambar.
11. v0.2: PDF, batch, wajah.

## 7. Rencana tes

- Unit: validasi NIK (valid, tanggal lahir salah, panjang salah, perempuan +40).
- Integrasi: KTP sintetis -> sensor -> OCR ulang tidak menemukan NIK.
- Properti: metadata EXIF hilang di output.
- Regresi: gambar miring, gelap, blur ringan, resolusi rendah.
- Metrik yang ditulis di README: recall deteksi NIK pada set sintetis (target >= 95%) dan tingkat "lolos sensor" (target 0%).

## 8. Kerangka README (penting untuk portofolio)

1. Judul + GIF demo 10 detik (sebelum/sesudah).
2. Masalah: kenapa foto KTP berbahaya, dan kenapa alat web/online berisiko.
3. Fitur + alasan 100% offline.
4. Instalasi (unduh `.exe` atau `pip install`).
5. Cara pakai (GUI dan CLI).
6. Cara kerja singkat (diagram OCR -> validasi NIK -> sensor -> verifikasi).
7. Batasan jujur: OCR bisa salah, **selalu cek pratinjau sebelum kirim**.
8. Privasi dan keamanan, lisensi, kontribusi, roadmap.

## 9. Ide pamer di Instagram

- Reel 15 detik: foto KTP sintetis, seret ke aplikasi, kotak sensor muncul otomatis, watermark masuk, "Aman!".
- Carousel: "3 cara KTP-mu disalahgunakan" lalu demo aplikasinya.
- Screenshot terminal CLI dengan tabel hasil tes dan verifikasi.
- Cerita proses: dari OCR salah baca sampai akurasi naik (angka sebelum/sesudah).

## 10. Risiko dan mitigasi

| Risiko | Mitigasi |
|---|---|
| OCR salah baca pada foto buruk | Selalu tampilkan pratinjau editable + verifikasi ulang + peringatan |
| Sensor tipis bisa dipulihkan | Default hitam solid, flatten, jangan simpan gambar asli di output |
| Repo bocor data asli | `.gitignore` untuk folder pribadi, hanya fixtures sintetis, pre-commit pengecek |
| Dianggap alat ekstraksi data | Posisi dan README jelas: pelindung dokumen sendiri |
| Ukuran `.exe` besar karena OCR | Pakai RapidOCR/ONNX, jelaskan ukuran di rilis |

## 11. Prompt awal untuk Claude Code

```
Bangun proyek Python "SafeKTP" sesuai SPEC-SafeKTP.md di folder ini.
Mulai dari langkah 1-4 pada bagian "Urutan pengerjaan": setup repo (pyproject,
ruff, pytest, CI), generator KTP sintetis, modul validasi NIK dengan tes,
lalu abstraksi OCR dan benchmark kecil dua engine.
Aturan: jangan pernah memakai atau membuat data KTP asli, semua contoh fiktif.
Kerjakan bertahap, jalankan tes setiap selesai satu modul, dan berhenti
setelah langkah 4 untuk kutinjau.
```
