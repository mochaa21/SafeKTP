"""Render sensor ke gambar: hitam solid, blur kuat, atau pixelate. Hasil selalu diratakan.

Prinsip keamanan:
- Selalu bekerja pada salinan; gambar asli tidak diubah dan tidak ikut di output.
- Blur dan pixelate dibuat *kuat* (berdasarkan tinggi teks) karena blur lemah bisa dibalik.
  Blur dilakukan dengan mengecilkan area ke beberapa piksel dulu sehingga informasinya hilang,
  baru diperhalus.
- Output RGB tanpa alpha dan tanpa layer.
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from safektp.redact.boxes import Mode, RedactBox


def _mask(area: tuple[int, int, int, int], box: RedactBox) -> Image.Image:
    """Topeng poligon kotak, hanya seluas ``area`` (bukan seluruh gambar)."""
    x0, y0, x1, y1 = area
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).polygon([(x - x0, y - y0) for x, y in box.quad], fill=255)
    return mask


def _clip(bbox: tuple[int, int, int, int], size: tuple[int, int]) -> tuple[int, int, int, int]:
    w, h = size
    x0, y0, x1, y1 = bbox
    return max(0, x0), max(0, y0), min(w, x1), min(h, y1)


def _pixelate(region: Image.Image, block: int) -> Image.Image:
    w, h = region.size
    small = region.resize((max(1, w // block), max(1, h // block)), Image.Resampling.BOX)
    return small.resize((w, h), Image.Resampling.NEAREST)


def _strong_blur(region: Image.Image, text_h: float) -> Image.Image:
    w, h = region.size
    block = max(6, int(text_h * 0.8))
    small = region.resize((max(1, w // block), max(1, h // block)), Image.Resampling.BOX)
    smooth = small.resize((w, h), Image.Resampling.BICUBIC)
    return smooth.filter(ImageFilter.GaussianBlur(radius=max(4.0, text_h / 2)))


def apply_redactions(image: Image.Image, boxes: list[RedactBox]) -> Image.Image:
    """Kembalikan gambar BARU (RGB) dengan semua kotak aktif disensor."""
    out = image.convert("RGB").copy()
    for box in boxes:
        if not box.enabled:
            continue
        x0, y0, x1, y1 = _clip(box.bbox, out.size)
        if x1 <= x0 or y1 <= y0:
            continue
        mask = _mask((x0, y0, x1, y1), box)
        if box.mode == Mode.BLACK:
            fill = Image.new("RGB", (x1 - x0, y1 - y0), (0, 0, 0))
        else:
            region = out.crop((x0, y0, x1, y1))
            text_h = max(box.height, 8.0)
            if box.mode == Mode.PIXELATE:
                fill = _pixelate(region, max(8, int(text_h / 2)))
            else:
                fill = _strong_blur(region, text_h)
        out.paste(fill, (x0, y0), mask)
    return out
