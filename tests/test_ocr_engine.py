"""Tes abstraksi OCR. Tes integrasi otomatis dilewati jika engine tidak terpasang."""

from datetime import date

import numpy as np
import pytest
from PIL import Image, ImageDraw

from make_synthetic_ktp import render_ktp
from safektp.detect.nik import find_niks
from safektp.ocr.engine import (
    EngineUnavailable,
    OcrBox,
    OcrEngine,
    OcrResult,
    get_engine,
    to_bgr_array,
)


def test_bbox_from_quad() -> None:
    box = OcrBox("NIK", 0.9, ((10, 22), (50.4, 20), (51, 40.6), (9.8, 41)))
    assert box.bbox == (9, 20, 51, 41)
    assert OcrBox.from_rect("a", 1.0, 1, 2, 3, 4).bbox == (1, 2, 3, 4)


def test_lines_grouping_and_text() -> None:
    res = OcrResult(
        "fake",
        [
            OcrBox.from_rect("SITI", 1, 268, 170, 330, 192),
            OcrBox.from_rect("Nama", 1, 30, 172, 90, 194),
            OcrBox.from_rect("NIK", 1, 30, 120, 95, 150),
            OcrBox.from_rect("9901012409970001", 1, 268, 118, 600, 152),
        ],
    )
    assert res.text == "NIK 9901012409970001\nNama SITI"


def test_to_bgr_array_variants() -> None:
    img = Image.new("RGB", (4, 3), (255, 0, 0))
    bgr = to_bgr_array(img)
    assert bgr.shape == (3, 4, 3) and tuple(bgr[0, 0]) == (0, 0, 255)
    assert to_bgr_array(np.zeros((3, 4), np.uint8)).shape == (3, 4, 3)
    assert to_bgr_array(np.zeros((3, 4, 4), np.uint8)).shape == (3, 4, 3)


class FakeEngine(OcrEngine):
    name = "fake"

    def _run(self, bgr):
        return [OcrBox.from_rect("  ", 0.1, 0, 0, 1, 1), OcrBox.from_rect("halo", 0.9, 0, 0, 5, 5)]


def test_recognize_filters_empty_and_records_size() -> None:
    res = FakeEngine().recognize(Image.new("RGB", (20, 10)))
    assert [b.text for b in res.boxes] == ["halo"]
    assert res.image_size == (20, 10)
    assert res.engine == "fake" and res.elapsed >= 0


def test_unknown_engine() -> None:
    with pytest.raises(ValueError, match="tidak dikenal"):
        get_engine("tidak-ada")


def _engine_or_skip(name: str) -> OcrEngine:
    try:
        return get_engine(name)
    except EngineUnavailable as e:
        pytest.skip(f"{name} tidak tersedia: {e}")


@pytest.mark.ocr
@pytest.mark.parametrize("name", ["rapidocr", "easyocr", "tesseract"])
def test_engine_reads_synthetic_nik(name: str) -> None:
    engine = _engine_or_skip(name)
    img, rec = render_ktp(0)
    res = engine.recognize(img)
    assert res.boxes
    found = [m.info.nik for m in find_niks(res.text, today=date(2026, 12, 19))]
    assert rec.nik in found, res.text
    nik_box = rec.fields[0].value_box
    hit = [b for b in res.boxes if rec.nik in b.text.replace(" ", "")]
    assert hit, "kotak NIK tidak ditemukan"
    x0, y0, x1, y1 = hit[0].bbox
    # kotak OCR harus tumpang tindih dengan kotak ground truth
    assert x0 < nik_box[2] and nik_box[0] < x1 and y0 < nik_box[3] and nik_box[1] < y1


@pytest.mark.ocr
def test_large_image_search_is_capped_then_restored() -> None:
    from safektp.ocr.engine import RapidOcrEngine

    try:
        engine = RapidOcrEngine()
    except EngineUnavailable as e:
        pytest.skip(str(e))
    assert engine._resize is not None  # kalau RapidOCR berubah, pembatasan ini hilang diam-diam
    small = engine._default_limit
    big = Image.new("RGB", (4000, 3000), "white")
    ImageDraw.Draw(big).text((1500, 1400), "NIK 9901012409970001", fill="black", font_size=90)
    result = engine.recognize(big)
    assert "9901012409970001" in result.text.replace(" ", "")
    x0, y0, x1, y1 = result.boxes[-1].bbox  # koordinat tetap milik gambar asli
    assert 1400 < x0 < x1 < 2700 and 1350 < y0 < y1 < 1560
    assert engine._resize.limit_side_len == 2560
    engine.recognize(big.resize((800, 600)))
    assert (engine._resize.limit_type, engine._resize.limit_side_len) == small
