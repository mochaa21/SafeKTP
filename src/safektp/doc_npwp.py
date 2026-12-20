"""NPWP (Nomor Pokok Wajib Pajak).

Kartu NPWP mencetak nomor berlabel, lalu nama dan alamat **tanpa label**, kadang NIK, nama KPP,
dan tanggal terdaftar. Nomor NPWP:

- format lama 15 digit ``99.999.999.9-999.999``;
- format baru 16 digit (sama dengan NIK untuk wajib pajak orang pribadi).

Nama = baris pertama tanpa label di bawah nomor; alamat = baris-baris berikutnya (setelah NIK
bila ada) sampai baris KPP / tanggal terdaftar.
"""

from __future__ import annotations

import re

from safektp.doctypes import DocType, norm_text, register

NPWP_LABELS = {
    "npwp": ("NPWP", ("NPWP", "NONPWP", "NOMORPOKOKWAJIBPAJAK")),
    "nama": ("Nama", ("NAMA", "NAMAWAJIBPAJAK")),
    "nik": ("NIK", ("NIK",)),
    "alamat": ("Alamat", ("ALAMAT",)),
    "tgl_terdaftar": ("Tanggal Terdaftar", ("TANGGALTERDAFTAR", "TGLTERDAFTAR", "TERDAFTAR")),
}
EXTRA = {"kpp": "KPP"}
_NPWP15_RE = re.compile(
    r"(?<!\d)(\d{2})[.\s]*(\d{3})[.\s]*(\d{3})[.\s]*(\d)[-.\s]*(\d{3})[.\s]*(\d{3})(?!\d)"
)
_NPWP16_RE = re.compile(r"(?<!\d)(\d{16})(?!\d)")


def find_npwp_numbers(text: str) -> list[str]:
    """Nomor NPWP dalam teks, dinormalisasi (15 digit berformat, atau 16 digit polos)."""
    from safektp.detect.nik import normalize_ocr

    norm = normalize_ocr(text)
    out = ["{}.{}.{}.{}-{}.{}".format(*m.groups()) for m in _NPWP15_RE.finditer(norm)]
    if not out:
        out = [m.group(1) for m in _NPWP16_RE.finditer(re.sub(r"[.\s-]", "", norm))]
    return out


def _is_kpp(text: str) -> bool:
    return norm_text(text).startswith("KPP")


def _npwp_number(layout) -> None:
    """Nomor NPWP: rapikan nilai kolom berlabel, atau cari nomor tanpa label."""
    from safektp.detect.fields import DetectedField

    for f in layout.fields:
        if f.key == "npwp":
            found = find_npwp_numbers(f.value_text)
            if found:
                f.value_text = found[0]
            return
    for i, pb in layout.free():
        found = find_npwp_numbers(pb.box.text)
        if found and not norm_text(pb.box.text).startswith("NIK"):
            layout.used.add(i)
            layout.fields.append(
                DetectedField("npwp", "NPWP", found[0], [pb.box], None, from_label=False)
            )
            return


def _unlabeled_block(layout) -> None:
    """Nama, alamat, dan KPP tanpa label, berdasarkan urutan baris di bawah nomor NPWP."""
    from safektp.detect.fields import DetectedField, _clean_value

    by_key = {f.key: f for f in layout.fields}
    anchor = by_key.get("npwp")
    if anchor is None:
        return
    proj = layout.proj

    def row_v(f: DetectedField) -> float:
        return max(proj(b).v for b in f.value_boxes)

    line_h = layout.line_h
    top = row_v(anchor)
    left = min(proj(b).u0 for b in anchor.value_boxes)
    if anchor.label_box is not None:
        left = min(left, proj(anchor.label_box).u0)
    nik_v = row_v(by_key["nik"]) if "nik" in by_key else None

    # KPP: baris diawali "KPP"
    kpp_v = None
    for i, pb in layout.free():
        if _is_kpp(pb.box.text) and pb.v > top:
            layout.used.add(i)
            layout.fields.append(DetectedField("kpp", "KPP", pb.box.text.strip(), [pb.box], None))
            kpp_v = pb.v
            break
    stops = [kpp_v, row_v(by_key["tgl_terdaftar"]) if "tgl_terdaftar" in by_key else None]
    bottom = min((v for v in stops if v is not None), default=top + 12 * line_h)

    lines = sorted(
        (
            (i, pb)
            for i, pb in layout.free()
            if top + 0.5 * line_h < pb.v < bottom - 0.3 * line_h and abs(pb.u0 - left) < 3 * line_h
        ),
        key=lambda t: t[1].v,
    )
    if not lines:
        return
    if "nama" not in by_key:
        name_lines = [t for t in lines if nik_v is None or t[1].v < nik_v]
        if name_lines:
            i, pb = name_lines[0]
            layout.used.add(i)
            layout.fields.append(
                DetectedField("nama", "Nama", _clean_value(pb.box.text), [pb.box], None)
            )
            lines = [t for t in lines if t[0] != i]
    if "alamat" not in by_key:
        addr = [t for t in lines if nik_v is None or t[1].v > nik_v]
        if addr:
            for i, _ in addr:
                layout.used.add(i)
            text = _clean_value(" ".join(pb.box.text for _, pb in addr))
            layout.fields.append(
                DetectedField("alamat", "Alamat", text, [pb.box for _, pb in addr], None)
            )


NPWP = register(
    DocType(
        "npwp",
        "NPWP",
        NPWP_LABELS,
        keywords=(
            ("NOMORPOKOKWAJIBPAJAK", 4.0),
            ("KARTUNPWP", 4.0),
            ("NPWP", 3.0),
            ("TANGGALTERDAFTAR", 1.0),
            ("KPP", 1.0),
        ),
        id_keys=("npwp",),
        extra_keys=EXTRA,
        post_rules=(_npwp_number, _unlabeled_block),
    )
)
