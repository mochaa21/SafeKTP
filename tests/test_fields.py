"""Tes deteksi kolom. Data OCR dibuat dari ground truth KTP sintetis (tanpa engine)."""

import math
from datetime import date

import pytest

from make_synthetic_ktp import generate, render_ktp
from safektp.detect.fields import LABELS, detect_fields, field_map, match_label
from safektp.ocr.engine import OcrBox, OcrResult, get_engine

TODAY = date(2026, 12, 19)


def gt_result(seed: int = 0, angle_deg: float = 0.0) -> tuple[OcrResult, object]:
    """Simulasi keluaran OCR: kotak label dan kotak ": nilai" terpisah + teks samping foto."""
    _, rec = render_ktp(seed)
    boxes = [OcrBox.from_rect("PROVINSI CONTOH SINTETIS", 0.9, 295, 21, 718, 48)]
    for f in rec.fields:
        lx0, ly0, lx1, ly1 = f.label_box
        _, vy0, vx1, vy1 = f.value_box
        boxes.append(OcrBox.from_rect(f.label, 0.9, lx0, ly0, lx1, ly1))
        boxes.append(OcrBox.from_rect(f": {f.value}", 0.9, 250, vy0, vx1, vy1))
    # tulisan tempat terbit di samping foto, sebaris dengan "Agama"
    boxes.append(OcrBox.from_rect("SINTESIS", 0.9, 778, 431, 871, 454))
    if angle_deg:
        a = math.radians(angle_deg)
        cx, cy = 506, 319

        def rot(p):
            x, y = p[0] - cx, p[1] - cy
            return (cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a))

        boxes = [OcrBox(b.text, b.confidence, tuple(rot(p) for p in b.quad)) for b in boxes]
    return OcrResult("gt", boxes), rec


@pytest.mark.parametrize("seed", range(10))
@pytest.mark.parametrize("angle", [0.0, -6.0, 6.0])
def test_all_fields_from_separate_boxes(seed: int, angle: float) -> None:
    result, rec = gt_result(seed, angle)
    fm = field_map(detect_fields(result, today=TODAY))
    assert set(fm) == set(LABELS)
    for f in rec.fields:
        assert fm[f.key].value_text == f.value, f.key
        assert fm[f.key].from_label


def test_side_text_not_included() -> None:
    result, _ = gt_result(0)
    agama = field_map(detect_fields(result, today=TODAY))["agama"]
    assert "SINTESIS" not in agama.value_text
    assert len(agama.value_boxes) == 1


def test_merged_label_and_value_box() -> None:
    box = OcrBox.from_rect("Nama : SITI RAHAYU", 0.9, 30, 166, 330, 190)
    fields = detect_fields(OcrResult("x", [box]), today=TODAY)
    assert len(fields) == 1
    f = fields[0]
    assert (f.key, f.value_text) == ("nama", "SITI RAHAYU")
    x0, _, x1, _ = f.bbox
    assert 100 < x0 < 160 and x1 == 330  # hanya bagian nilai yang dikotak


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("NIK", "nik"),
        ("NlK", "nik"),
        ("StatusPerkawinan", "status"),
        ("Tempat/Tgl Lahir", "ttl"),
        ("Tempat/TglLahir", "ttl"),
        ("Gol. Darah", "gol_darah"),
        ("Kel/Desa", "kel_desa"),
        ("Alamat ", "alamat"),
        ("Kewarganegaraan :", "kewarganegaraan"),
    ],
)
def test_match_label_fuzzy(text: str, key: str) -> None:
    m = match_label(text)
    assert m is not None and m[0] == key


@pytest.mark.parametrize(
    "text", ["SITI RAHAYU", "KEC. SINTETIS", "SEUMUR HIDUP", "WNI", ": 005/013"]
)
def test_values_are_not_labels(text: str) -> None:
    assert match_label(text) is None


def test_orphan_nik_without_label() -> None:
    nik = render_ktp(3)[1].nik
    box = OcrBox.from_rect(f":{nik}", 0.8, 250, 120, 600, 150)
    fields = detect_fields(OcrResult("x", [box]), today=TODAY)
    assert [(f.key, f.value_text, f.from_label) for f in fields] == [("nik", nik, False)]


def test_nik_value_ocr_corrected() -> None:
    nik = render_ktp(4)[1].nik
    garbled = nik.replace("0", "O").replace("1", "l")
    boxes = [
        OcrBox.from_rect("NIK", 0.7, 25, 117, 100, 154),
        OcrBox.from_rect(":" + garbled, 0.8, 251, 121, 604, 150),
    ]
    fm = field_map(detect_fields(OcrResult("x", boxes), today=TODAY))
    assert fm["nik"].value_text == nik
    assert len([f for f in detect_fields(OcrResult("x", boxes), today=TODAY)]) == 1


def test_empty() -> None:
    assert detect_fields(OcrResult("x", [])) == []


def _overlap(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


@pytest.mark.ocr
@pytest.mark.parametrize("kinds", [[], ["dark"], ["blur"], ["lowres"], ["noise"], ["rotate"]])
def test_rapidocr_field_recall(kinds: list[str]) -> None:
    try:
        engine = get_engine("rapidocr")
    except Exception as e:  # pragma: no cover
        pytest.skip(str(e))
    total = hit = nik_hit = 0
    seeds = range(2000, 2005)
    for seed in seeds:
        img, rec = generate(seed, kinds)
        fm = field_map(detect_fields(engine.recognize(img), today=TODAY))
        nik_hit += fm.get("nik") is not None and fm["nik"].value_text == rec.nik
        for f in rec.fields:
            total += 1
            d = fm.get(f.key)
            if d is None:
                continue
            if "rotate" in kinds or _overlap(d.bbox, f.value_box):
                hit += 1
    assert nik_hit == len(seeds)
    assert hit / total >= 0.95, f"recall kolom {hit}/{total}"


def test_missing_value_does_not_grab_side_text() -> None:
    result, _ = gt_result(0)
    result.boxes = [b for b in result.boxes if b.text != ": KATOLIK" and "KATOLIK" not in b.text]
    assert "agama" not in field_map(detect_fields(result, today=TODAY))


def test_fullwidth_colon_is_stripped() -> None:
    boxes = [
        OcrBox.from_rect("Alamat", 0.9, 27, 303, 103, 326),
        OcrBox.from_rect("\uff1aJL. CONTOH NO. 5", 0.9, 249, 304, 540, 324),
    ]
    fm = field_map(detect_fields(OcrResult("x", boxes), today=TODAY))
    assert fm["alamat"].value_text == "JL. CONTOH NO. 5"
    merged = OcrBox.from_rect("Nama\uff1aSITI", 0.9, 30, 166, 300, 190)
    assert field_map(detect_fields(OcrResult("x", [merged])))["nama"].value_text == "SITI"
