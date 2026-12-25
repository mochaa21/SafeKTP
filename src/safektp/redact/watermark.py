"""Watermark diagonal berulang, mis. "Untuk keperluan: KYC Bank X - 19-12-2026".

Watermark membuat salinan dokumen sulit dipakai ulang untuk keperluan lain.
"""

from __future__ import annotations

import math
from datetime import date

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = ["arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]


def watermark_text(purpose: str, when: date | None = None) -> str:
    when = when or date.today()
    return f"Untuk keperluan: {purpose.strip()} - {when:%d-%m-%Y}"


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def apply_watermark(
    image: Image.Image,
    text: str,
    *,
    angle: float = 30.0,
    opacity: float = 0.35,
    color: tuple[int, int, int] = (200, 30, 30),
    scale: float = 0.035,
) -> Image.Image:
    """Tempel teks diagonal berulang di seluruh gambar. Mengembalikan gambar RGB baru."""
    base = image.convert("RGB")
    w, h = base.size
    size = max(12, int(min(w, h) * scale * 1.6))
    font = _font(size)
    # Teks digambar tegak di kanvas yang pas menampung gambar setelah diputar, sebagai topeng
    # satu kanal; hanya area seukuran gambar yang dihitung saat diputar.
    rad = math.radians(angle)
    c, s = math.cos(rad), math.sin(rad)
    lw = math.ceil(w * abs(c) + h * abs(s)) + 2
    lh = math.ceil(w * abs(s) + h * abs(c)) + 2
    layer = Image.new("L", (lw, lh), 0)
    draw = ImageDraw.Draw(layer)
    tw = draw.textlength(text + "    ", font=font)
    step_y = int(size * 3.2)
    alpha = int(255 * opacity)
    for row, y in enumerate(range(0, lh, step_y)):
        x = -(row % 2) * tw / 2
        while x < lw:
            draw.text((x, y), text, font=font, fill=alpha)
            x += tw
    # titik keluaran (x, y) -> titik kanvas, berputar terhadap pusat (berlawanan jarum jam)
    cx, cy = w / 2, h / 2
    matrix = (c, -s, lw / 2 - c * cx + s * cy, s, c, lh / 2 - s * cx - c * cy)
    mask = layer.transform(
        (w, h), Image.Transform.AFFINE, matrix, resample=Image.Resampling.BILINEAR
    )
    base.paste(color, (0, 0, w, h), mask)
    return base
