"""NPWP sintetis: nomor 15/16 digit, nama & alamat tanpa label, KPP, sensor."""

from datetime import date

import pytest

from safektp.detect.fields import detect_fields, field_map
from safektp.doc_npwp import NPWP, find_npwp_numbers
from safektp.doctypes import detect_doctype
from safektp.ocr.engine import OcrBox, OcrResult
from safektp.pipeline import Analysis, build_plan
from safektp.presets import PRESETS
from safektp.redact.verify import find_leaks
from synthetic_docs import generate, ground_truth_boxes, render_npwp

TODAY = date(2026, 12, 19)


def gt_ocr(rec) -> OcrResult:
    return OcrResult("gt", [OcrBox.from_rect(t, 0.95, *b) for t, b in ground_truth_boxes(rec)])


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("99.536.110.7-414.000", ["99.536.110.7-414.000"]),
        ("NPWP:99.536.110.7-414.000", ["99.536.110.7-414.000"]),
        ("995361107414000", ["99.536.110.7-414.000"]),
        ("99.536.11O.7-414.0OO", ["99.536.110.7-414.000"]),
        ("9939312503835867", ["9939312503835867"]),  # NPWP 16 digit (= NIK)
        ("26/12/2022", []),
    ],
)
def test_find_npwp_numbers(text: str, want: list[str]) -> None:
    assert find_npwp_numbers(text) == want


def test_generator() -> None:
    img_a, a = render_npwp(9)
    img_b, b = render_npwp(9)
    assert a.to_json() == b.to_json() and img_a.tobytes() == img_b.tobytes()
    assert a.ids["npwp"].startswith("99.") and a.ids["nik"].startswith("99")
    assert a.photo_box is None


@pytest.mark.parametrize("seed", range(10))
def test_fields_from_ground_truth(seed: int) -> None:
    _, rec = render_npwp(seed)
    ocr = gt_ocr(rec)
    assert detect_doctype([b.text for b in ocr.boxes]) is NPWP
    fields = detect_fields(ocr, TODAY, doc=NPWP)
    fm = field_map(fields)
    assert fm["npwp"].value_text == rec.ids["npwp"]
    assert fm["nik"].value_text == rec.ids["nik"]
    assert fm["nama"].value_text == rec.field("nama").value
    assert fm["alamat"].value_text == " ".join(f.value for f in rec.fields if f.key == "alamat")
    assert fm["kpp"].value_text == rec.field("kpp").value
    assert fm["tgl_terdaftar"].value_text == rec.field("tgl_terdaftar").value
    assert len([f for f in fields if f.key == "nik"]) == 1


def test_old_card_without_nik_or_label() -> None:
    """NPWP lama: nomor tanpa label, tanpa NIK -> nama baris pertama, sisanya alamat."""
    boxes = [
        OcrBox.from_rect("99.536.110.7-414.000", 0.9, 60, 130, 560, 165),
        OcrBox.from_rect("BUDI CONTOH", 0.9, 60, 200, 260, 225),
        OcrBox.from_rect("JL. SAMPEL NO. 5", 0.9, 60, 290, 300, 314),
        OcrBox.from_rect("KEC. FIKTIF", 0.9, 60, 324, 260, 348),
        OcrBox.from_rect("KPP PRATAMA CONTOH", 0.9, 60, 420, 380, 444),
        OcrBox.from_rect("SPESIMEN - DATA FIKTIF", 0.9, 760, 604, 986, 624),
    ]
    fm = field_map(detect_fields(OcrResult("t", boxes), TODAY, doc=NPWP))
    assert fm["npwp"].value_text == "99.536.110.7-414.000" and not fm["npwp"].from_label
    assert fm["nama"].value_text == "BUDI CONTOH"
    assert fm["alamat"].value_text == "JL. SAMPEL NO. 5 KEC. FIKTIF"
    assert "SPESIMEN" not in fm["alamat"].value_text


def test_presets_for_npwp() -> None:
    _, rec = render_npwp(4)
    ocr = gt_ocr(rec)
    analysis = Analysis(ocr, detect_fields(ocr, TODAY, doc=NPWP), [], NPWP)
    kyc = {b.key for b in build_plan(analysis, PRESETS["kyc"]).active}
    assert {"alamat", "kpp", "tgl_terdaftar"} <= kyc
    assert not {"npwp", "nama", "nik"} & kyc


def test_npwp_leak_detected() -> None:
    _, rec = render_npwp(5)
    fm = field_map(detect_fields(gt_ocr(rec), TODAY, doc=NPWP))
    digits = rec.ids["npwp"]
    leak = OcrResult("t", [OcrBox.from_rect(digits[:12], 0.9, 0, 0, 200, 30)])
    leaks = find_leaks(leak, [fm["npwp"]], TODAY)
    assert leaks and leaks[0].kind == "number" and leaks[0].critical


@pytest.mark.ocr
@pytest.mark.parametrize("kinds", [[], ["rotate"], ["lowres"]])
def test_npwp_ocr_end_to_end(kinds: list[str]) -> None:
    from safektp.ocr.engine import get_engine

    try:
        engine = get_engine("rapidocr")
    except Exception as e:  # pragma: no cover
        pytest.skip(f"rapidocr tidak tersedia: {e}")
    for seed in (200, 201):
        img, rec = generate("npwp", seed, kinds)
        res = engine.recognize(img)
        assert detect_doctype([b.text for b in res.boxes]) is NPWP
        fm = field_map(detect_fields(res, TODAY, doc=NPWP))
        assert fm["npwp"].value_text == rec.ids["npwp"]
        assert {"nama", "alamat", "nik", "kpp"} <= set(fm)
