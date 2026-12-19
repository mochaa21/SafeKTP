"""Pemetaan label KTP -> kotak nilai dari hasil OCR.

Langkah:

1. Perkirakan kemiringan kartu dari arah tepi atas kotak-kotak OCR, lalu putar titik tengah
   kotak ke koordinat "tegak" (u, v). Dengan begitu baris tetap terdeteksi pada foto miring.
2. Cari kotak yang teksnya cocok dengan label ("NIK", "Nama", "Alamat", ...), toleran terhadap
   salah baca OCR (``NlK``, ``StatusPerkawinan``, dll).
3. Untuk setiap label, ambil kotak di sebelah kanannya pada baris yang sama sampai bertemu jarak
   kosong yang besar (supaya tulisan di samping foto tidak ikut).
4. Jika label dan nilai terbaca dalam satu kotak (``Nama : BUDI``), kotak dipecah secara
   proporsional menurut jumlah karakter.
5. NIK yang valid di mana pun (walau labelnya tidak terbaca) tetap dilaporkan sebagai kolom ``nik``.

Koordinat yang dikembalikan selalu koordinat piksel gambar asli.
"""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher

from safektp.detect.nik import find_niks
from safektp.ocr.engine import OcrBox, OcrResult, Point

# key -> (label tampilan, alias ternormalisasi)
LABELS: dict[str, tuple[str, tuple[str, ...]]] = {
    "nik": ("NIK", ("NIK",)),
    "nama": ("Nama", ("NAMA",)),
    "ttl": ("Tempat/Tgl Lahir", ("TEMPATTGLLAHIR", "TEMPATTANGGALLAHIR", "TTL")),
    "jenis_kelamin": ("Jenis Kelamin", ("JENISKELAMIN",)),
    "gol_darah": ("Gol. Darah", ("GOLDARAH", "GOLONGANDARAH")),
    "alamat": ("Alamat", ("ALAMAT",)),
    "rt_rw": ("RT/RW", ("RTRW",)),
    "kel_desa": ("Kel/Desa", ("KELDESA", "KELURAHANDESA")),
    "kecamatan": ("Kecamatan", ("KECAMATAN",)),
    "agama": ("Agama", ("AGAMA",)),
    "status": ("Status Perkawinan", ("STATUSPERKAWINAN",)),
    "pekerjaan": ("Pekerjaan", ("PEKERJAAN",)),
    "kewarganegaraan": ("Kewarganegaraan", ("KEWARGANEGARAAN",)),
    "berlaku": ("Berlaku Hingga", ("BERLAKUHINGGA",)),
}
LABEL_MIN_RATIO = 0.8
# Jarak kosong maksimum antar kotak nilai, dalam kelipatan tinggi baris median kartu.
MAX_GAP_LINES = 3.0
# Jarak label -> nilai pertama boleh lebih lebar (kolom titik dua di KTP cukup jauh):
# maksimum dari kelipatan tinggi baris dan proporsi lebar seluruh teks di kartu.
MAX_FIRST_GAP_LINES = 10.0
MAX_FIRST_GAP_WIDTH = 0.3
# Toleransi beda posisi vertikal (setelah koreksi miring), dalam kelipatan tinggi baris.
ROW_TOLERANCE = 0.6

# Titik dua biasa dan varian Unicode yang kadang dikeluarkan OCR (lebar penuh, rasio).
COLONS = ":\uff1a\u2236"

_COLON_TO_ASCII = str.maketrans({c: ":" for c in COLONS})
_LABEL_CHAR_FIX = str.maketrans({"1": "I", "l": "I", "|": "I", "!": "I", "0": "O"})


@dataclass
class DetectedField:
    key: str
    label: str
    value_text: str
    value_boxes: list[OcrBox] = field(default_factory=list)
    label_box: OcrBox | None = None
    from_label: bool = True  # False jika ditemukan tanpa label (mis. NIK yatim)

    @property
    def quads(self) -> list[tuple[Point, Point, Point, Point]]:
        return [b.quad for b in self.value_boxes]

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        boxes = [b.bbox for b in self.value_boxes]
        return (
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        )

    @property
    def confidence(self) -> float:
        return min((b.confidence for b in self.value_boxes), default=0.0)


def _norm_label(text: str) -> str:
    return re.sub(r"[^A-Z]", "", text.translate(_LABEL_CHAR_FIX).upper())


def match_label(text: str) -> tuple[str, int] | None:
    """Cocokkan awal teks dengan label.

    Mengembalikan ``(key, n)`` dengan ``n`` = jumlah karakter asli yang termasuk label (sebelum
    titik dua/nilai), atau ``None`` jika bukan label.
    """
    head, colon, _ = text.translate(_COLON_TO_ASCII).partition(":")
    candidates = [head] if colon else [text]
    best: tuple[float, str, int] | None = None
    for cand in candidates:
        norm = _norm_label(cand)
        if not norm:
            continue
        for key, (_, aliases) in LABELS.items():
            for alias in aliases:
                ratio = SequenceMatcher(None, norm, alias).ratio()
                if ratio >= LABEL_MIN_RATIO and (best is None or ratio > best[0]):
                    best = (ratio, key, len(cand))
    if best is None:
        return None
    return best[1], best[2]


