"""Gambar wajah KARTUN fiktif untuk pas foto dokumen sintetis.

Bukan foto orang sungguhan: bentuk sederhana (oval wajah, rambut, mata, alis, hidung, mulut)
yang cukup mirip wajah untuk dikenali detektor YuNet, sehingga fitur sensor wajah bisa diuji
tanpa memakai foto siapa pun.
"""

from __future__ import annotations

import random

from PIL import Image, ImageDraw, ImageFilter

SKINS = [(236, 196, 164), (224, 182, 150), (198, 150, 112), (168, 120, 86), (141, 98, 68)]
HAIRS = [(25, 20, 20), (45, 32, 25), (70, 50, 35), (20, 20, 30)]
BACKGROUNDS = [(200, 45, 45), (40, 90, 190)]  # pas foto KTP: merah atau biru


def draw_face(size: tuple[int, int], rng: random.Random, hijab: bool | None = None) -> Image.Image:
    """Pas foto kartun ukuran ``size`` (lebar, tinggi). Bervariasi menurut ``rng``."""
    w, h = size
    skin = rng.choice(SKINS)
    hair = rng.choice(HAIRS)
    img = Image.new("RGB", (w, h), rng.choice(BACKGROUNDS))
    d = ImageDraw.Draw(img)
    cx = w // 2
    s = w / 200  # skala relatif terhadap desain dasar lebar 200 px
    shirt = rng.choice([(30, 30, 40), (240, 240, 240), (60, 60, 90)])
    d.ellipse([cx - 95 * s, h - 70 * s, cx + 95 * s, h + 90 * s], fill=shirt)
    d.rectangle([cx - 22 * s, h - 105 * s, cx + 22 * s, h - 60 * s], fill=skin)
    face_top = 38 * s
    face_bottom = 192 * s
    if hijab is None:
        hijab = rng.random() < 0.3
    if hijab:
        cloth = rng.choice([(240, 240, 240), (30, 30, 40), (120, 80, 140), (70, 110, 90)])
        d.ellipse([cx - 82 * s, face_top - 22 * s, cx + 82 * s, face_bottom + 40 * s], fill=cloth)
    d.ellipse([cx - 58 * s, face_top, cx + 58 * s, face_bottom], fill=skin)
    if not hijab:
        d.chord([cx - 64 * s, 22 * s, cx + 64 * s, 130 * s], 180, 360, fill=hair)
    eye_y = 100 * s + rng.uniform(-3, 3) * s
    for ex in (cx - 26 * s, cx + 26 * s):
        d.ellipse([ex - 13 * s, eye_y, ex + 13 * s, eye_y + 14 * s], fill=(250, 250, 250))
        d.ellipse([ex - 6 * s, eye_y + 1 * s, ex + 6 * s, eye_y + 13 * s], fill=(45, 30, 25))
        d.line(
            [ex - 16 * s, eye_y - 10 * s, ex + 14 * s, eye_y - 12 * s],
            fill=hair,
            width=max(2, int(5 * s)),
        )
    nose = tuple(int(c * 0.85) for c in skin)
    d.polygon(
        [(cx, eye_y + 12 * s), (cx - 9 * s, eye_y + 45 * s), (cx + 9 * s, eye_y + 45 * s)],
        fill=nose,
    )
    d.chord([cx - 22 * s, eye_y + 52 * s, cx + 22 * s, eye_y + 72 * s], 0, 180, fill=(170, 70, 70))
    return img.filter(ImageFilter.GaussianBlur(1.0 * s))
