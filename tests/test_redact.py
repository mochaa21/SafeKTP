"""Tes sensor, watermark, dan pembersihan metadata pada KTP sintetis."""

from datetime import date

import numpy as np
import pytest
from PIL import Image, PngImagePlugin

from make_synthetic_ktp import render_ktp
from safektp.detect.fields import DetectedField
from safektp.ocr.engine import OcrBox
from safektp.redact.boxes import Mode, RedactBox, RedactPlan, boxes_from_fields, expand_quad
from safektp.redact.metadata import load_image, save_clean, strip_metadata
from safektp.redact.render import apply_redactions
from safektp.redact.watermark import apply_watermark, watermark_text


@pytest.fixture
def card():
    return render_ktp(0)


def nik_box(rec, mode=Mode.BLACK) -> RedactBox:
    x0, y0, x1, y1 = rec.fields[0].value_box
    return RedactBox.from_rect(x0 - 4, y0 - 4, x1 + 4, y1 + 4, mode=mode, key="nik")


def test_black_box_is_solid_and_rest_untouched(card) -> None:
    img, rec = card
    box = nik_box(rec)
    out = apply_redactions(img, [box])
    x0, y0, x1, y1 = box.bbox
    region = np.asarray(out)[y0 + 1 : y1 - 1, x0 + 1 : x1 - 1]
    assert region.max() == 0
    a, b = np.asarray(img).copy(), np.asarray(out).copy()
    a[y0 : y1 + 1, x0 : x1 + 1] = 0
    b[y0 : y1 + 1, x0 : x1 + 1] = 0
    assert np.array_equal(a, b)
    # gambar asli tidak berubah
    assert np.asarray(img)[y0 + 5, x0 + 5].max() > 0


@pytest.mark.parametrize("mode", [Mode.BLUR, Mode.PIXELATE])
def test_blur_and_pixelate_destroy_detail(card, mode: Mode) -> None:
    img, rec = card
    box = nik_box(rec, mode)
    out = apply_redactions(img, [box])
    x0, y0, x1, y1 = box.bbox
    before = np.asarray(img.convert("L"), dtype=float)[y0:y1, x0:x1]
    after = np.asarray(out.convert("L"), dtype=float)[y0:y1, x0:x1]
    # detail tepi huruf (gradien horizontal) harus hampir hilang
    grad = lambda a: np.abs(np.diff(a, axis=1)).mean()  # noqa: E731
    assert grad(after) < grad(before) * 0.35


def test_disabled_box_ignored(card) -> None:
    img, rec = card
    box = nik_box(rec)
    box.enabled = False
    assert apply_redactions(img, [box]).tobytes() == img.convert("RGB").tobytes()


def test_box_outside_image_is_safe(card) -> None:
    img, _ = card
    out = apply_redactions(
        img, [RedactBox.from_rect(-50, -50, 10, 10), RedactBox.from_rect(5000, 5000, 6000, 6000)]
    )
    assert out.size == img.size
    assert np.asarray(out)[0:9, 0:9].max() == 0


def test_rotated_quad_polygon(card) -> None:
    img, _ = card
    quad = ((100, 100), (300, 140), (292, 180), (92, 140))
    out = np.asarray(apply_redactions(img, [RedactBox(quad)]))
    assert out[140, 196].max() == 0  # tengah poligon
    assert out[102, 290].max() > 0  # pojok bbox di luar poligon tidak ikut hitam


def test_expand_quad_axis_aligned() -> None:
    q = ((10, 10), (20, 10), (20, 20), (10, 20))
    assert expand_quad(q, 2, 1) == ((8, 9), (22, 9), (22, 21), (8, 21))