def _skew_angle(boxes: list[OcrBox]) -> float:
    angles = []
    for b in boxes:
        (x0, y0), (x1, y1) = b.quad[0], b.quad[1]
        if x1 - x0 > 30:
            angles.append(math.atan2(y1 - y0, x1 - x0))
    return statistics.median(angles) if angles else 0.0


@dataclass
class _Box:
    box: OcrBox
    u0: float
    u1: float
    v: float
    h: float


def _project(boxes: list[OcrBox], angle: float) -> list[_Box]:
    c, s = math.cos(-angle), math.sin(-angle)
    out = []
    for b in boxes:
        us = [x * c - y * s for x, y in b.quad]
        vs = [x * s + y * c for x, y in b.quad]
        out.append(_Box(b, min(us), max(us), (min(vs) + max(vs)) / 2, max(vs) - min(vs)))
    return out


def _split_box(box: OcrBox, n_label_chars: int) -> OcrBox | None:
    """Potong kotak gabungan ``label : nilai`` dan kembalikan bagian nilainya."""
    text = box.text
    rest = text[n_label_chars:]
    stripped = rest.lstrip(" " + COLONS)
    if not stripped.strip():
        return None
    start = len(text) - len(stripped)
    t = start / max(len(text), 1)
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = box.quad
    top = (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    bottom = (x3 + (x2 - x3) * t, y3 + (y2 - y3) * t)
    return OcrBox(stripped.strip(), box.confidence, (top, (x1, y1), (x2, y2), bottom))


def _clean_value(text: str) -> str:
    return text.strip().lstrip(COLONS + ";").strip()


def detect_fields(result: OcrResult, today: date | None = None) -> list[DetectedField]:
    """Deteksi kolom KTP dari hasil OCR. Urutan keluaran mengikuti posisi di kartu."""
    boxes = [b for b in result.boxes if b.text.strip()]
    if not boxes:
        return []
    angle = _skew_angle(boxes)
    projected = _project(boxes, angle)
    line_h = statistics.median(p.h for p in projected)
    text_width = max(p.u1 for p in projected) - min(p.u0 for p in projected)
    first_gap = max(MAX_FIRST_GAP_LINES * line_h, MAX_FIRST_GAP_WIDTH * text_width)

    labels: list[tuple[_Box, str, OcrBox | None]] = []
    used: set[int] = set()
    for i, pb in enumerate(projected):
        m = match_label(pb.box.text)
        if m is None:
            continue
        key, n = m
        if any(k == key for _, k, _ in labels):
            continue  # label ganda: ambil yang pertama (paling atas sesuai urutan OCR)
        labels.append((pb, key, _split_box(pb.box, n)))
        used.add(i)

    fields: list[DetectedField] = []
    for pb, key, inline_value in labels:
        value_boxes: list[OcrBox] = [inline_value] if inline_value else []
        h = pb.h
        row = sorted(
            (
                (j, other)
                for j, other in enumerate(projected)
                if j not in used
                and other.u0 > pb.u1 - h * 0.5
                and abs(other.v - pb.v) <= ROW_TOLERANCE * max(h, other.h)
            ),
            key=lambda t: t[1].u0,
        )
        edge = pb.u1
        for j, other in row:
            limit = MAX_GAP_LINES * line_h if value_boxes else first_gap
            if other.u0 - edge > limit:
                break
            value_boxes.append(other.box)
            used.add(j)
            edge = other.u1
        if not value_boxes:
            continue
        text = _clean_value(" ".join(b.text for b in value_boxes))
        if key == "nik":
            niks = find_niks(text, today=today)
            if niks:
                text = niks[0].info.nik
        fields.append(DetectedField(key, LABELS[key][0], text, value_boxes, pb.box))

    # NIK yang tidak terikat label tetap harus disensor.
    known = {f.value_text for f in fields if f.key == "nik"}
    for pb in projected:
        for m in find_niks(pb.box.text, today=today):
            if m.info.nik not in known:
                fields.append(DetectedField("nik", "NIK", m.info.nik, [pb.box], None, False))
                known.add(m.info.nik)

    order = {key: i for i, key in enumerate(LABELS)}
    fields.sort(key=lambda f: (order.get(f.key, 99), f.bbox[1]))
    return fields


def field_map(fields: list[DetectedField]) -> dict[str, DetectedField]:
    """Kolom pertama per key, untuk akses cepat ``fm["nama"].value_text``."""
    out: dict[str, DetectedField] = {}
    for f in fields:
        out.setdefault(f.key, f)
    return out
