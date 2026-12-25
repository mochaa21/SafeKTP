# Changelog

## v0.2.1 (belum dirilis)

Perbaikan keamanan untuk foto KK yang buram, proses lebih cepat, dan undo/redo.

### Baru
- **Undo/redo** di GUI (tombol, `Ctrl+Z`, `Ctrl+Y`) untuk menambah, menghapus, menggeser, dan
  mencentang kotak, serta mengganti preset dan mode sensor.

### Diperbaiki
- **KK**: jika judul kolom tabel tidak terbaca lengkap, NIK dan data anggota keluarga bisa lolos
  tanpa sensor. Sekarang seluruh area tabel ditutup sebagai perkiraan, di semua preset yang
  menyensor kolom tabel. Pada 10 KK sintetis berkualitas terburuk, yang nomornya tidak tertutup
  turun dari 10 menjadi 0.
- **KK**: peringatan "NIK tidak terdeteksi" tidak lagi hilang hanya karena satu NIK anggota
  kebetulan terbaca.

### Lebih cepat
- Foto HP 12 MP: dari buka sampai terverifikasi sekitar 27 detik menjadi 8-9 detik (diukur pada
  satu laptop dengan KTP dan KK sintetis).
- Watermark tidak lagi memutar kanvas raksasa: 13,5 detik menjadi 0,6 detik pada 10 MP. Jendela
  tidak lagi membeku selama itu saat pratinjau dan ekspor.
- Letak teks dicari pada gambar yang diperkecil ke 2560 px; teksnya tetap dibaca dari resolusi
  penuh.
- Model OCR dimuat di latar belakang saat aplikasi dibuka.

### Lainnya
- Evaluasi kini juga memeriksa piksel pada kartu miring, dan menghitung nomor yang lolos tanpa
  peringatan. Evaluasi berjalan paralel (`--jobs`).

## v0.2.0 (2026-12-20)

Sensor foto wajah otomatis dan tiga jenis dokumen baru. Tetap 100% offline.

**Unduh:** `SafeKTP-v0.2.0-windows-x64.zip`, ekstrak, jalankan `SafeKTP.exe` (GUI) atau
`safektp-cli.exe` (CLI). Cocokkan checksum dengan file `.sha256`.

### Baru
- **Sensor foto wajah otomatis** dengan model YuNet bawaan (offline, Apache-2.0). Area foto
  diperluas ke kepala/bahu. Pada KTP ada cadangan perkiraan area foto dari tata letak kartu.
  Preset *Maksimal* menyensor foto; *KYC* membiarkannya terlihat.
- **SIM**: nomor SIM, nilai bernomor 1-6 (termasuk alamat beberapa baris), masa berlaku.
- **NPWP**: nomor 15 atau 16 digit, nama & alamat tanpa label, NIK, KPP, tanggal terdaftar.
- **KK**: No. KK, kop dua kolom, dan seluruh tabel anggota keluarga (NIK setiap anggota ikut
  disensor dan diverifikasi). Kolom tabel juga ditutup selebar kolom supaya sel yang tidak
  terbaca OCR tetap tersensor.
- **Deteksi jenis dokumen otomatis**; bisa dipilih manual (`--doc` di CLI, pilihan *Dokumen*
  di GUI tanpa OCR ulang).
- Verifikasi pasca-sensor kini juga menandai wajah yang masih terdeteksi serta potongan
  nomor SIM/NPWP/KK yang terbaca ulang sebagai kebocoran kritis.
- Peringatan jika ada nomor identitas yang tidak terdeteksi (mis. NIK anggota KK pada foto
  sangat buram), supaya kotaknya ditutup manual.

### Lainnya
- CLI meringkas kolom berulang (tabel KK) dan menyamarkan semua nomor identitas.
- Data uji: generator SIM/NPWP/KK sintetis dan pas foto berupa wajah kartun gambaran kode.

### Batasan
- Tata letak SIM/NPWP/KK dikembangkan dari dokumen sintetis yang meniru struktur umum;
  kartu asli bisa berbeda. Selalu periksa pratinjau sebelum mengirim.

## v0.1.0 (2026-12-20)

Rilis MVP pertama. Semua berjalan 100% offline di Windows.

**Unduh:** `SafeKTP-v0.1.0-windows-x64.zip`, ekstrak, jalankan `SafeKTP.exe` (GUI) atau
`safektp-cli.exe` (CLI). Ukuran sekitar 110 MB terkompresi karena model OCR ikut dibundel
(tidak perlu internet). Cocokkan checksum dengan file `.sha256`.

### Fitur
- OCR lokal (RapidOCR/ONNX) dan deteksi kolom KTP: NIK, nama, TTL, alamat, RT/RW, dll.
- Validasi NIK (kode wilayah, tanggal lahir, perempuan +40) dan koreksi salah baca O/0, I/1.
- Sensor per kotak: hitam solid (default), blur kuat, pixelate. Hasil diratakan.
- Watermark diagonal `Untuk keperluan: <tujuan> - <tanggal>` dengan kepekatan bisa diatur.
- Metadata (EXIF, GPS, info kamera) dibuang saat ekspor.
- Verifikasi pasca-sensor: OCR ulang; jika NIK masih terbaca, muncul peringatan merah.
- Preset: Kirim untuk KYC fintech, Maksimal, Kustom.
- GUI: pratinjau, kotak bisa dicentang/digeser/digambar manual, drag-and-drop.
- CLI: `safektp-cli ktp.jpg --preset kyc --watermark "Bank X"`.

### Batasan
- OCR bisa salah. Selalu periksa pratinjau sebelum mengirim.
- Foto wajah belum disensor otomatis (v0.2).
- Hanya KTP; KK, NPWP, SIM menyusul.
