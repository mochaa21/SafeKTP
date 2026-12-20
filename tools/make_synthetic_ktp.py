"""Generator KTP SINTETIS untuk tes dan benchmark SafeKTP.

Semua isi fiktif:
- Nama dirangkai acak dari daftar nama umum, tidak merujuk orang tertentu.
- NIK valid secara *format* tetapi memakai kode provinsi ``99`` yang tidak dipakai provinsi
  mana pun di Indonesia, sehingga tidak mungkin sama dengan NIK nyata.
- Tidak ada foto orang sungguhan: pas foto berupa wajah kartun gambaran kode
  (``tools/synthetic_faces.py``) atau siluet abu-abu.
- Setiap kartu diberi cap "SPESIMEN - DATA FIKTIF".

Selain gambar, generator menulis *ground truth* JSON (teks dan kotak setiap kolom) supaya
bisa dipakai untuk tes deteksi kolom, benchmark OCR, dan tes sensor.

Contoh:
    python tools/make_synthetic_ktp.py --count 20 --out tests/fixtures/generated --seed 7
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from synthetic_faces import draw_face

FICTIONAL_PROVINCE = "99"  # tidak dipakai provinsi mana pun -> NIK pasti fiktif

CARD_SIZE = (1012, 638)  # rasio kartu ID-1 (85.6 x 54 mm) pada ~300 dpi / 2

FIRST_NAMES_M = ["BUDI", "AGUS", "RIZKY", "DIMAS", "ANDI", "FAJAR", "HENDRA", "YOGA", "ARIF"]
FIRST_NAMES_F = ["SITI", "DEWI", "RINA", "AYU", "PUTRI", "LESTARI", "INDAH", "NUR", "WULAN"]
LAST_NAMES = ["SANTOSO", "PRATAMA", "SAPUTRA", "WIJAYA", "HIDAYAT", "KUSUMA", "SETIAWAN", "RAHAYU"]
CITIES = ["KOTA CONTOH", "KAB. FIKTIF", "KOTA SINTESIS", "KAB. SAMPEL"]
STREETS = ["JL. CONTOH", "JL. MAWAR FIKTIF", "JL. SAMPEL RAYA", "GG. UJI COBA", "JL. DUMMY"]
VILLAGES = ["SUKAMAJU", "MEKARSARI", "TANJUNG CONTOH", "KARANG FIKTIF", "SIDOREJO"]
DISTRICTS = ["KEC. CONTOH", "KEC. SINTETIS", "KEC. SAMPEL", "KEC. UJI"]
RELIGIONS = ["ISLAM", "KRISTEN", "KATOLIK", "HINDU", "BUDDHA", "KONGHUCU"]
MARITAL = ["BELUM KAWIN", "KAWIN", "CERAI HIDUP", "CERAI MATI"]
JOBS = ["KARYAWAN SWASTA", "PELAJAR/MAHASISWA", "WIRASWASTA", "PEGAWAI NEGERI SIPIL", "GURU"]
BLOOD = ["A", "B", "AB", "O", "-"]

FONT_CANDIDATES = {
    "regular": ["arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"],
    "bold": ["arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"],
}


@dataclass
class Field:
    """Satu kolom pada kartu: label, nilai, dan kotak nilai (x0, y0, x1, y1)."""

    key: str
    label: str
    value: str
    value_box: tuple[int, int, int, int]
    label_box: tuple[int, int, int, int] | None = None


@dataclass
class SyntheticKtp:
    seed: int
    nik: str
    gender: str
    birth_date: str  # ISO
    fields: list[Field] = field(default_factory=list)
    augment: list[str] = field(default_factory=list)
    photo: str = "face"  # "face" (wajah kartun fiktif) atau "silhouette"
    photo_box: tuple[int, int, int, int] | None = None

    def to_json(self) -> dict:
        return asdict(self)


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in FONT_CANDIDATES[kind]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def make_nik(rng: random.Random, birth: date, female: bool) -> str:
    """NIK fiktif: PP KK CC DDMMYY SSSS dengan PP = 99."""
    kab = rng.randint(1, 79)
    kec = rng.randint(1, 40)
    day = birth.day + (40 if female else 0)
    serial = rng.randint(1, 9999)
    return f"{FICTIONAL_PROVINCE}{kab:02d}{kec:02d}{day:02d}{birth:%m%y}{serial:04d}"


def _random_birth(rng: random.Random) -> date:
    start = date(1960, 1, 1)
    span = (date(2006, 12, 31) - start).days
    return start + timedelta(days=rng.randint(0, span))


def _background(rng: random.Random) -> Image.Image:
    w, h = CARD_SIZE
    img = Image.new("RGB", CARD_SIZE)
    top = (rng.randint(170, 195), rng.randint(205, 225), rng.randint(235, 250))
    bottom = (rng.randint(215, 235), rng.randint(230, 245), rng.randint(245, 255))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / (h - 1)
        color = tuple(int(a + (b - a) * t) for a, b in zip(top, bottom, strict=True))
        draw.line([(0, y), (w, y)], fill=color)
    # pola guilloche sederhana supaya tidak terlalu bersih
    for i in range(0, w, 18):
        draw.arc([i - 120, h - 260, i + 120, h + 20], 200, 340, fill=(160, 190, 225), width=1)
    return img


def _draw_silhouette(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=(205, 210, 218), outline=(120, 130, 140), width=2)
    cx = (x0 + x1) // 2
    head_r = (x1 - x0) // 5
    draw.ellipse([cx - head_r, y0 + 40, cx + head_r, y0 + 40 + 2 * head_r], fill=(150, 156, 166))
    top = y0 + 50 + 2 * head_r
    # setengah elips atas sebagai bahu, berhenti tepat di tepi bawah kotak foto
    draw.chord([x0 + 12, top, x1 - 12, y1 + (y1 - top)], 180, 360, fill=(150, 156, 166))


def render_ktp(seed: int, photo: str = "face") -> tuple[Image.Image, SyntheticKtp]:
    """Buat satu KTP sintetis (tanpa augmentasi). Deterministik untuk seed yang sama."""
    rng = random.Random(seed)
    female = rng.random() < 0.5
    birth = _random_birth(rng)
    nik = make_nik(rng, birth, female)
    first = rng.choice(FIRST_NAMES_F if female else FIRST_NAMES_M)
    name = f"{first} {rng.choice(LAST_NAMES)}"
    city = rng.choice(CITIES)

    img = _background(rng)
    draw = ImageDraw.Draw(img)
    f_head = _font("bold", 30)
    f_nik = _font("bold", 38)
    f_label = _font("regular", 22)
    f_value = _font("bold", 22)
    f_stamp = _font("bold", 18)

    w, _ = CARD_SIZE
    for text, y in (("PROVINSI CONTOH SINTETIS", 18), (city, 54)):
        tw = draw.textlength(text, font=f_head)
        draw.text(((w - tw) / 2, y), text, font=f_head, fill=(20, 20, 20))

    rec = SyntheticKtp(
        seed=seed,
        nik=nik,
        gender="PEREMPUAN" if female else "LAKI-LAKI",
        birth_date=birth.isoformat(),
    )

    label_x, colon_x, value_x = 30, 250, 268
    y = 108
    lbox = draw.textbbox((label_x, y + 6), "NIK", font=f_nik)
    draw.text((label_x, y + 6), "NIK", font=f_nik, fill=(20, 20, 20))
    draw.text((colon_x, y + 6), ":", font=f_nik, fill=(20, 20, 20))
    vbox = draw.textbbox((value_x, y + 6), nik, font=f_nik)
    draw.text((value_x, y + 6), nik, font=f_nik, fill=(20, 20, 20))
    rec.fields.append(Field("nik", "NIK", nik, tuple(vbox), tuple(lbox)))

    rt, rw = rng.randint(1, 20), rng.randint(1, 15)
    rows = [
        ("nama", "Nama", name),
        ("ttl", "Tempat/Tgl Lahir", f"{city.split(' ', 1)[1]}, {birth:%d-%m-%Y}"),
        ("jenis_kelamin", "Jenis Kelamin", rec.gender),
        ("gol_darah", "Gol. Darah", rng.choice(BLOOD)),
        ("alamat", "Alamat", f"{rng.choice(STREETS)} NO. {rng.randint(1, 199)}"),
        ("rt_rw", "RT/RW", f"{rt:03d}/{rw:03d}"),
        ("kel_desa", "Kel/Desa", rng.choice(VILLAGES)),
        ("kecamatan", "Kecamatan", rng.choice(DISTRICTS)),
        ("agama", "Agama", rng.choice(RELIGIONS)),
        ("status", "Status Perkawinan", rng.choice(MARITAL)),
        ("pekerjaan", "Pekerjaan", rng.choice(JOBS)),
        ("kewarganegaraan", "Kewarganegaraan", "WNI"),
        ("berlaku", "Berlaku Hingga", "SEUMUR HIDUP"),
    ]
    y = 166
    for key, label, value in rows:
        lbox = draw.textbbox((label_x, y), label, font=f_label)
        draw.text((label_x, y), label, font=f_label, fill=(30, 30, 30))
        draw.text((colon_x, y), ":", font=f_label, fill=(30, 30, 30))
        vbox = draw.textbbox((value_x, y), value, font=f_value)
        draw.text((value_x, y), value, font=f_value, fill=(15, 15, 15))
        rec.fields.append(Field(key, label, value, tuple(vbox), tuple(lbox)))
        y += 34

    photo_box = (770, 150, 970, 410)
    rec.photo, rec.photo_box = photo, photo_box
    if photo == "face":
        # rng terpisah supaya isi kolom lain tetap sama seperti sebelum ada wajah kartun
        face = draw_face((200, 260), random.Random(seed * 7919 + 17))
        img.paste(face, photo_box[:2])
        draw.rectangle(photo_box, outline=(120, 130, 140), width=2)
    elif photo == "silhouette":
        _draw_silhouette(draw, photo_box)
    else:
        raise ValueError(f"photo harus 'face' atau 'silhouette', bukan {photo!r}")
    draw.text((780, 430), city.split(" ", 1)[1], font=f_label, fill=(30, 30, 30))
    draw.text(
        (780, 460),
        f"{rng.randint(1, 28):02d}-{rng.randint(1, 12):02d}-20{rng.randint(12, 24)}",
        font=f_label,
        fill=(30, 30, 30),
    )

    # Cap spesimen: tanda jelas bahwa ini bukan dokumen asli.
    stamp = "SPESIMEN - DATA FIKTIF"
    sw = draw.textlength(stamp, font=f_stamp)
    draw.rectangle([w - sw - 40, 600, w - 20, 628], outline=(200, 30, 30), width=2)
    draw.text((w - sw - 30, 604), stamp, font=f_stamp, fill=(200, 30, 30))
    return img, rec


AUGMENTATIONS = ("rotate", "dark", "blur", "lowres", "noise")


def augment(img: Image.Image, kind: str, rng: random.Random) -> Image.Image:
    """Degradasi untuk tes regresi: miring, gelap, blur ringan, resolusi rendah, noise."""
    if kind == "rotate":
        return img.rotate(
            rng.uniform(-6, 6),
            expand=True,
            fillcolor=(90, 90, 90),
            resample=Image.Resampling.BICUBIC,
        )
    if kind == "dark":
        return img.point(lambda v: int(v * rng.uniform(0.45, 0.6)))
    if kind == "blur":
        return img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.8, 1.4)))
    if kind == "lowres":
        w, h = img.size
        f = rng.uniform(0.4, 0.55)
        small = img.resize((int(w * f), int(h * f)), Image.Resampling.BILINEAR)
        return small.resize((w, h), Image.Resampling.BILINEAR)
    if kind == "noise":
        import numpy as np

        arr = np.asarray(img).astype("int16")
        noise = np.random.default_rng(rng.randint(0, 2**31)).normal(0, 12, arr.shape)
        return Image.fromarray(np.clip(arr + noise, 0, 255).astype("uint8"))
    raise ValueError(f"augmentasi tidak dikenal: {kind}")


def generate(
    seed: int, augment_kinds: list[str] | None = None, photo: str = "face"
) -> tuple[Image.Image, SyntheticKtp]:
    img, rec = render_ktp(seed, photo)
    rng = random.Random(seed * 7919 + 1)
    for kind in augment_kinds or []:
        img = augment(img, kind, rng)
        rec.augment.append(kind)
    return img, rec


def write_dataset(out: Path, count: int, seed: int = 0, with_augment: bool = False) -> list[Path]:
    """Tulis ``count`` KTP (plus variasi augmentasi bila diminta) beserta JSON ground truth."""
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for i in range(count):
        variants: list[list[str]] = [[]]
        if with_augment:
            variants += [[k] for k in AUGMENTATIONS]
        for kinds in variants:
            s = seed + i
            img, rec = generate(s, kinds)
            stem = f"ktp_sintetis_{s:04d}" + ("_" + "_".join(kinds) if kinds else "")
            path = out / f"{stem}.png"
            img.save(path)
            (out / f"{stem}.json").write_text(json.dumps(rec.to_json(), indent=2), encoding="utf-8")
            written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--count", type=int, default=10)
    p.add_argument("--out", type=Path, default=Path("tests/fixtures/generated"))
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--augment", action="store_true", help="tambah variasi miring/gelap/blur/dll")
    args = p.parse_args(argv)
    paths = write_dataset(args.out, args.count, args.seed, args.augment)
    print(f"{len(paths)} KTP sintetis ditulis ke {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
