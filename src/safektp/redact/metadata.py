"""Muat gambar dengan aman dan simpan tanpa metadata (EXIF, GPS, info kamera, teks PNG, ICC).

``load_image`` menerapkan orientasi EXIF dulu (supaya foto HP tidak terbalik), lalu membuang
semua metadata. ``save_clean`` menulis piksel ke berkas baru tanpa metadata apa pun.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}


def strip_metadata(image: Image.Image) -> Image.Image:
    """Salin piksel ke gambar baru: tidak membawa ``info``, EXIF, ICC, atau chunk teks."""
    rgb = image.convert("RGB")
    clean = Image.new("RGB", rgb.size)
    clean.paste(rgb)
    return clean


def load_image(path: str | Path) -> Image.Image:
    """Buka JPG/PNG/WEBP, terapkan orientasi EXIF, kembalikan RGB tanpa metadata."""
    with Image.open(path) as im:
        im.load()
        upright = ImageOps.exif_transpose(im)
        return strip_metadata(upright)


def save_clean(image: Image.Image, path: str | Path, quality: int = 92) -> Path:
    """Simpan sebagai PNG/JPG tanpa metadata. Format ditentukan dari ekstensi."""
    path = Path(path)
    fmt = FORMATS.get(path.suffix.lower())
    if fmt is None:
        raise ValueError(f"format output tidak didukung: {path.suffix} (pakai .png/.jpg)")
    clean = strip_metadata(image)
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "JPEG":
        clean.save(path, fmt, quality=quality, optimize=True, exif=b"", icc_profile=None)
    else:
        clean.save(path, fmt, optimize=True)
    return path
