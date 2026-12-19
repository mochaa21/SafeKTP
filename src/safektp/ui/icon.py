"""Ikon SafeKTP digambar lewat kode (tanpa file gambar di repo).

Perisai biru dengan kartu identitas dan tanda centang. Dipakai untuk jendela (QIcon) dan untuk
membuat ``.ico`` saat build PyInstaller (``tools/make_icon.py``).
"""

from __future__ import annotations

from PIL import Image, ImageDraw

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def make_icon_image(size: int = 256) -> Image.Image:
    s = 4  # supersampling supaya tepi halus
    n = size * s
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def p(x: float, y: float) -> tuple[float, float]:
        return (x * n, y * n)

    shield = [p(0.5, 0.04), p(0.9, 0.18), p(0.86, 0.58), p(0.5, 0.96), p(0.14, 0.58), p(0.1, 0.18)]
    d.polygon(shield, fill=(21, 101, 192, 255))
    inner = [p(0.5, 0.11), p(0.83, 0.23), p(0.8, 0.56), p(0.5, 0.88), p(0.2, 0.56), p(0.17, 0.23)]
    d.polygon(inner, fill=(66, 165, 245, 255))
    # kartu
    d.rounded_rectangle([*p(0.25, 0.3), *p(0.75, 0.62)], radius=0.04 * n, fill=(250, 250, 250, 255))
    d.rectangle([*p(0.3, 0.38), *p(0.44, 0.55)], fill=(150, 160, 175, 255))  # foto
    for i, w in enumerate((0.26, 0.2, 0.24)):
        y = 0.39 + i * 0.07
        d.rectangle([*p(0.48, y), *p(0.48 + w * 0.95, y + 0.035)], fill=(20, 20, 20, 255))  # sensor
    # centang
    d.line(
        [p(0.36, 0.72), p(0.46, 0.81), p(0.66, 0.66)],
        fill=(255, 255, 255, 255),
        width=int(0.06 * n),
        joint="curve",
    )
    return img.resize((size, size), Image.Resampling.LANCZOS)


def save_ico(path: str) -> None:
    make_icon_image(256).save(path, format="ICO", sizes=[(sz, sz) for sz in ICON_SIZES])


def app_icon():
    """QIcon berisi beberapa ukuran ikon."""
    from PySide6.QtGui import QIcon, QPixmap

    from safektp.ui.canvas import pil_to_qimage

    icon = QIcon()
    for sz in ICON_SIZES:
        icon.addPixmap(QPixmap.fromImage(pil_to_qimage(make_icon_image(sz))))
    return icon
