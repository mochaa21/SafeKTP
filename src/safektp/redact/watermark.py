"""Watermark diagonal berulang, mis. "Untuk keperluan: KYC Bank X - 19-12-2026".

Watermark membuat salinan dokumen sulit dipakai ulang untuk keperluan lain.
"""

from __future__ import annotations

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
    base = image.convert("RGBA")
    w, h = base.size
    size = max(12, int(min(w, h) * scale * 1.6))
    font = _font(size)
    diag = int((w**2 + h**2) ** 0.5)
    layer = Image.new("RGBA", (diag * 2, diag * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    tw = draw.textlength(text + "    ", font=font)
    step_y = int(size * 3.2)
    alpha = int(255 * opacity)
    for row, y in enumerate(range(0, diag * 2, step_y)):
        offset = (row % 2) * tw / 2
        x = -offset
        while x < diag * 2:
            draw.text((x, y), text, font=font, fill=(*color, alpha))
            x += tw
    layer = layer.rotate(angle, resample=Image.Resampling.BICUBIC)
    left = (layer.width - w) // 2
    top = (layer.height - h) // 2
    layer = layer.crop((left, top, left + w, top + h))
    return Image.alpha_composite(base, layer).convert("RGB")
