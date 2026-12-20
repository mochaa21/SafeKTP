"""Verifikasi pasca-sensor: jalankan OCR lagi pada hasil dan cari data yang masih terbaca.

Tiga jenis kebocoran:

- ``nik``          : NIK valid (16 digit) masih terbaca -> KRITIS.
- ``nik_partial``  : potongan >= 6 digit berturut-turut dari NIK asli masih terbaca.
- ``value``        : nilai kolom yang seharusnya disensor (nama, alamat, ...) masih terbaca.

Verifikasi sebaiknya dijalankan pada gambar SEBELUM watermark (watermark bisa membuat OCR
melewatkan sisa teks sehingga hasil tampak aman padahal tidak) dan juga pada hasil akhir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher

from PIL import Image

from safektp.detect.fields import COLONS, DetectedField
from safektp.detect.nik import find_niks, normalize_ocr
from safektp.ocr.engine import OcrEngine, OcrResult

PARTIAL_NIK_DIGITS = 6
VALUE_SIMILARITY = 0.8
# Nilai pendek ("A", "WNI", "O") terlalu umum untuk dicocokkan dengan aman.
MIN_VALUE_LEN = 4

NUMBER_KEYS = frozenset({"no_sim", "npwp", "no_kk"})


@dataclass(frozen=True)
class Leak:
    kind: str  # "nik" | "nik_partial" | "number" | "face" | "value"
    text: str
    bbox: tuple[int, int, int, int]
    key: str = ""

    @property
    def critical(self) -> bool:
        return self.kind in ("nik", "nik_partial", "face", "number")


@dataclass
class VerifyReport:
    leaks: list[Leak] = field(default_factory=list)
    ocr: OcrResult | None = None

    @property
    def ok(self) -> bool:
        return not self.leaks

    @property
    def critical(self) -> bool:
        return any(leak.critical for leak in self.leaks)

    def summary(self) -> str:
        if self.ok:
            return "AMAN: tidak ada nomor identitas, wajah, atau data tersensor yang terbaca ulang."
        lines = ["PERINGATAN: data sensitif masih terbaca setelah sensor!"]
        for leak in self.leaks:
            label = {
                "nik": "NIK",
                "nik_partial": "potongan NIK",
                "face": "foto wajah",
                "number": f"nomor {leak.key}",
                "value": leak.key,
            }[leak.kind]
            lines.append(f"  - {label}: {leak.text!r} di {leak.bbox}")
        return "\n".join(lines)


def _overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _norm(s: str) -> str:
    return "".join(s.upper().split())


def find_leaks(
    result: OcrResult,
    secrets: list[DetectedField] | None = None,
    today: date | None = None,
    *,
    check_nik: bool = True,
) -> list[Leak]:
    """Cari kebocoran pada hasil OCR gambar yang sudah disensor.

    Args:
        result: OCR dari gambar hasil sensor.
        secrets: kolom yang seharusnya tidak terbaca lagi (kolom yang disensor).
        check_nik: laporkan NIK utuh yang terbaca. Matikan hanya jika NIK memang sengaja
            tidak disensor (mis. preset KYC yang mewajibkan NIK terlihat).
    """
    leaks: list[Leak] = []
    secrets = secrets or []
    secret_niks = {f.value_text for f in secrets if f.key == "nik"}
    # Nomor identitas lain (SIM, NPWP, KK): bocor jika potongan digitnya terbaca di mana pun.
    secret_numbers = [
        (f.key, d)
        for f in secrets
        if f.key in NUMBER_KEYS and len(d := re.sub(r"\D", "", f.value_text)) >= PARTIAL_NIK_DIGITS
    ]
    for box in result.boxes:
        text = box.text
        niks = find_niks(text, today=today) if check_nik else []
        for m in niks:
            leaks.append(Leak("nik", m.info.nik, box.bbox, "nik"))
        if niks:
            continue
        digits_runs = re.findall(r"\d+", normalize_ocr(text))
        partial = next(
            (
                run
                for run in digits_runs
                if len(run) >= PARTIAL_NIK_DIGITS
                and any(
                    run[i : i + PARTIAL_NIK_DIGITS] in nik
                    for nik in secret_niks
                    for i in range(len(run) - PARTIAL_NIK_DIGITS + 1)
                )
            ),
            None,
        )
        if partial:
            leaks.append(Leak("nik_partial", partial, box.bbox, "nik"))
            continue
        number = next(
            (
                (key, run)
                for run in re.findall(r"\d+", normalize_ocr(re.sub(r"[.\-\s]", "", text)))
                if len(run) >= PARTIAL_NIK_DIGITS
                for key, digits in secret_numbers
                if any(
                    run[i : i + PARTIAL_NIK_DIGITS] in digits
                    for i in range(len(run) - PARTIAL_NIK_DIGITS + 1)
                )
            ),
            None,
        )
        if number:
            leaks.append(Leak("number", number[1], box.bbox, number[0]))
            continue
        box_norm = _norm(text).lstrip(COLONS)
        for f in secrets:
            if f.key == "nik" or f.key in NUMBER_KEYS:
                continue
            # Nilai hanya dianggap bocor jika terbaca di lokasi kolom itu sendiri; teks mirip di
            # tempat lain (mis. kop "KAB. SAMPEL" vs kecamatan "KEC. SAMPEL") bukan kebocoran.
            if f.value_boxes and not any(_overlap(box.bbox, v.bbox) for v in f.value_boxes):
                continue
            target = _norm(f.value_text)
            if len(target) < MIN_VALUE_LEN or len(box_norm) < MIN_VALUE_LEN:
                continue
            ratio = SequenceMatcher(None, target, box_norm).ratio()
            if ratio >= VALUE_SIMILARITY or (len(target) >= 6 and target in box_norm):
                leaks.append(Leak("value", text, box.bbox, f.key))
                break
    return leaks


def verify_redaction(
    engine: OcrEngine,
    image: Image.Image,
    secrets: list[DetectedField] | None = None,
    today: date | None = None,
    *,
    check_nik: bool = True,
) -> VerifyReport:
    """OCR ulang ``image`` dan laporkan kebocoran."""
    result = engine.recognize(image)
    return VerifyReport(find_leaks(result, secrets, today, check_nik=check_nik), result)
