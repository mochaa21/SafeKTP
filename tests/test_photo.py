"""Tes deteksi & sensor pas foto. Wajah di sini KARTUN gambaran kode, bukan foto orang."""

import random
from datetime import date

import pytest

pytest.importorskip("cv2")

from make_synthetic_ktp import AUGMENTATIONS, generate, render_ktp
from safektp.detect.fields import detect_fields
from safektp.detect.photo import _layout_region, detect_faces, find_photo_regions
from safektp.ocr.engine import OcrBox, OcrResult
from safektp.pipeline import Analysis, build_plan, face_leaks, render
from safektp.presets import PHOTO_KEY, PRESETS, get_preset
from safektp.redact.boxes import Mode
from synthetic_faces import draw_face

TODAY = date(2026, 12, 19)


def coverage(region, box) -> float:
    x0, y0, x1, y1 = box
    a0, b0, a1, b1 = region
    ix = max(0, min(x1, a1) - max(x0, a0))
    iy = max(0, min(y1, b1) - max(y0, b0))
    return ix * iy / ((x1 - x0) * (y1 - y0))


@pytest.mark.parametrize("seed", range(5))
def test_cartoon_face_detected(seed: int) -> None:
    face = draw_face((200, 260), random.Random(seed))
    faces = detect_faces(face)
    assert len(faces) == 1 and faces[0][4] > 0.6


def test_silhouette_has_no_face() -> None:
    img, _ = render_ktp(0, photo="silhouette")
    assert detect_faces(img) == []


@pytest.mark.parametrize("kinds", [[], ["dark"], ["blur"], ["lowres"]])
def test_region_covers_photo_and_not_fields(kinds: list[str]) -> None:
    for seed in range(7000, 7005):
        img, rec = generate(seed, kinds)
        regions = find_photo_regions(img)
        assert len(regions) == 1 and regions[0].source == "face"
        assert coverage(regions[0].bbox, rec.photo_box) > 0.95
        for f in rec.fields:
            assert coverage(regions[0].bbox, f.value_box) == 0, f.key


def test_rotated_card_face_found() -> None:
    hits = sum(bool(find_photo_regions(generate(s, ["rotate"])[0])) for s in range(7100, 7105))
    assert hits == 5


def test_region_stops_above_issue_text() -> None:
    img, _rec = generate(7200)
    issue = OcrBox.from_rect("SAMPEL", 0.9, 778, 431, 871, 454)
    region = find_photo_regions(img, [], OcrResult("x", [issue]))[0]
    assert region.bbox[3] <= 431


def _gt_ocr(rec) -> OcrResult:
    boxes = []
    for f in rec.fields:
        boxes.append(OcrBox.from_rect(f.label, 0.9, *f.label_box))
        _, y0, x1, y1 = f.value_box
        boxes.append(OcrBox.from_rect(f": {f.value}", 0.9, 250, y0, x1, y1))
    boxes.append(OcrBox.from_rect("SAMPEL", 0.9, 778, 431, 871, 454))
    return OcrResult("gt", boxes)


def test_layout_fallback_when_no_face() -> None:
    img, rec = render_ktp(3, photo="silhouette")
    ocr = _gt_ocr(rec)
    fields = detect_fields(ocr, today=TODAY)
    regions = find_photo_regions(img, fields, ocr)
    assert [r.source for r in regions] == ["layout"]
    assert coverage(regions[0].bbox, rec.photo_box) > 0.8
    for f in rec.fields:
        assert coverage(regions[0].bbox, f.value_box) < 0.05, f.key
    assert _layout_region([], ocr, img.size) is None


def test_presets_photo() -> None:
    assert PHOTO_KEY in PRESETS["maksimal"].redact_keys
    assert PHOTO_KEY not in PRESETS["kyc"].redact_keys
    assert get_preset("kustom", {"nik", PHOTO_KEY}).redact_keys == {"nik", PHOTO_KEY}


def test_plan_render_and_face_leak() -> None:
    img, rec = generate(7300)
    ocr = _gt_ocr(rec)
    fields = detect_fields(ocr, today=TODAY)
    analysis = Analysis(ocr, fields, find_photo_regions(img, fields, ocr))
    plan = build_plan(analysis, PRESETS["maksimal"], Mode.BLACK)
    photo_boxes = [b for b in plan.boxes if b.key == PHOTO_KEY]
    assert len(photo_boxes) == 1 and photo_boxes[0].enabled
    assert face_leaks(render(img, plan).redacted) == []
    kyc = build_plan(analysis, PRESETS["kyc"], Mode.BLACK)
    assert not next(b for b in kyc.boxes if b.key == PHOTO_KEY).enabled
    leaks = face_leaks(render(img, kyc).redacted)
    assert leaks and leaks[0].critical and leaks[0].kind == "face"


@pytest.mark.parametrize("mode", [Mode.BLUR, Mode.PIXELATE])
def test_blur_and_pixelate_hide_face(mode: Mode) -> None:
    img, rec = generate(7400)
    ocr = _gt_ocr(rec)
    fields = detect_fields(ocr, today=TODAY)
    analysis = Analysis(ocr, fields, find_photo_regions(img, fields, ocr))
    plan = build_plan(analysis, get_preset("kustom", {PHOTO_KEY}), mode)
    assert face_leaks(render(img, plan).redacted) == []


@pytest.mark.parametrize("kind", AUGMENTATIONS)
def test_generator_photo_box_recorded(kind: str) -> None:
    _, rec = generate(1, [kind])
    assert rec.photo == "face" and rec.photo_box == (770, 150, 970, 410)
