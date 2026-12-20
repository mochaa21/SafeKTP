"""Jenis dokumen yang didukung dan label kolomnya.

Setiap jenis dokumen punya label (dengan alias toleran salah baca OCR) dan kata kunci untuk
deteksi otomatis. Key kolom yang maknanya sama dipakai bersama antar dokumen (``nama``,
``nik``, ``alamat``, ...), sehingga preset cukup didefinisikan sekali.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

# key -> (label tampilan, alias ternormalisasi: huruf A-Z saja)
Labels = dict[str, tuple[str, tuple[str, ...]]]

KTP_LABELS: Labels = {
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


@dataclass(frozen=True)
class DocType:
    key: str
    title: str
    labels: Labels
    # Kata kunci (ternormalisasi seperti label) untuk deteksi otomatis, beserta bobotnya.
    keywords: tuple[tuple[str, float], ...] = ()
    # Key nomor identitas utama dokumen (selalu dianggap kritis jika bocor).
    id_keys: tuple[str, ...] = ("nik",)
    # Perkiraan area pas foto dari tata letak (hanya bermakna untuk tata letak KTP).
    photo_layout_fallback: bool = False
    extra_keys: dict[str, str] = field(default_factory=dict)  # key tanpa label -> tampilan
    # Aturan tambahan: fungsi(Layout) sebelum/sesudah pencocokan label (lihat detect.fields).
    # Label yang nilainya boleh berada di baris bawah (bukan di kanan), mis. "Berlaku s.d.".
    value_below: frozenset[str] = frozenset()
    pre_rules: tuple[Callable, ...] = ()
    post_rules: tuple[Callable, ...] = ()

    @property
    def keys(self) -> list[str]:
        return [*self.labels, *(k for k in self.extra_keys if k not in self.labels)]

    def display(self, key: str) -> str:
        if key in self.labels:
            return self.labels[key][0]
        return self.extra_keys.get(key, key)


KTP = DocType(
    "ktp",
    "KTP",
    KTP_LABELS,
    keywords=(
        ("KARTUTANDAPENDUDUK", 3.0),
        ("NIK", 1.0),
        ("BERLAKUHINGGA", 1.0),
        ("KELDESA", 1.0),
        ("STATUSPERKAWINAN", 1.0),
    ),
    photo_layout_fallback=True,
)

DOCTYPES: dict[str, DocType] = {"ktp": KTP}
DEFAULT_DOCTYPE = "ktp"
AUTO = "auto"


def register(doc: DocType) -> DocType:
    DOCTYPES[doc.key] = doc
    return doc


def get_doctype(key: str) -> DocType:
    try:
        return DOCTYPES[key]
    except KeyError as e:
        raise ValueError(
            f"jenis dokumen tidak dikenal: {key!r}; pilihan: {sorted(DOCTYPES)}"
        ) from e


def all_keys() -> dict[str, str]:
    """Semua key kolom dari semua dokumen -> label tampilan (yang pertama ditemukan)."""
    out: dict[str, str] = {}
    for doc in DOCTYPES.values():
        for k in doc.keys:
            out.setdefault(k, doc.display(k))
    return out


_LABEL_CHAR_FIX = str.maketrans({"1": "I", "l": "I", "|": "I", "!": "I", "0": "O"})


def norm_text(text: str) -> str:
    """Huruf A-Z saja, dengan koreksi salah baca umum (``NlK`` -> ``NIK``)."""
    return re.sub(r"[^A-Z]", "", text.translate(_LABEL_CHAR_FIX).upper())


def detect_doctype(texts: list[str]) -> DocType:
    """Tebak jenis dokumen dari teks OCR. KTP jika tidak ada petunjuk yang lebih kuat."""
    joined = norm_text(" ".join(texts))
    per_box = [norm_text(t) for t in texts]
    best, best_score = DOCTYPES[DEFAULT_DOCTYPE], 0.0
    for doc in DOCTYPES.values():
        score = 0.0
        for kw, weight in doc.keywords:
            # kata kunci pendek harus utuh satu kotak supaya tidak cocok di tengah kata lain
            hit = kw in joined if len(kw) >= 8 else any(b.startswith(kw) for b in per_box)
            score += weight if hit else 0.0
        if score > best_score:
            best, best_score = doc, score
    return best


# Daftarkan dokumen lain (modul-modul ini memanggil register()).
from safektp import doc_kk, doc_npwp, doc_sim  # noqa: E402, F401
