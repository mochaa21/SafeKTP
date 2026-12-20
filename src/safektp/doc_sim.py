"""SIM (Surat Izin Mengemudi).

SIM model baru mencetak nilai bernomor tanpa nama label::

    1. NAMA
    2. TEMPAT, TGL LAHIR
    3. GOL. DARAH - JENIS KELAMIN
    4. ALAMAT (bisa beberapa baris)
    5. PEKERJAAN
    6. PENERBIT (Polda)

Nomor SIM berupa 12-14 digit (biasanya dipisah strip) di atas daftar itu. Label tertulis
(``Nama :`` dst.) juga dikenali untuk SIM model lama.
"""

from __future__ import annotations

import re

from safektp.doctypes import DocType, register

SIM_LABELS = {
    "no_sim": ("No. SIM", ("NOSIM", "NOMORSIM")),
    "nama": ("Nama", ("NAMA",)),
    "ttl": ("Tempat/Tgl Lahir", ("TEMPATTGLLAHIR", "TEMPATTANGGALLAHIR", "TTL")),
    "darah_kelamin": ("Gol. Darah & Kelamin", ("GOLDARAHKELAMIN", "GOLDARAHJENISKELAMIN")),
    "alamat": ("Alamat", ("ALAMAT",)),
    "pekerjaan": ("Pekerjaan", ("PEKERJAAN",)),
    "penerbit": ("Penerbit", ("DITERBITKANOLEH", "PENERBIT")),
    "berlaku": ("Berlaku s.d.", ("BERLAKUSD", "BERLAKUSAMPAIDENGAN", "BERLAKUHINGGA")),
}
NUMBERED = {
    "1": "nama",
    "2": "ttl",
    "3": "darah_kelamin",
    "4": "alamat",
    "5": "pekerjaan",
    "6": "penerbit",
}
MULTILINE = {"alamat"}
# "1. NAMA", "2.KOTA", "6POLDA" (titik kadang hilang saat OCR); harus diikuti huruf.
_NUMBERED_RE = re.compile(r"^\s*([1-6])\s*[.,:]?\s*(?=[A-Za-z])")
# 12-14 digit, dengan atau tanpa strip/spasi: 9938-7808-375441
_BARE_NUMBER_RE = re.compile(r"^\s*([1-6])\s*[.,:]?\s*$")  # "2." terbaca terpisah dari nilai
_SIM_NUMBER_RE = re.compile(r"(?<!\d)(\d{4})[\s-]*(\d{4})[\s-]*(\d{4,6})(?!\d)")


def find_sim_numbers(text: str) -> list[str]:
    from safektp.detect.nik import normalize_ocr

    out = []
    for m in _SIM_NUMBER_RE.finditer(normalize_ocr(text)):
        a, b, c = m.groups()
        out.append(f"{a}-{b}-{c}")
    return out


def _numbered_rows(layout) -> None:
    from safektp.detect.fields import DetectedField, _clean_value, _split_box

    have = {f.key for f in layout.fields}
    free = sorted(layout.free(), key=lambda t: t[1].v)
    line_h = layout.line_h
    rows: list[tuple[str, int]] = []  # (key, indeks kotak)
    for i, pb in free:
        m = _NUMBERED_RE.match(pb.box.text) or _BARE_NUMBER_RE.match(pb.box.text)
        if m and NUMBERED[m.group(1)] not in have:
            rows.append((NUMBERED[m.group(1)], i))
    for key, i in rows:
        pb = layout.projected[i]
        m = _NUMBERED_RE.match(pb.box.text)
        if m:
            prefix = m.end()
            value = _split_box(pb.box, prefix)
            if value is None:
                continue
            boxes = [value]
            start_u = pb.u0 + (pb.u1 - pb.u0) * prefix / max(len(pb.box.text), 1)
        else:
            # nomor berdiri sendiri: nilai = kotak terdekat di kanannya pada baris yang sama
            right = [
                (j, o)
                for j, o in layout.free()
                if j != i
                and o.u0 > pb.u0
                and o.u1 > pb.u1
                and o.u0 - pb.u1 < 3 * line_h
                and abs(o.v - pb.v) <= 0.6 * max(pb.h, o.h)
            ]
            if not right:
                continue
            j, nxt = min(right, key=lambda t: t[1].u0)
            boxes = [nxt.box]
            layout.used.add(j)
            start_u = nxt.u0
        layout.used.add(i)
        if key in MULTILINE:
            # baris lanjutan: rata kiri dengan nilai, tepat di bawah, tanpa nomor
            last_v = pb.v
            for j, other in sorted(layout.free(), key=lambda t: t[1].v):
                if other.v <= last_v:
                    continue
                if other.v - last_v > 2.4 * line_h:
                    break
                if _NUMBERED_RE.match(other.box.text) or _BARE_NUMBER_RE.match(other.box.text):
                    continue
                if abs(other.u0 - start_u) > 1.5 * line_h:
                    continue
                boxes.append(other.box)
                layout.used.add(j)
                last_v = other.v
        text = _clean_value(" ".join(b.text for b in boxes))
        layout.fields.append(DetectedField(key, SIM.display(key), text, boxes, None))
        have.add(key)


def _sim_number(layout) -> None:
    from safektp.detect.fields import DetectedField

    if any(f.key == "no_sim" for f in layout.fields):
        return
    for i, pb in layout.free():
        found = find_sim_numbers(pb.box.text)
        if found:
            layout.used.add(i)
            layout.fields.append(
                DetectedField("no_sim", SIM.display("no_sim"), found[0], [pb.box], None, False)
            )
            return


SIM = register(
    DocType(
        "sim",
        "SIM",
        SIM_LABELS,
        keywords=(
            ("SURATIZINMENGEMUDI", 4.0),
            ("DRIVINGLICENSE", 3.0),
            ("BERLAKUSD", 1.0),
            ("POLDA", 1.0),
        ),
        id_keys=("no_sim",),
        value_below=frozenset({"berlaku", "nama"}),
        pre_rules=(_numbered_rows,),
        post_rules=(_sim_number,),
    )
)
