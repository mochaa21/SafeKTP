"""Validasi, parsing, dan koreksi salah baca OCR untuk NIK (Nomor Induk Kependudukan).

Struktur 16 digit: ``PP KK CC DDMMYY SSSS``

- ``PP``  kode provinsi
- ``KK``  kode kabupaten/kota
- ``CC``  kode kecamatan
- ``DDMMYY`` tanggal lahir; untuk perempuan ``DD`` ditambah 40
- ``SSSS`` nomor urut (mulai 0001)

Modul ini dipakai untuk memastikan deretan angka hasil OCR memang NIK (supaya disensor), dan
untuk memperbaiki salah baca umum seperti ``O`` -> ``0`` atau ``I``/``l`` -> ``1``.
Tidak ada pencocokan ke basis data mana pun: validasi murni berdasarkan format.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

NIK_LENGTH = 16

# Kode provinsi Kemendagri. Hanya dipakai untuk penanda "provinsi dikenal".
PROVINCES: dict[str, str] = {
    "11": "Aceh",
    "12": "Sumatera Utara",
    "13": "Sumatera Barat",
    "14": "Riau",
    "15": "Jambi",
    "16": "Sumatera Selatan",
    "17": "Bengkulu",
    "18": "Lampung",
    "19": "Kepulauan Bangka Belitung",
    "21": "Kepulauan Riau",
    "31": "DKI Jakarta",
    "32": "Jawa Barat",
    "33": "Jawa Tengah",
    "34": "DI Yogyakarta",
    "35": "Jawa Timur",
    "36": "Banten",
    "51": "Bali",
    "52": "Nusa Tenggara Barat",
    "53": "Nusa Tenggara Timur",
    "61": "Kalimantan Barat",
    "62": "Kalimantan Tengah",
    "63": "Kalimantan Selatan",
    "64": "Kalimantan Timur",
    "65": "Kalimantan Utara",
    "71": "Sulawesi Utara",
    "72": "Sulawesi Tengah",
    "73": "Sulawesi Selatan",
    "74": "Sulawesi Tenggara",
    "75": "Gorontalo",
    "76": "Sulawesi Barat",
    "81": "Maluku",
    "82": "Maluku Utara",
    "91": "Papua",
    "92": "Papua Barat",
    "93": "Papua Selatan",
    "94": "Papua Tengah",
    "95": "Papua Pegunungan",
    "96": "Papua Barat Daya",
}

# Kode provinsi yang sengaja dipakai data sintetis SafeKTP (tidak ada di dunia nyata).
SYNTHETIC_PROVINCE = "99"

# Karakter yang sering tertukar dengan angka oleh OCR.
OCR_DIGIT_MAP: dict[str, str] = {
    "O": "0",
    "o": "0",
    "Q": "0",
    "D": "0",
    "I": "1",
    "i": "1",
    "l": "1",
    "|": "1",
    "!": "1",
    "Z": "2",
    "z": "2",
    "S": "5",
    "s": "5",
    "G": "6",
    "b": "6",
    "T": "7",
    "B": "8",
    "g": "9",
}
_CONFUSABLE = re.escape("".join(OCR_DIGIT_MAP))
# Kandidat: 16 karakter angka/huruf-mirip-angka, boleh diselingi spasi tunggal,
# tidak menempel pada huruf/angka lain.
_CANDIDATE_RE = re.compile(
    rf"(?<![0-9A-Za-z])((?:[0-9{_CONFUSABLE}] ?){{15}}[0-9{_CONFUSABLE}])(?![0-9A-Za-z])"
)
# Minimal digit asli dalam kandidat supaya kata biasa tidak dianggap NIK.
MIN_REAL_DIGITS = 10


@dataclass(frozen=True)
class NikInfo:
    nik: str
    province_code: str
    regency_code: str
    district_code: str
    birth_date: date
    gender: str  # "L" atau "P"
    serial: str

    @property
    def province_name(self) -> str | None:
        return PROVINCES.get(self.province_code)

    @property
    def province_known(self) -> bool:
        return self.province_code in PROVINCES

    @property
    def is_synthetic(self) -> bool:
        return self.province_code == SYNTHETIC_PROVINCE


@dataclass
class NikResult:
    """Hasil validasi: ``info`` terisi jika valid, ``errors`` berisi alasan jika tidak."""

    raw: str
    normalized: str
    info: NikInfo | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return self.info is not None and not self.errors


def province_name(code: str) -> str | None:
    return PROVINCES.get(code)


def normalize_ocr(text: str) -> str:
    """Ganti huruf yang mirip angka (O->0, I/l->1, dst) dan buang spasi/titik/strip."""
    out = []
    for ch in text:
        if ch.isdigit():
            out.append(ch)
        elif ch in OCR_DIGIT_MAP:
            out.append(OCR_DIGIT_MAP[ch])
        elif ch in " .-_":
            continue
        else:
            out.append(ch)
    return "".join(out)


def _decode_birth(dd: int, mm: int, yy: int, today: date) -> tuple[date, str]:
    gender = "L"
    if dd > 40:
        dd -= 40
        gender = "P"
    # Abad: tahun dua digit yang lebih besar dari tahun ini dianggap 19xx.
    year = 2000 + yy if yy <= today.year % 100 else 1900 + yy
    return date(year, mm, dd), gender


def validate_nik(
    text: str,
    *,
    correct_ocr: bool = True,
    require_known_province: bool = False,
    today: date | None = None,
) -> NikResult:
    """Validasi format NIK.

    Args:
        text: teks mentah (boleh ada spasi/titik, atau salah baca OCR jika ``correct_ocr``).
        correct_ocr: terapkan :func:`normalize_ocr` sebelum validasi.
        require_known_province: tolak kode provinsi yang tidak ada di :data:`PROVINCES`.
            Default ``False`` karena data sintetis memakai kode ``99``.
        today: tanggal acuan (untuk menentukan abad dan menolak tanggal lahir di masa depan).
    """
    today = today or date.today()
    normalized = normalize_ocr(text) if correct_ocr else re.sub(r"[ .\-_]", "", text)
    res = NikResult(raw=text, normalized=normalized)

    if len(normalized) != NIK_LENGTH:
        res.errors.append(f"panjang {len(normalized)}, harus {NIK_LENGTH} digit")
        return res
    if not normalized.isdigit():
        res.errors.append("mengandung karakter bukan angka")
        return res

    prov, kab, kec = normalized[0:2], normalized[2:4], normalized[4:6]
    dd, mm, yy = int(normalized[6:8]), int(normalized[8:10]), int(normalized[10:12])
    serial = normalized[12:16]

    if prov == "00":
        res.errors.append("kode provinsi 00")
    elif require_known_province and prov not in PROVINCES:
        res.errors.append(f"kode provinsi {prov} tidak dikenal")
    if kab == "00":
        res.errors.append("kode kabupaten/kota 00")
    if kec == "00":
        res.errors.append("kode kecamatan 00")
    if serial == "0000":
        res.errors.append("nomor urut 0000")
    if not (1 <= dd <= 31 or 41 <= dd <= 71):
        res.errors.append(f"hari lahir {dd:02d} tidak valid (1-31, perempuan 41-71)")
    if not 1 <= mm <= 12:
        res.errors.append(f"bulan lahir {mm:02d} tidak valid")
    if res.errors:
        return res

    try:
        birth, gender = _decode_birth(dd, mm, yy, today)
    except ValueError:
        res.errors.append("tanggal lahir tidak ada di kalender")
        return res
    if birth > today:
        res.errors.append("tanggal lahir di masa depan")
        return res

    res.info = NikInfo(
        nik=normalized,
        province_code=prov,
        regency_code=kab,
        district_code=kec,
        birth_date=birth,
        gender=gender,
        serial=serial,
    )
    return res


def is_valid_nik(text: str, **kwargs) -> bool:
    return validate_nik(text, **kwargs).valid


def parse_nik(text: str, **kwargs) -> NikInfo:
    """Seperti :func:`validate_nik` tetapi melempar ``ValueError`` bila tidak valid."""
    res = validate_nik(text, **kwargs)
    if not res.valid or res.info is None:
        raise ValueError(f"NIK tidak valid: {'; '.join(res.errors)}")
    return res.info


@dataclass(frozen=True)
class NikMatch:
    start: int
    end: int
    raw: str
    info: NikInfo

    @property
    def corrected(self) -> bool:
        return re.sub(r"\s", "", self.raw) != self.info.nik


def find_niks(text: str, **kwargs) -> list[NikMatch]:
    """Cari semua NIK valid di dalam teks bebas (misal keluaran OCR satu baris/halaman).

    Huruf mirip angka ikut dipertimbangkan, tetapi kandidat harus berisi minimal
    :data:`MIN_REAL_DIGITS` digit asli supaya kata biasa tidak salah dianggap NIK.
    """
    matches = []
    for m in _CANDIDATE_RE.finditer(text):
        raw = m.group(1)
        if sum(ch.isdigit() for ch in raw) < MIN_REAL_DIGITS:
            continue
        res = validate_nik(raw, **kwargs)
        if res.valid and res.info is not None:
            matches.append(NikMatch(m.start(1), m.end(1), raw, res.info))
    return matches
