# Privasi

SafeKTP dirancang untuk berjalan **100% offline**.

- Tidak ada koneksi jaringan saat aplikasi berjalan. Tidak ada unggahan, tidak ada API eksternal.
- Tidak ada telemetri, analitik, atau laporan crash otomatis.
- Model OCR dipasang bersama paket (atau oleh pengguna) dan dijalankan lokal.
- Gambar asli tidak pernah disalin ke folder output; hasil ekspor adalah gambar baru yang sudah
  diratakan (flatten) dan dibersihkan dari metadata.

Repositori ini **tidak** berisi dokumen identitas asli. Semua contoh dan tes memakai dokumen
sintetis yang dibuat oleh `tools/make_synthetic_ktp.py` dengan nama fiktif dan NIK berkode
provinsi `99` (tidak dipakai provinsi mana pun), sehingga tidak mungkin cocok dengan NIK nyata.
