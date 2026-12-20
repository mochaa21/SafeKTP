"""KK (Kartu Keluarga).

Struktur:

- Kop: ``No. <16 digit>`` lalu kolom berlabel dua kolom (Nama Kepala Keluarga, Alamat, RT/RW,
  Desa/Kelurahan | Kecamatan, Kabupaten/Kota, Kode Pos, Provinsi).
- Dua tabel anggota keluarga. Baris judul kolom dikenali dari teksnya (``Nama Lengkap``,
  ``NIK``, ``Jenis Kelamin``, ...); setiap sel di bawahnya masuk ke kolom yang posisi
  horizontalnya paling dekat. Setiap sel menjadi kolom terdeteksi tersendiri, jadi semua NIK
  anggota keluarga ikut disensor dan diverifikasi.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from safektp.doctypes import DocType, norm_text, register

KK_LABELS = {
    "no_kk": ("No. KK", ("NOKK", "NOMORKK", "NOMORKARTUKELUARGA")),
    "kepala_keluarga": ("Nama Kepala Keluarga", ("NAMAKEPALAKELUARGA", "KEPALAKELUARGA")),
    "alamat": ("Alamat", ("ALAMAT",)),
    "rt_rw": ("RT/RW", ("RTRW",)),
    "kel_desa": ("Desa/Kelurahan", ("DESAKELURAHAN", "KELURAHANDESA", "KELDESA", "DESAKEL")),
    "kecamatan": ("Kecamatan", ("KECAMATAN",)),
    "kab_kota": ("Kabupaten/Kota", ("KABUPATENKOTA", "KABKOTA")),
    "kode_pos": ("Kode Pos", ("KODEPOS",)),
    "provinsi": ("Provinsi", ("PROVINSI",)),
}
# Judul kolom tabel -> key. None = kolom nomor urut (tidak disensor).
TABLE_COLUMNS: dict[str, tuple[str | None, str, tuple[str, ...]]] = {
    "no": (None, "No", ("NO",)),
    "nama": ("nama", "Nama Lengkap", ("NAMALENGKAP",)),
    "nik": ("nik", "NIK", ("NIK",)),
    "jenis_kelamin": ("jenis_kelamin", "Jenis Kelamin", ("JENISKELAMIN",)),
    "tempat_lahir": ("tempat_lahir", "Tempat Lahir", ("TEMPATLAHIR",)),
    "tgl_lahir": ("tgl_lahir", "Tanggal Lahir", ("TANGGALLAHIR", "TGLLAHIR")),
    "agama": ("agama", "Agama", ("AGAMA",)),
    "pendidikan": ("pendidikan", "Pendidikan", ("PENDIDIKAN",)),
    "pekerjaan": ("pekerjaan", "Jenis Pekerjaan", ("JENISPEKERJAAN", "PEKERJAAN")),
    "gol_darah": ("gol_darah", "Golongan Darah", ("GOLONGANDARAH", "GOLDARAH")),
    "status": ("status", "Status Perkawinan", ("STATUSPERKAWINAN",)),
    "tgl_kawin": ("tgl_kawin", "Tanggal Perkawinan", ("TANGGALPERKAWINAN",)),
    "hubungan": (
        "hubungan",
        "Status Hubungan",
        ("STATUSHUBUNGAN", "STATUSHUBUNGANDALAMKELUARGA"),
    ),
    "kewarganegaraan": ("kewarganegaraan", "Kewarganegaraan", ("KEWARGANEGARAAN",)),
    "no_paspor": ("no_paspor", "No. Paspor", ("NOPASPOR",)),
    "no_kitap": ("no_kitap", "No. KITAP", ("NOKITAP", "NOKITASKITAP")),
    "nama_ayah": ("nama_ayah", "Nama Ayah", ("NAMAAYAH",)),
    "nama_ibu": ("nama_ibu", "Nama Ibu", ("NAMAIBU",)),
}
EXTRA = {key: title for key, title, _ in TABLE_COLUMNS.values() if key is not None}
HEADER_MIN_RATIO = 0.85
MIN_HEADER_COLUMNS = 3
_NO_KK_RE = re.compile(r"^\s*N[o0O]\s*[.,:]?\s*(?:KK)?\s*[.:]?\s*([\dOoIlSB ]{16,20})\s*$")


def _column_key(text: str) -> str | None:
    """Key kolom (dari TABLE_COLUMNS) bila teks adalah judul kolom tabel."""
    norm = norm_text(text)
    if not norm:
        return None
    best: tuple[float, str] | None = None
    for col, (_, _, aliases) in TABLE_COLUMNS.items():
        for alias in aliases:
            if col == "no" and norm != "NO":
                continue  # "No" terlalu pendek untuk dicocokkan secara longgar
            ratio = SequenceMatcher(None, norm, alias).ratio()
            if ratio >= HEADER_MIN_RATIO and (best is None or ratio > best[0]):
                best = (ratio, col)
    return None if best is None else best[1]


def _tables(layout) -> None:
    """Kenali baris judul tabel dan masukkan setiap sel di bawahnya sebagai kolom."""
    from safektp.detect.fields import DetectedField
    from safektp.detect.nik import find_niks

    line_h = layout.line_h
    headers = []  # (indeks, ProjBox, col)
    for i, pb in layout.free():
        col = _column_key(pb.box.text)
        if col is not None:
            headers.append((i, pb, col))
    # kelompokkan judul kolom per baris
    rows: list[list[tuple]] = []
    for item in sorted(headers, key=lambda t: t[1].v):
        if rows and abs(item[1].v - rows[-1][0][1].v) <= 0.8 * line_h:
            rows[-1].append(item)
        else:
            rows.append([item])
    rows = [r for r in rows if len({c for _, _, c in r}) >= MIN_HEADER_COLUMNS]
    for n, row in enumerate(rows):
        row.sort(key=lambda t: t[1].u0)
        for i, _, _ in row:
            layout.used.add(i)
        # batas kolom: dari kiri judul kolom sampai kiri judul berikutnya
        starts = [pb.u0 for _, pb, _ in row]
        cols = [c for _, _, c in row]
        header_v = max(pb.v for _, pb, _ in row)
        stop_v = rows[n + 1][0][1].v - 0.5 * line_h if n + 1 < len(rows) else float("inf")
        table_left = starts[0] - 2 * line_h
        table_right = max(pb.u1 for _, pb, _ in row) + 12 * line_h
        cells = sorted(
            (
                (i, pb)
                for i, pb in layout.free()
                if header_v + 0.5 * line_h < pb.v < stop_v and table_left <= pb.u0 <= table_right
            ),
            key=lambda t: t[1].v,
        )
        last_v = header_v
        col_cells: dict[int, list] = {}
        for i, pb in cells:
            if pb.v - last_v > 3.0 * line_h:
                break  # celah besar: tabel sudah selesai
            last_v = max(last_v, pb.v)
            center = (pb.u0 + min(pb.u1, pb.u0 + 4 * line_h)) / 2
            idx = max((k for k, s in enumerate(starts) if s - 0.6 * line_h <= center), default=0)
            key, title, _ = TABLE_COLUMNS[cols[idx]]
            layout.used.add(i)
            col_cells.setdefault(idx, []).append(pb)
            if key is None:
                continue
            text = pb.box.text.strip()
            if key == "nik":
                niks = find_niks(text, today=layout.today)
                if niks:
                    text = niks[0].info.nik
            layout.fields.append(DetectedField(key, title, text, [pb.box], None))
        _column_bands(layout, row, starts, col_cells)


def _column_bands(layout, row, starts, col_cells) -> None:
    """Pita selebar kolom dari bawah judul sampai sel terakhir.

    Menutup sel yang tidak terbaca OCR (tulisan kecil/buram) supaya tidak lolos tanpa sensor.
    Nilainya kosong, jadi tidak dipakai untuk verifikasi teks; hanya sebagai kotak sensor.
    """
    from safektp.detect.fields import DetectedField

    all_cells = [pb for cells in col_cells.values() for pb in cells]
    if not all_cells:
        return
    line_h = layout.line_h
    top = max(pb.v + pb.h / 2 for _, pb, _ in row) + 0.15 * line_h
    bottom = max(pb.v + pb.h / 2 for pb in all_cells) + 0.35 * line_h
    gap = 0.3 * line_h
    for idx, (_, header, col) in enumerate(row):
        key, title, _ = TABLE_COLUMNS[col]
        if key is None:
            continue
        right_edge = max([header.u1, *(pb.u1 for pb in col_cells.get(idx, []))]) + gap
        u1 = starts[idx + 1] - gap if idx + 1 < len(starts) else right_edge
        band = layout.unproject(starts[idx] - gap, top, u1, bottom)
        layout.fields.append(
            DetectedField(key, f"{title} (seluruh kolom)", "", [band], None, exact=True)
        )


def _no_kk(layout) -> None:
    """``No. 9901...`` di kop (label "No." terlalu pendek untuk pencocokan label biasa)."""
    from safektp.detect.fields import DetectedField, _split_box
    from safektp.detect.nik import normalize_ocr

    for i, pb in layout.free():
        if norm_text(pb.box.text) == "KARTUKELUARGA":
            layout.used.add(i)  # judul, jangan sampai dianggap label "Kepala Keluarga"
    if any(f.key == "no_kk" for f in layout.fields):
        return
    for i, pb in sorted(layout.free(), key=lambda t: t[1].v):
        m = _NO_KK_RE.match(pb.box.text)
        if not m:
            continue
        digits = re.sub(r"\D", "", normalize_ocr(m.group(1)))
        if len(digits) != 16:
            continue
        value = _split_box(pb.box, m.start(1)) or pb.box
        layout.used.add(i)
        layout.fields.append(DetectedField("no_kk", "No. KK", digits, [value], pb.box))
        return
    # Nomor tanpa label: 16 digit di atas tabel yang bukan NIK anggota mana pun.
    member = {f.value_text for f in layout.fields if f.key == "nik"}
    for i, pb in sorted(layout.free(), key=lambda t: t[1].v):
        digits = re.sub(r"\D", "", normalize_ocr(pb.box.text))
        if len(digits) == 16 and digits not in member:
            layout.used.add(i)
            layout.fields.append(
                DetectedField("no_kk", "No. KK", digits, [pb.box], None, from_label=False)
            )
            return


KK = register(
    DocType(
        "kk",
        "KK",
        KK_LABELS,
        keywords=(
            ("KARTUKELUARGA", 4.0),
            ("NAMAKEPALAKELUARGA", 2.0),
            ("STATUSHUBUNGAN", 2.0),
            ("NAMALENGKAP", 1.0),
            ("NAMAAYAH", 1.0),
        ),
        id_keys=("no_kk", "nik"),
        extra_keys=EXTRA,
        pre_rules=(_tables, _no_kk),
    )
)
