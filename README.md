# SafeKTP

> Kirim KTP tanpa deg-degan. Semua diproses di laptopmu, tidak ada yang diunggah.

SafeKTP adalah aplikasi desktop Python **100% offline** untuk menyensor foto/scan dokumen
identitas Indonesia (KTP, KK, NPWP, SIM) **milik sendiri** sebelum dikirim ke pihak lain,
misalnya untuk KYC fintech.

> **Status:** tahap awal pengembangan (v0.0.x). CLI dan GUI sudah bisa dipakai dari source.

## Bukan alat ekstraksi data

SafeKTP dibuat untuk **melindungi dokumen milikmu sendiri** dari penyalahgunaan (pinjol ilegal,
KYC palsu, dsb). SafeKTP **bukan** alat untuk mengambil atau mengumpulkan data identitas orang
lain. Jangan gunakan untuk dokumen yang bukan milikmu atau tanpa izin pemiliknya.

## Cara pakai (CLI)

```bash
pip install -e ".[rapidocr]"

# Preset KYC: NIK, nama, TTL tetap terlihat; alamat dll disensor; watermark wajib
safektp ktp.jpg --watermark "Bank X"

# Sensor semuanya kecuali label kolom
safektp ktp.jpg --preset maksimal -o ktp_aman.png

# Pilih kolom sendiri dan mode sensor
safektp ktp.jpg --preset kustom --fields nik,alamat,rt_rw --mode pixelate

# Simpan kotak sensor ke JSON, edit manual, lalu pakai lagi
safektp ktp.jpg --save-plan kotak.json
safektp ktp.jpg --plan kotak.json
```

Setiap hasil di-OCR ulang. Jika NIK masih terbaca, output **tidak ditulis** (kode keluar 2)
kecuali memakai `--force`. Metadata (EXIF, GPS, info kamera) selalu dibuang. Nilai kolom di
terminal disamarkan (`99**********0001`) supaya aman untuk screenshot.

Mode sensor: `black` (default, tidak bisa dipulihkan), `pixelate`, `blur` (dibuat kuat).

## Cara pakai (GUI)

```bash
pip install -e ".[gui]"
safektp-gui            # atau: python -m safektp.app ktp.jpg
```

1. **Buka gambar**: OCR berjalan lokal, kotak sensor muncul otomatis sesuai preset.
2. Centang/hapus centang kolom di panel kanan, geser kotak dengan mouse, atau seret di area
   kosong gambar untuk menggambar kotak baru. `Del` menghapus kotak terpilih.
3. **Pratinjau hasil** menampilkan gambar persis seperti yang akan diekspor.
4. **Ekspor**: hasil di-OCR ulang. Jika NIK masih terbaca, muncul peringatan merah dan file
   tidak disimpan kecuali kamu memilih "Tetap simpan".

## Batasan jujur

- OCR bisa salah atau melewatkan teks. **Selalu periksa hasilnya sebelum dikirim.**
- Watermark sengaja melintasi seluruh kartu. Manusia tetap bisa membacanya, tetapi sistem OCR
  otomatis milik penerima bisa gagal membaca NIK yang dibiarkan terlihat. Jika penerima memakai
  OCR, turunkan kepekatannya: `--watermark-opacity 0.2`.
- Foto wajah belum disensor otomatis (direncanakan di v0.2).

## Data sintetis saja

Repo ini tidak pernah berisi dokumen asli. Semua tes memakai KTP fiktif dari
`tools/make_synthetic_ktp.py`: nama karangan dan NIK berkode provinsi `99` (tidak dipakai
provinsi mana pun). Semua file gambar/PDF diblokir oleh `.gitignore`, pre-commit, dan CI.

## Pengembangan

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev,test-gui]"   # test-gui opsional: tes GUI (PySide6 + pytest-qt)
pytest
ruff check . && ruff format --check .
```

### Data sintetis

```bash
python tools/make_synthetic_ktp.py --count 20 --augment --out tests/fixtures/generated
```

### Engine OCR

Engine dipasang terpisah supaya instalasi inti ringan:

```bash
pip install -e ".[rapidocr]"     # RapidOCR (ONNX), default
pip install -e ".[easyocr]"      # EasyOCR (PyTorch, besar)
pip install -e ".[tesseract]"    # butuh program tesseract + data bahasa `ind`
```

```python
from safektp.ocr.engine import get_engine

result = get_engine("rapidocr").recognize("ktp_sintetis_0000.png")
for box in result.boxes:
    print(box.text, box.confidence, box.bbox)
```

EasyOCR tidak pernah mengunduh model diam-diam. Untuk setup dev pertama kali:
`get_engine("easyocr", allow_download=True)`.

### Benchmark OCR

```bash
python tools/benchmark_ocr.py --engines rapidocr easyocr --count 10
```

Hasil terakhir: [docs/benchmark-ocr.md](docs/benchmark-ocr.md).

Lihat [PRIVACY.md](PRIVACY.md) dan [SPEC-SafeKTP.md](SPEC-SafeKTP.md).

## Lisensi

MIT
