# SafeKTP

> Kirim KTP tanpa deg-degan. Semua diproses di laptopmu, tidak ada yang diunggah.

![Demo SafeKTP pada KTP sintetis](docs/screenshots/demo.gif)

SafeKTP adalah aplikasi desktop **100% offline** untuk menyensor foto/scan KTP **milik sendiri**
sebelum dikirim ke pihak lain, misalnya untuk verifikasi KYC fintech, sewa kos, atau
pendaftaran. Semua gambar di repo ini adalah **KTP sintetis** dengan data fiktif.

## Masalah

Foto KTP yang beredar di chat dan email adalah bahan utama penyalahgunaan identitas: pinjol
ilegal atas nama orang lain, akun KYC palsu, hingga penipuan. Sekali terkirim, kamu tidak
bisa menariknya kembali. Alat sensor *online* justru meminta kamu mengunggah dokumen paling
sensitif ke server orang lain.

SafeKTP membantu kamu mengirim **seperlunya saja**: tutup data yang tidak dibutuhkan penerima,
beri watermark tujuan dan tanggal supaya salinan tidak bisa dipakai ulang, dan buang metadata
foto (lokasi GPS, info kamera), semuanya tanpa koneksi internet.

![Sebelum dan sesudah](docs/screenshots/before_after.png)

## Fitur

- **OCR lokal** (RapidOCR/ONNX): kolom NIK, nama, TTL, alamat, RT/RW, kel/desa, kecamatan, dll.
  ditemukan otomatis, termasuk pada foto miring, gelap, atau buram ringan.
- **Validasi NIK**: kode wilayah, tanggal lahir (perempuan +40), nomor urut, plus koreksi salah
  baca OCR (`O`→`0`, `I`/`l`→`1`).
- **Sensor per kotak**: hitam solid (default, tidak bisa dipulihkan), blur kuat, pixelate.
  Hasil diratakan menjadi satu gambar baru.
- **Watermark** diagonal: `Untuk keperluan: <tujuan> - <tanggal>`.
- **Hapus metadata** EXIF/GPS/info kamera saat ekspor.
- **Verifikasi pasca-sensor**: hasil di-OCR ulang; jika NIK masih terbaca muncul peringatan merah
  dan file tidak disimpan kecuali kamu memaksanya.
- **Preset**: *Kirim untuk KYC fintech* (NIK, nama, TTL tetap terlihat; sisanya disensor;
  watermark wajib), *Maksimal* (semua isi disensor), *Kustom*.
- **GUI** dengan pratinjau, kotak yang bisa dicentang/digeser/digambar, drag-and-drop; dan **CLI**.

### Kenapa 100% offline?

Dokumen identitas tidak boleh meninggalkan perangkatmu hanya untuk disensor. SafeKTP tidak
punya kode jaringan, tidak ada telemetri, dan model OCR sudah ikut di dalam aplikasi. Lihat
[PRIVACY.md](PRIVACY.md).

## Instalasi

**Windows (.exe):** unduh `SafeKTP-v0.1.0-windows-x64.zip` dari halaman
[Releases](../../releases), ekstrak, lalu jalankan `SafeKTP.exe`. Ukurannya sekitar 110 MB
terkompresi karena model OCR dibundel. Cocokkan checksum dengan file `.sha256`.

**Dari source (Python 3.11+):**

```bash
git clone <repo ini> && cd SafeKTP
python -m venv .venv
.venv/Scripts/activate          # Linux/macOS: source .venv/bin/activate
pip install -e ".[gui]"
```

## Cara pakai

### GUI

```bash
safektp-gui                     # atau: python -m safektp.app ktp.jpg
```

![Tampilan GUI](docs/screenshots/gui.png)

1. **Buka** atau seret foto KTP ke jendela. OCR berjalan lokal dan kotak sensor muncul sesuai preset.
2. Centang/hapus centang kolom di panel kanan, geser kotak dengan mouse, atau seret di area
   kosong gambar untuk menggambar kotak baru. `Del` menghapus kotak terpilih.
3. Isi **Tujuan** watermark dan atur kepekatannya.
4. **Pratinjau hasil** menampilkan gambar persis seperti yang akan diekspor.
5. **Ekspor**: hasil di-OCR ulang sebelum disimpan.

### CLI

Dari source perintahnya `safektp`; di paket Windows namanya `safektp-cli.exe`.

