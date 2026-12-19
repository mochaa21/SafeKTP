# SafeKTP

> Kirim KTP tanpa deg-degan. Semua diproses di laptopmu, tidak ada yang diunggah.

SafeKTP adalah aplikasi desktop Python **100% offline** untuk menyensor foto/scan dokumen
identitas Indonesia (KTP, KK, NPWP, SIM) **milik sendiri** sebelum dikirim ke pihak lain,
misalnya untuk KYC fintech.

> **Status:** tahap awal pengembangan (v0.0.x). Belum ada GUI/CLI yang bisa dipakai.

## Bukan alat ekstraksi data

SafeKTP dibuat untuk **melindungi dokumen milikmu sendiri** dari penyalahgunaan (pinjol ilegal,
KYC palsu, dsb). SafeKTP **bukan** alat untuk mengambil atau mengumpulkan data identitas orang
lain. Jangan gunakan untuk dokumen yang bukan milikmu atau tanpa izin pemiliknya.

## Data sintetis saja

Repo ini tidak pernah berisi dokumen asli. Semua tes memakai KTP fiktif dari
`tools/make_synthetic_ktp.py`: nama karangan dan NIK berkode provinsi `99` (tidak dipakai
provinsi mana pun). Semua file gambar/PDF diblokir oleh `.gitignore`, pre-commit, dan CI.

## Pengembangan

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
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
