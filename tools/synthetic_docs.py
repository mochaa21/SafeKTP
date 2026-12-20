"""Generator dokumen sintetis selain KTP: SIM, NPWP, dan KK.

Aturan yang sama seperti ``make_synthetic_ktp``:

- Semua nama, alamat, dan nomor FIKTIF. NIK/No. KK memakai kode provinsi 99 (tidak dipakai
  provinsi mana pun); nomor SIM dan NPWP juga diawali 99.
- Kop memakai teks "CONTOH SINTETIS", tanpa lambang/logo instansi mana pun.
- Pas foto berupa wajah kartun gambaran kode, bukan foto orang.
- Setiap dokumen diberi cap "SPESIMEN - DATA FIKTIF".

Tata letak hanya meniru struktur umum (urutan kolom), bukan desain kartu asli.

    python tools/synthetic_docs.py --doc sim --count 5 --out contoh/sim
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw

from make_synthetic_ktp import (
    AUGMENTATIONS,
    BLOOD,
    CITIES,
    DISTRICTS,
    FIRST_NAMES_F,
    FIRST_NAMES_M,
    JOBS,
    LAST_NAMES,
    STREETS,
    VILLAGES,
    Field,
    _font,
    _random_birth,
    augment,
    make_nik,
)
from synthetic_faces import draw_face

CARD_SIZE = (1012, 638)
INK = (20, 20, 20)
STAMP = "SPESIMEN - DATA FIKTIF"


@dataclass
class SyntheticDoc:
    doc: str
    seed: int
    fields: list[Field] = field(default_factory=list)
    ids: dict[str, str] = field(default_factory=dict)  # key nomor identitas -> nilai
    augment: list[str] = field(default_factory=list)
    photo_box: tuple[int, int, int, int] | None = None

    def to_json(self) -> dict:
        return asdict(self)

    def field(self, key: str) -> Field:
        return next(f for f in self.fields if f.key == key)


def _gradient(size: tuple[int, int], top: tuple, bottom: tuple) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        d.line(
            [(0, y), (w, y)],
            fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom, strict=True)),
        )
    return img


def _stamp(draw: ImageDraw.ImageDraw, size: tuple[int, int], font_size: int = 18) -> None:
    w, h = size
    f = _font("bold", font_size)
    sw = draw.textlength(STAMP, font=f)
    draw.rectangle([w - sw - 40, h - 38, w - 20, h - 10], outline=(200, 30, 30), width=2)
    draw.text((w - sw - 30, h - 34), STAMP, font=f, fill=(200, 30, 30))


def _text(draw, xy, text, font, fill=INK) -> tuple[int, int, int, int]:
    draw.text(xy, text, font=font, fill=fill)
    return tuple(draw.textbbox(xy, text, font=font))


def _person(rng: random.Random) -> tuple[str, bool, date]:
    female = rng.random() < 0.5
    first = rng.choice(FIRST_NAMES_F if female else FIRST_NAMES_M)
    return f"{first} {rng.choice(LAST_NAMES)}", female, _random_birth(rng)


# --- SIM -----------------------------------------------------------------------------------


def make_sim_number(rng: random.Random) -> str:
    """Nomor SIM fiktif 4-4-6 digit, diawali 99."""
    return f"99{rng.randint(0, 99):02d}-{rng.randint(0, 9999):04d}-{rng.randint(0, 999999):06d}"


def render_sim(seed: int) -> tuple[Image.Image, SyntheticDoc]:
    """SIM sintetis: nomor di atas, foto di kiri, nilai bernomor 1-6 tanpa nama label."""
    rng = random.Random(seed)
    name, female, birth = _person(rng)
    city = rng.choice(CITIES).split(" ", 1)[1]
    img = _gradient(CARD_SIZE, (238, 228, 200), (250, 244, 225))
    d = ImageDraw.Draw(img)
    w, _ = CARD_SIZE
    for i in range(0, w, 22):
        d.arc([i - 140, 330, i + 140, 700], 200, 340, fill=(225, 205, 160), width=1)

    f_head = _font("bold", 30)
    f_sub = _font("regular", 20)
    f_num = _font("bold", 36)
    f_val = _font("bold", 22)
    f_small = _font("regular", 20)
    title = "SURAT IZIN MENGEMUDI"
    d.text(((w - d.textlength(title, font=f_head)) / 2, 18), title, font=f_head, fill=INK)
    sub = "CONTOH SINTETIS"
    d.text(((w - d.textlength(sub, font=f_sub)) / 2, 56), sub, font=f_sub, fill=(60, 60, 60))
    sim_class = rng.choice(["A", "C", "B1"])
    d.rectangle([w - 120, 16, w - 30, 86], outline=INK, width=3)
    _text(d, (w - 75 - d.textlength(sim_class, font=f_head) / 2, 32), sim_class, f_head)

    rec = SyntheticDoc("sim", seed)
    number = make_sim_number(rng)
    rec.ids["no_sim"] = number
    vbox = _text(d, (320, 104), number, f_num)
    rec.fields.append(Field("no_sim", "No. SIM", number, vbox, None))

    photo_box = (40, 110, 260, 390)
    img.paste(draw_face((220, 280), random.Random(seed * 7919 + 23)), photo_box[:2])
    d.rectangle(photo_box, outline=(120, 110, 90), width=2)
    rec.photo_box = photo_box

    rw = f"RT {rng.randint(1, 20):03d} RW {rng.randint(1, 15):03d}"
    rows = [
        ("nama", "1.", name),
        ("ttl", "2.", f"{city}, {birth:%d-%m-%Y}"),
        ("darah_kelamin", "3.", f"{rng.choice(BLOOD[:4])} - {'WANITA' if female else 'PRIA'}"),
        ("alamat", "4.", f"{rng.choice(STREETS)} NO. {rng.randint(1, 199)}"),
        ("alamat", None, f"{rw} KEL. {rng.choice(VILLAGES)}"),
        ("alamat", None, rng.choice(DISTRICTS)),
        ("pekerjaan", "5.", rng.choice(JOBS)),
        ("penerbit", "6.", f"POLDA CONTOH {city}"),
    ]
    y = 170
    for key, num, value in rows:
        lbox = _text(d, (320, y), num, f_val) if num else None
        vbox = _text(d, (352, y), value, f_val)
        rec.fields.append(Field(key, num or "", value, vbox, lbox))
        y += 36

    valid = date(birth.year + rng.randint(40, 60), birth.month, min(birth.day, 28))
    lbox = _text(d, (40, 420), "Berlaku s.d.", f_small)
    vbox = _text(d, (40, 448), f"{valid:%d-%m-%Y}", f_val)
    rec.fields.append(Field("berlaku", "Berlaku s.d.", f"{valid:%d-%m-%Y}", vbox, lbox))
    _stamp(d, CARD_SIZE)
    return img, rec


# --- NPWP ----------------------------------------------------------------------------------


def make_npwp(rng: random.Random) -> str:
    """NPWP fiktif format 15 digit 99.999.999.9-999.999 (diawali 99)."""
    d = f"99{rng.randint(0, 999999):06d}{rng.randint(0, 9)}{rng.randint(0, 999):03d}000"
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}.{d[8]}-{d[9:12]}.{d[12:]}"


def render_npwp(seed: int) -> tuple[Image.Image, SyntheticDoc]:
    """Kartu NPWP sintetis: nomor berlabel, nama & alamat tanpa label, NIK, KPP, tgl terdaftar."""
    rng = random.Random(seed)
    name, female, birth = _person(rng)
    img = _gradient(CARD_SIZE, (225, 230, 236), (245, 247, 250))
    d = ImageDraw.Draw(img)
    w, _ = CARD_SIZE
    for i in range(0, w, 26):
        d.arc([i - 160, -120, i + 160, 200], 20, 160, fill=(200, 210, 222), width=1)
    f_head = _font("bold", 30)
    f_sub = _font("regular", 20)
    f_num = _font("bold", 36)
    f_val = _font("bold", 24)
    f_lab = _font("regular", 22)
    for text, y, f in (("KARTU NPWP", 22, f_head), ("CONTOH SINTETIS", 60, f_sub)):
        d.text(((w - d.textlength(text, font=f)) / 2, y), text, font=f, fill=INK)

    rec = SyntheticDoc("npwp", seed)
    number = make_npwp(rng)
    rec.ids["npwp"] = number
    x = 60
    lbox = _text(d, (x, 130), "NPWP :", f_num)
    vbox = _text(d, (lbox[2] + 14, 130), number, f_num)
    rec.fields.append(Field("npwp", "NPWP", number, vbox, None))
    rec.fields[-1].label_box = lbox

    vbox = _text(d, (x, 200), name, f_val)
    rec.fields.append(Field("nama", "", name, vbox, None))
    nik = make_nik(rng, birth, female)
    rec.ids["nik"] = nik
    lbox = _text(d, (x, 244), "NIK :", f_val)
    vbox = _text(d, (lbox[2] + 12, 244), nik, f_val)
    rec.fields.append(Field("nik", "NIK", nik, vbox, lbox))
    lines = [
        f"{rng.choice(STREETS)} NO. {rng.randint(1, 199)}",
        f"RT {rng.randint(1, 20):03d} RW {rng.randint(1, 15):03d} {rng.choice(VILLAGES)}",
        f"{rng.choice(DISTRICTS)} {rng.choice(CITIES)}",
    ]
    y = 290
    for line in lines:
        rec.fields.append(Field("alamat", "", line, _text(d, (x, y), line, f_lab), None))
        y += 34
    kpp = f"KPP PRATAMA CONTOH {rng.choice(['SATU', 'DUA', 'TIGA', 'SAMPEL'])}"
    rec.fields.append(Field("kpp", "", kpp, _text(d, (x, 420), kpp, f_lab), None))
    reg = date(rng.randint(2005, 2024), rng.randint(1, 12), rng.randint(1, 28))
    lbox = _text(d, (x, 462), "Tanggal Terdaftar :", f_lab)
    vbox = _text(d, (lbox[2] + 12, 462), f"{reg:%d/%m/%Y}", f_lab)
    rec.fields.append(Field("tgl_terdaftar", "Tanggal Terdaftar", f"{reg:%d/%m/%Y}", vbox, lbox))
    _stamp(d, CARD_SIZE)
    return img, rec


# --- KK ------------------------------------------------------------------------------------

KK_SIZE = (1600, 1000)
EDUCATION = [
    "SLTA/SEDERAJAT",
    "DIPLOMA IV/STRATA I",
    "SLTP/SEDERAJAT",
    "TAMAT SD",
    "BELUM TAMAT SD",
]
KK_TABLE1 = [
    ("no", "No", 40),
    ("nama", "Nama Lengkap", 230),
    ("nik", "NIK", 210),
    ("jenis_kelamin", "Jenis Kelamin", 150),
    ("tempat_lahir", "Tempat Lahir", 150),
    ("tgl_lahir", "Tanggal Lahir", 150),
    ("agama", "Agama", 120),
    ("pendidikan", "Pendidikan", 230),
    ("pekerjaan", "Jenis Pekerjaan", 230),
]
KK_TABLE2 = [
    ("no", "No", 40),
    ("status", "Status Perkawinan", 220),
    ("hubungan", "Status Hubungan", 220),
    ("kewarganegaraan", "Kewarganegaraan", 200),
    ("nama_ayah", "Nama Ayah", 300),
    ("nama_ibu", "Nama Ibu", 300),
]


def make_no_kk(rng: random.Random) -> str:
    """No. KK fiktif: PP KK CC DDMMYY SSSS (tanggal terbit), PP = 99."""
    issued = date(rng.randint(2010, 2024), rng.randint(1, 12), rng.randint(1, 28))
    region = f"99{rng.randint(1, 79):02d}{rng.randint(1, 40):02d}"
    return f"{region}{issued:%d%m%y}{rng.randint(1, 9999):04d}"


def _members(rng: random.Random) -> list[dict]:
    last = rng.choice(LAST_NAMES)
    n = rng.randint(2, 5)
    head_birth = _random_birth(rng)
    father = f"{rng.choice(FIRST_NAMES_M)} {rng.choice(LAST_NAMES)}"
    out = []
    for i in range(n):
        if i == 0:
            female, birth, role = False, head_birth, "KEPALA KELUARGA"
        elif i == 1:
            female, role = True, "ISTRI"
            birth = head_birth + timedelta(days=rng.randint(-1500, 1500))
        else:
            female, role = rng.random() < 0.5, "ANAK"
            birth = head_birth + timedelta(days=rng.randint(9000, 12000))
        taken = {m["nama"].split()[0] for m in out}
        first = rng.choice(
            [n for n in (FIRST_NAMES_F if female else FIRST_NAMES_M) if n not in taken]
        )
        name = f"{first} {last}" if i != 1 else f"{first} {rng.choice(LAST_NAMES)}"
        out.append(
            {
                "nama": name,
                "nik": make_nik(rng, birth, female),
                "jenis_kelamin": "PEREMPUAN" if female else "LAKI-LAKI",
                "tempat_lahir": rng.choice(CITIES).split(" ", 1)[1],
                "tgl_lahir": f"{birth:%d-%m-%Y}",
                "agama": rng.choice(["ISLAM", "KRISTEN", "KATOLIK", "HINDU", "BUDDHA"]),
                "pendidikan": rng.choice(EDUCATION),
                "pekerjaan": rng.choice(JOBS) if i < 2 else "PELAJAR/MAHASISWA",
                "status": "KAWIN" if i < 2 else "BELUM KAWIN",
                "hubungan": role,
                "kewarganegaraan": "WNI",
                "nama_ayah": father if i < 2 else out[0]["nama"],
                "nama_ibu": f"{rng.choice(FIRST_NAMES_F)} {rng.choice(LAST_NAMES)}"
                if i < 2
                else "-",
            }
        )
        if i >= 2:
            out[-1]["nama_ibu"] = out[1]["nama"]
    return out


def _table(d, rec, x0, y, cols, members, f_head, f_cell) -> int:
    xs = [x0]
    for _, _, width in cols:
        xs.append(xs[-1] + width)
    row_h = 34
    d.rectangle([xs[0], y, xs[-1], y + row_h], fill=(225, 232, 240))
    for (key, title, _), cx in zip(cols, xs, strict=False):
        lbox = _text(d, (cx + 6, y + 8), title, f_head)
        rec.fields.append(Field(f"kolom_{key}", title, title, lbox, None))
    for i, m in enumerate(members):
        ry = y + row_h * (i + 1)
        for (key, _, _), cx in zip(cols, xs, strict=False):
            value = str(i + 1) if key == "no" else m[key]
            vbox = _text(d, (cx + 6, ry + 8), value, f_cell)
            if key != "no":
                rec.fields.append(Field(key, "", value, vbox, None))
    bottom = y + row_h * (len(members) + 1)
    for cx in xs:
        d.line([(cx, y), (cx, bottom)], fill=(120, 130, 140), width=1)
    for r in range(len(members) + 2):
        d.line([(xs[0], y + row_h * r), (xs[-1], y + row_h * r)], fill=(120, 130, 140), width=1)
    return bottom


def render_kk(seed: int) -> tuple[Image.Image, SyntheticDoc]:
    """Kartu Keluarga sintetis: kop dua kolom + dua tabel anggota keluarga."""
    rng = random.Random(seed)
    img = _gradient(KK_SIZE, (236, 240, 246), (250, 251, 253))
    d = ImageDraw.Draw(img)
    w, h = KK_SIZE
    f_title = _font("bold", 34)
    f_no = _font("bold", 24)
    f_sub = _font("regular", 18)
    f_lab = _font("regular", 19)
    f_val = _font("bold", 19)
    f_head = _font("bold", 16)
    f_cell = _font("regular", 17)

    rec = SyntheticDoc("kk", seed)
    members = _members(rng)
    rec.ids["no_kk"] = make_no_kk(rng)
    title = "KARTU KELUARGA"
    d.text(((w - d.textlength(title, font=f_title)) / 2, 20), title, font=f_title, fill=INK)
    no_text = f"No. {rec.ids['no_kk']}"
    nx = (w - d.textlength(no_text, font=f_no)) / 2
    lbox = _text(d, (nx, 64), "No.", f_no)
    vbox = _text(d, (lbox[2] + 8, 64), rec.ids["no_kk"], f_no)
    rec.fields.append(Field("no_kk", "No.", rec.ids["no_kk"], vbox, lbox))
    sub = "CONTOH SINTETIS"
    d.text(((w - d.textlength(sub, font=f_sub)) / 2, 98), sub, font=f_sub, fill=(70, 70, 70))

    city = rng.choice(CITIES)
    left = [
        ("kepala_keluarga", "Nama Kepala Keluarga", members[0]["nama"]),
        ("alamat", "Alamat", f"{rng.choice(STREETS)} NO. {rng.randint(1, 199)}"),
        ("rt_rw", "RT/RW", f"{rng.randint(1, 20):03d}/{rng.randint(1, 15):03d}"),
        ("kel_desa", "Desa/Kelurahan", rng.choice(VILLAGES)),
    ]
    right = [
        ("kecamatan", "Kecamatan", rng.choice(DISTRICTS)),
        ("kab_kota", "Kabupaten/Kota", city),
        ("kode_pos", "Kode Pos", f"99{rng.randint(0, 999):03d}"),
        ("provinsi", "Provinsi", "PROVINSI CONTOH SINTETIS"),
    ]
    for (lx, cx, vx), rows in (((40, 270, 285), left), ((830, 1000, 1015), right)):
        y = 140
        for key, label, value in rows:
            lbox = _text(d, (lx, y), label, f_lab)
            _text(d, (cx, y), ":", f_lab)
            vbox = _text(d, (vx, y), value, f_val)
            rec.fields.append(Field(key, label, value, vbox, lbox))
            y += 32

    y = _table(d, rec, 40, 290, KK_TABLE1, members, f_head, f_cell)
    _table(d, rec, 40, y + 40, KK_TABLE2, members, f_head, f_cell)
    no = rec.ids["no_kk"]
    issued = f"Dikeluarkan Tanggal : {no[6:8]}-{no[8:10]}-20{no[10:12]}"
    d.text((w - 480, h - 110), issued, font=f_lab, fill=INK)
    _stamp(d, KK_SIZE)
    return img, rec


# --- umum ----------------------------------------------------------------------------------


def ground_truth_boxes(rec: SyntheticDoc) -> list[tuple[str, tuple[int, int, int, int]]]:
    """Kotak teks "OCR sempurna" dari ground truth, untuk tes tanpa engine OCR.

    Label bernomor/berakhiran titik dua digabung dengan nilainya pada baris yang sama; label
    lain (mis. "Berlaku s.d." di atas nilainya) menjadi kotak tersendiri.
    """
    out = []
    for f in rec.fields:
        lb, vb = f.label_box, f.value_box
        if lb is not None and abs(lb[1] - vb[1]) < 8:
            label = f.label.rstrip(" :")
            text = f"{label} {f.value}" if label.endswith(".") else f"{label} : {f.value}"
            out.append((text, (lb[0], min(lb[1], vb[1]), vb[2], max(lb[3], vb[3]))))
            continue
        if lb is not None:
            out.append((f.label, lb))
        out.append((f.value, vb))
    return out


RENDERERS = {"sim": render_sim, "npwp": render_npwp, "kk": render_kk}


def generate(
    doc: str, seed: int, augment_kinds: list[str] | None = None
) -> tuple[Image.Image, SyntheticDoc]:
    img, rec = RENDERERS[doc](seed)
    rng = random.Random(seed * 7919 + 1)
    for kind in augment_kinds or []:
        img = augment(img, kind, rng)
        rec.augment.append(kind)
    return img, rec


def write_dataset(doc: str, out: Path, count: int, seed: int = 0, with_augment: bool = False):
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for i in range(count):
        for kinds in [[]] + ([[k] for k in AUGMENTATIONS] if with_augment else []):
            img, rec = generate(doc, seed + i, kinds)
            stem = f"{doc}_sintetis_{seed + i:04d}" + ("_" + "_".join(kinds) if kinds else "")
            img.save(out / f"{stem}.png")
            (out / f"{stem}.json").write_text(json.dumps(rec.to_json(), indent=2), "utf-8")
            written.append(out / f"{stem}.png")
    return written


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--doc", choices=sorted(RENDERERS), required=True)
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--out", type=Path, default=Path("tests/fixtures/generated"))
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--augment", action="store_true")
    a = p.parse_args(argv)
    paths = write_dataset(a.doc, a.out, a.count, a.seed, a.augment)
    print(f"{len(paths)} {a.doc.upper()} sintetis ditulis ke {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["CARD_SIZE", "RENDERERS", "SyntheticDoc", "generate", "make_nik", "timedelta"]
