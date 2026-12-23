# Arsitektur SafeKTP

Semua langkah berjalan lokal di satu proses. Tidak ada modul jaringan.

```mermaid
flowchart LR
    A[Gambar JPG/PNG/WEBP] --> B[metadata.load_image<br/>orientasi EXIF + buang metadata]
    B --> C[ocr.engine<br/>RapidOCR / EasyOCR / Tesseract]
    C --> T[doctypes.detect_doctype<br/>KTP / SIM / NPWP / KK]
    T --> D[detect.fields + doc_*<br/>label, baris bernomor, tabel KK]
    B --> P[detect.photo<br/>wajah YuNet / tata letak]
    P --> F
    D --> E[detect.nik<br/>validasi + koreksi O/0, I/1]
    D --> F[redact.boxes<br/>RedactPlan sesuai preset]
    F --> G[Pengguna mengedit kotak<br/>GUI / --plan JSON]
    G --> H[redact.render<br/>hitam / blur / pixelate]
    H --> I[redact.watermark]
    H --> J[redact.verify<br/>OCR ulang sebelum watermark]
    I --> J
    J -->|aman| K[metadata.save_clean<br/>PNG/JPG tanpa metadata]
    J -->|nomor/wajah terbaca| L[Peringatan merah<br/>output ditahan]
```

## Modul

| Modul | Tugas |
|---|---|
| `ocr/engine.py` | Antarmuka `OcrEngine.recognize()` -> `OcrResult` (teks, kotak 4 titik, confidence). Engine dimuat malas; EasyOCR tidak pernah mengunduh model tanpa izin. |
| `detect/nik.py` | Struktur NIK 16 digit, tanggal lahir (perempuan +40), koreksi salah baca OCR, `find_niks` di teks bebas. |
| `doctypes.py` | Registri jenis dokumen: label per dokumen, kata kunci deteksi otomatis, nomor identitas utama, aturan tambahan. |
| `detect/fields.py` | Perkirakan kemiringan dari kotak OCR, cocokkan label secara fuzzy, ambil kotak di kanan label pada baris yang sama (atau di bawahnya untuk label tertentu), jalankan aturan khusus dokumen. NIK tanpa label tetap dilaporkan. |
| `doc_sim.py` | SIM: nilai bernomor 1-6, alamat beberapa baris, nomor SIM 12-14 digit. |
| `doc_npwp.py` | NPWP: nomor 15/16 digit, nama & alamat tanpa label dari urutan baris, KPP. |
| `doc_kk.py` | KK: No. KK, judul kolom tabel -> sel per kolom, pita selebar kolom untuk sel yang tak terbaca, perkiraan area tabel bila judulnya tidak lengkap. |
| `detect/photo.py` | Wajah dengan YuNet (`models/`), diperluas ke area pas foto; cadangan perkiraan tata letak KTP. |
| `redact/boxes.py` | `RedactBox` (poligon, mode, aktif) dan `RedactPlan` (bisa disimpan JSON). Padding relatif tinggi teks. |
| `redact/render.py` | Menerapkan sensor pada salinan gambar; blur/pixelate dibuat kuat berdasarkan tinggi teks. |
| `redact/watermark.py` | Teks diagonal berulang. |
| `redact/metadata.py` | Muat dengan orientasi EXIF, simpan tanpa EXIF/GPS/ICC/teks PNG. |
| `redact/verify.py` | Cari NIK utuh, potongan >= 6 digit NIK/No. SIM/NPWP/No. KK, atau nilai kolom yang masih terbaca di lokasinya. Wajah yang masih terdeteksi juga bocor kritis. |
| `pipeline.py` | `analyze` -> `build_plan` -> `render` -> `verify`, dipakai CLI dan GUI. |
| `presets.py` | `kyc`, `maksimal`, `kustom`. |
| `cli.py`, `app.py`, `ui/` | Antarmuka CLI dan GUI PySide6. |

## Keputusan desain

- **Default hitam solid**: blur lemah bisa dibalik; blur/pixelate di SafeKTP mengecilkan area
  ke beberapa piksel dulu sehingga informasinya hilang.
- **Verifikasi sebelum watermark**: watermark bisa membuat OCR melewatkan sisa teks, sehingga
  hasil tampak aman padahal tidak. Verifikasi dilakukan pada gambar sebelum dan sesudah watermark.
- **Kolom wajib tetap diperiksa**: jika pengguna menghapus kotak NIK pada preset yang
  mewajibkan NIK disensor, verifikasi tetap memeriksa NIK.
- **Tabel KK ditutup per kolom**: sel tabel kecil paling sering terlewat OCR, jadi selain kotak
  per sel ada pita selebar kolom tanpa padding (supaya kolom tetangga yang boleh terlihat tidak
  ikut tertutup). Jika salah satu judul kolom wajib tidak dikenali, letak kolom tidak bisa
  dipercaya, jadi seluruh area di bawah kop ditutup (`tabel_anggota`) dan pengguna diperingatkan.
- **Data uji sintetis**: NIK/No. KK fiktif berkode provinsi `99`, nomor SIM/NPWP diawali `99`,
  pas foto berupa wajah kartun gambaran kode; semua gambar diblokir dari git kecuali
  `docs/screenshots/` (juga sintetis).
