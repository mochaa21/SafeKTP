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

Engine OCR opsional: `pip install -e ".[rapidocr]"` atau `".[tesseract]"`.

Lihat [PRIVACY.md](PRIVACY.md) dan [SPEC-SafeKTP.md](SPEC-SafeKTP.md).

## Lisensi

MIT