def test_boxes_from_fields_enabled_by_keys() -> None:
    fields = [
        DetectedField("nik", "NIK", "x", [OcrBox.from_rect("x", 1, 100, 100, 400, 130)]),
        DetectedField("agama", "Agama", "y", [OcrBox.from_rect("y", 1, 100, 200, 200, 220)]),
    ]
    boxes = boxes_from_fields(fields, keys={"nik"})
    assert [(b.key, b.enabled) for b in boxes] == [("nik", True), ("agama", False)]
    x0, y0, x1, y1 = boxes[0].bbox
    assert x0 < 100 and y0 < 100 and x1 > 400 and y1 > 130  # diberi padding


def test_plan_json_roundtrip() -> None:
    plan = RedactPlan(
        [RedactBox.from_rect(1, 2, 3, 4, mode=Mode.PIXELATE, key="nama", enabled=False)]
    )
    again = RedactPlan.from_dict(plan.to_dict())
    assert again.to_dict() == plan.to_dict()
    assert again.active == []


def test_watermark(card) -> None:
    img, _ = card
    text = watermark_text("KYC Bank Contoh", date(2026, 12, 19))
    assert text == "Untuk keperluan: KYC Bank Contoh - 19-12-2026"
    out = apply_watermark(img, text)
    assert out.size == img.size and out.mode == "RGB"
    diff = np.abs(np.asarray(out, dtype=int) - np.asarray(img.convert("RGB"), dtype=int))
    changed = (diff.sum(axis=2) > 30).mean()
    assert 0.03 < changed < 0.6  # tersebar, tapi tidak menutupi seluruh kartu


def _exif_with_gps() -> Image.Exif:
    exif = Image.Exif()
    exif[0x010F] = "KameraContoh"  # Make
    exif[0x0110] = "Model X"  # Model
    exif[0x0112] = 6  # Orientation: putar 90 derajat
    exif[0x8825] = {1: "S", 2: (6.0, 10.0, 0.0), 3: "E", 4: (106.0, 49.0, 0.0)}  # GPS
    return exif


def test_load_applies_orientation_and_strips_exif(tmp_path, card) -> None:
    img, _ = card
    src = tmp_path / "foto.jpg"
    img.save(src, "JPEG", exif=_exif_with_gps())
    with Image.open(src) as raw:
        assert raw.getexif().get(0x010F) == "KameraContoh"
    loaded = load_image(src)
    assert loaded.size == (img.height, img.width)  # sudah diputar sesuai orientasi
    assert not loaded.info and not loaded.getexif()


@pytest.mark.parametrize("suffix", [".jpg", ".png"])
def test_save_clean_has_no_metadata(tmp_path, card, suffix: str) -> None:
    img, _ = card
    dirty = img.copy()
    dirty.info["comment"] = b"rahasia"
    out = save_clean(dirty, tmp_path / f"hasil{suffix}")
    with Image.open(out) as im:
        assert not im.getexif()
        assert "exif" not in im.info and "icc_profile" not in im.info
        assert "comment" not in im.info
        assert im.mode == "RGB"


def test_png_text_chunks_removed(tmp_path, card) -> None:
    img, _ = card
    meta = PngImagePlugin.PngInfo()
    meta.add_text("Author", "Orang Fiktif")
    src = tmp_path / "in.png"
    img.save(src, pnginfo=meta)
    out = save_clean(load_image(src), tmp_path / "out.png")
    with Image.open(out) as im:
        assert "Author" not in im.info


def test_strip_metadata_flattens_alpha() -> None:
    rgba = Image.new("RGBA", (4, 4), (10, 20, 30, 128))
    assert strip_metadata(rgba).mode == "RGB"


def test_unsupported_output(tmp_path, card) -> None:
    with pytest.raises(ValueError):
        save_clean(card[0], tmp_path / "x.gif")


def test_watermark_covers_whole_large_image() -> None:
    img = Image.new("RGB", (3000, 1200), "white")
    out = np.asarray(apply_watermark(img, "Untuk keperluan: UJI")).min(axis=2) < 250
    assert out.shape == (1200, 3000)
    # setiap petak gambar terkena watermark, termasuk pojok
    for y in range(0, 1200, 300):
        for x in range(0, 3000, 500):
            assert out[y : y + 300, x : x + 500].any(), (x, y)
