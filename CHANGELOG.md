# Changelog

## v0.1.0 (belum dirilis)

Rilis MVP pertama. Semua berjalan 100% offline di Windows.

**Unduh:** `SafeKTP-v0.1.0-windows-x64.zip`, ekstrak, jalankan `SafeKTP.exe` (GUI) atau
`safektp-cli.exe` (CLI). Ukuran sekitar 110 MB terkompresi karena model OCR ikut dibundel
(tidak perlu internet). Cocokkan checksum dengan file `.sha256`.

### Fitur
- OCR lokal (RapidOCR/ONNX) dan deteksi kolom KTP: NIK, nama, TTL, alamat, RT/RW, dll.
- Validasi NIK (kode wilayah, tanggal lahir, perempuan +40) dan koreksi salah baca O/0, I/1.
- Sensor per kotak: hitam solid (default), blur kuat, pixelate. Hasil diratakan.
- Watermark diagonal "Untuk keperluan: <tujuan> - <tanggal>" dengan kepekatan bisa diatur.
- Metadata (EXIF, GPS, info kamera) dibuang saat ekspor.
- Verifikasi pasca-sensor: OCR ulang; jika NIK masih terbaca, muncul peringatan merah.
- Preset: Kirim untuk KYC fintech, Maksimal, Kustom.
- GUI: pratinjau, kotak bisa dicentang/digeser/digambar manual, drag-and-drop.
- CLI: `safektp-cli ktp.jpg --preset kyc --watermark "Bank X"`.

### Batasan
- OCR bisa salah. Selalu periksa pratinjau sebelum mengirim.
- Foto wajah belum disensor otomatis (v0.2).
- Hanya KTP; KK, NPWP, SIM menyusul.