```bash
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

Kode keluar `2` berarti NIK masih terbaca setelah sensor dan output tidak ditulis (pakai
`--force` untuk tetap menulis). Nilai kolom di terminal disamarkan (`99**********0001`)
supaya aman untuk screenshot.

## Cara kerja

```mermaid
flowchart LR
    A[Foto KTP] --> B[OCR lokal]
    B --> C[Deteksi kolom + validasi NIK]
    C --> D[Kotak sensor sesuai preset]
    D --> E[Sensor + watermark]
    E --> F{OCR ulang:<br/>NIK terbaca?}
    F -->|tidak| G[Simpan tanpa metadata]
    F -->|ya| H[Peringatan merah]
```

Detail modul: [docs/architecture.md](docs/architecture.md).

### Hasil pada set sintetis

| Metrik | Hasil | Target |
|---|---|---|
| Recall deteksi NIK | **100%** | >= 95% |
| Lolos sensor (NIK terbaca ulang setelah sensor) | **0%** | 0% |

Diukur pada 105 gambar KTP sintetis (bersih, miring, gelap, blur, resolusi rendah, noise, dan
gabungan berat). Detail: [docs/evaluation.md](docs/evaluation.md). Perbandingan engine OCR:
[docs/benchmark-ocr.md](docs/benchmark-ocr.md).

## Batasan jujur

- **OCR bisa salah atau melewatkan teks. Selalu periksa pratinjau sebelum mengirim.**
- Angka di atas diukur pada KTP sintetis yang lebih bersih daripada foto asli (tanpa hologram,
  pantulan, lipatan). Anggap sebagai batas atas.
- Watermark sengaja melintasi seluruh kartu. Manusia tetap bisa membacanya, tetapi sistem OCR
  otomatis milik penerima bisa gagal membaca NIK yang dibiarkan terlihat. Jika penerima memakai
  OCR, turunkan kepekatannya (slider di GUI, atau `--watermark-opacity 0.2`).
- Foto wajah belum disensor otomatis (v0.2). Gambar kotak manual jika perlu.
- Saat ini hanya KTP; KK, NPWP, SIM menyusul.

## Bukan alat ekstraksi data

SafeKTP dibuat untuk **melindungi dokumen milikmu sendiri**. SafeKTP **bukan** alat untuk
mengambil atau mengumpulkan data identitas orang lain. Jangan gunakan pada dokumen yang bukan
milikmu atau tanpa izin pemiliknya.

## Privasi dan keamanan

- Tidak ada jaringan, tidak ada telemetri ([PRIVACY.md](PRIVACY.md)).
- Gambar asli tidak pernah ditimpa atau disalin ke output.
- Repo ini tidak berisi dokumen asli: semua gambar/PDF diblokir oleh `.gitignore`, pre-commit,
  dan CI, kecuali gambar sintetis di `docs/screenshots/`. Data uji memakai NIK berkode provinsi
  `99` yang tidak dipakai provinsi mana pun.

## Kontribusi

```bash
pip install -e ".[dev,test-gui,rapidocr]"
pre-commit install
pytest                          # tes OCR otomatis dilewati jika engine tidak terpasang
ruff check . && ruff format --check .
```

Alat bantu (semuanya memakai data sintetis):

```bash
python tools/make_synthetic_ktp.py --count 20 --augment --out tests/fixtures/generated
python tools/benchmark_ocr.py --engines rapidocr easyocr --count 10
python tools/eval_pipeline.py --count 15
python tools/make_readme_assets.py
```

Membangun `.exe` Windows:

```bash
pip install pyinstaller
python tools/make_icon.py build/safektp.ico
pyinstaller packaging/safektp.spec --noconfirm
```

Rilis: push tag `vX.Y.Z` (harus sama dengan `__version__`). GitHub Actions membangun `.exe`,
mengujinya pada KTP sintetis, dan membuat **draft** release untuk ditinjau.

**Jangan pernah** melampirkan foto KTP asli di issue atau pull request.

## Roadmap

- v0.2: PDF (PyMuPDF), batch satu folder, deteksi & sensor foto wajah.
- Dukungan KK, NPWP, SIM, paspor.
- Pemindai teks bebas (nomor HP, email, rekening) untuk screenshot chat.
- Bahasa UI Inggris.

## Lisensi

[MIT](LICENSE)
