"""Alur utama SafeKTP, dipakai CLI dan GUI.

    analyze()  -> OCR + deteksi kolom pada gambar asli
    build_plan() -> kotak sensor sesuai preset (bisa diedit pengguna)
    render()   -> sensor + watermark, hasil diratakan
    verify()   -> OCR ulang hasil, cari NIK/teks yang masih terbaca

Semua berjalan lokal. Gambar asli tidak pernah ditulis ke output.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from PIL import Image

from safektp.detect.fields import DetectedField, detect_fields, match_label
from safektp.detect.photo import (
    FaceDetectorUnavailable,
    PhotoRegion,
    detect_faces,
    find_photo_regions,
)
from safektp.doc_kk import TABLE_KEY, estimate_table_area
from safektp.doctypes import AUTO, KTP, DocType, detect_doctype, get_doctype
from safektp.ocr.engine import OcrBox, OcrEngine, OcrResult
from safektp.presets import PHOTO_KEY, Preset
from safektp.redact.boxes import (
    Mode,
    PadSpec,
    RedactBox,
    RedactPlan,
    boxes_from_fields,
    expand_quad,
)
from safektp.redact.render import apply_redactions
from safektp.redact.verify import Leak, VerifyReport, find_leaks
from safektp.redact.watermark import apply_watermark

OTHER_TEXT_KEY = "teks_lain"


@dataclass
class Analysis:
    ocr: OcrResult
    fields: list[DetectedField]
    photos: list[PhotoRegion] = field(default_factory=list)
    doc: DocType = KTP

    @property
    def missing_ids(self) -> list[str]:
        """Key nomor identitas dokumen ini yang tidak terdeteksi (mis. NIK anggota KK).

        Pada KK yang kolom NIK-nya tidak dikenali, NIK dianggap tidak lengkap walau ada satu dua
        yang kebetulan terbaca.
        """
        found = {f.key for f in self.fields if f.value_text}
        if self.table_estimated and not any(f.key == "nik" and f.exact for f in self.fields):
            found.discard("nik")
        return [k for k in self.doc.id_keys if k not in found]

    @property
    def table_estimated(self) -> bool:
        """True bila tabel KK tidak dikenali lengkap dan areanya hanya diperkirakan."""
        return any(f.key == TABLE_KEY for f in self.fields)

    def redact_keys(self, preset: Preset) -> set[str]:
        """Key yang disensor untuk dokumen ini menurut preset.

        Perkiraan area tabel ikut disensor bila ada kolom tabel yang harus disensor, karena letak
        masing-masing kolomnya tidak diketahui.
        """
        keys = set(preset.redact_keys)
        if self.table_estimated and keys & set(self.doc.extra_keys):
            keys.add(TABLE_KEY)
        return keys

    def table_covered(self, preset: Preset) -> bool:
        """True bila area tabel KK ditutup sebagai perkiraan pada preset ini."""
        return self.table_estimated and TABLE_KEY in self.redact_keys(preset)

    def other_text_boxes(self) -> list[OcrBox]:
        """Kotak teks yang bukan label dan bukan nilai kolom (kop, tempat terbit, dst)."""
        taken = {id(b) for f in self.fields for b in f.value_boxes}
        taken |= {id(f.label_box) for f in self.fields if f.label_box is not None}
        out = []
        for b in self.ocr.boxes:
            if id(b) in taken:
                continue
            if match_label(b.text, self.doc.labels) is not None:
                continue
            out.append(b)
        return out


@dataclass
class Rendered:
    redacted: Image.Image  # sebelum watermark (untuk verifikasi yang lebih ketat)
    final: Image.Image


def analyze(
    engine: OcrEngine,
    image: Image.Image,
    today: date | None = None,
    *,
    detect_photo: bool = True,
    doc: str | DocType = AUTO,
) -> Analysis:
    """OCR + deteksi kolom. ``doc``: jenis dokumen (``"auto"`` = tebak dari teks)."""
    return analyze_ocr(engine.recognize(image), image, today, detect_photo=detect_photo, doc=doc)


def analyze_ocr(
    result: OcrResult,
    image: Image.Image,
    today: date | None = None,
    *,
    detect_photo: bool = True,
    doc: str | DocType = AUTO,
) -> Analysis:
    """Seperti :func:`analyze` tetapi memakai hasil OCR yang sudah ada (ganti jenis dokumen)."""
    if isinstance(doc, str):
        doc = detect_doctype([b.text for b in result.boxes]) if doc == AUTO else get_doctype(doc)
    fields = detect_fields(result, today=today, doc=doc)
    if doc.key == "kk" and (table := estimate_table_area(fields, result.boxes, image.size)):
        fields.append(table)
    photos = (
        find_photo_regions(image, fields, result, use_layout_fallback=doc.photo_layout_fallback)
        if detect_photo
        else []
    )
    return Analysis(result, fields, photos, doc)


def build_plan(analysis: Analysis, preset: Preset, mode: Mode = Mode.BLACK) -> RedactPlan:
    boxes = boxes_from_fields(analysis.fields, analysis.redact_keys(preset), mode)
    pad = PadSpec()
    for b in analysis.other_text_boxes():
        rb = RedactBox(b.quad, mode, preset.redact_other_text, OTHER_TEXT_KEY, "Teks lain")
        h = rb.height
        rb.quad = expand_quad(rb.quad, max(pad.min_px, h * pad.x), max(pad.min_px, h * pad.y))
        boxes.append(rb)
    for photo in analysis.photos:
        label = "Foto wajah" if photo.source == "face" else "Foto wajah (perkiraan)"
        boxes.append(RedactBox(photo.quad, mode, PHOTO_KEY in preset.redact_keys, PHOTO_KEY, label))
    return RedactPlan(boxes)


def render(
    image: Image.Image,
    plan: RedactPlan,
    watermark: str | None = None,
    watermark_opacity: float = 0.35,
) -> Rendered:
    redacted = apply_redactions(image, plan.boxes)
    final = (
        apply_watermark(redacted, watermark, opacity=watermark_opacity) if watermark else redacted
    )
    return Rendered(redacted, final)


def face_leaks(image: Image.Image) -> list[Leak]:
    """Wajah yang masih terdeteksi setelah sensor = kebocoran kritis."""
    try:
        faces = detect_faces(image)
    except FaceDetectorUnavailable:
        return []
    return [
        Leak("face", f"skor {score:.2f}", (x0, y0, x1, y1), PHOTO_KEY)
        for x0, y0, x1, y1, score in faces
    ]


@dataclass
class Verification:
    pre_watermark: VerifyReport
    final: VerifyReport
    leaks: list[Leak] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.leaks

    @property
    def critical(self) -> bool:
        return any(leak.critical for leak in self.leaks)

    def summary(self) -> str:
        return VerifyReport(self.leaks).summary()


def verify(
    engine: OcrEngine,
    rendered: Rendered,
    analysis: Analysis,
    plan: RedactPlan,
    today: date | None = None,
    expected_keys: set[str] | frozenset[str] | None = None,
) -> Verification:
    """OCR ulang hasil (sebelum dan sesudah watermark) dan gabungkan kebocorannya.

    ``expected_keys``: kolom yang menurut preset harus tersembunyi. Ikut diperiksa walau
    kotaknya dihapus/dimatikan pengguna, supaya kelalaian saat mengedit tetap ketahuan.
    """
    redacted_keys = {b.key for b in plan.active} | set(expected_keys or ())
    secrets = [f for f in analysis.fields if f.key in redacted_keys]
    check_nik = "nik" in redacted_keys
    reports = []
    images = [rendered.redacted]
    if rendered.final is not rendered.redacted:
        images.append(rendered.final)
    for img in images:
        res = engine.recognize(img)
        reports.append(VerifyReport(find_leaks(res, secrets, today, check_nik=check_nik), res))
    if PHOTO_KEY in redacted_keys:
        reports[0].leaks.extend(face_leaks(rendered.redacted))
    seen: set[tuple[str, str]] = set()
    leaks = []
    for rep in reports:
        for leak in rep.leaks:
            if (leak.kind, leak.text) not in seen:
                seen.add((leak.kind, leak.text))
                leaks.append(leak)
    return Verification(reports[0], reports[-1], leaks)
