"""SIM sintetis: generator, deteksi otomatis, kolom bernomor, nomor SIM, dan sensor."""

from datetime import date

import pytest

from safektp.detect.fields import detect_fields, field_map
from safektp.doc_sim import SIM, find_sim_numbers
from safektp.doctypes import detect_doctype
from safektp.ocr.engine import OcrBox, OcrResult
from safektp.pipeline import Analysis, build_plan
from safektp.presets import PRESETS
from synthetic_docs import generate, ground_truth_boxes, render_sim

TODAY = date(2026, 12, 19)


def gt_ocr(rec) -> OcrResult:
    return OcrResult("gt", [OcrBox.from_rect(t, 0.95, *b) for t, b in ground_truth_boxes(rec)])


def test_generator_is_fictional_and_deterministic() -> None:
    a_img, a = render_sim(5)
    b_img, b = render_sim(5)
    assert a.to_json() == b.to_json() and a_img.tobytes() == b_img.tobytes()
    assert a.ids["no_sim"].startswith("99")
    assert a.photo_box is not None


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("9938-7808-375441", ["9938-7808-375441"]),
        ("9938 7808 375441", ["9938-7808-375441"]),
        ("99387808375441", ["9938-7808-375441"]),
        ("993B-78O8-3754", ["9938-7808-3754"]),
        ("9901010101900001", []),  # 16 digit = NIK, bukan SIM
        ("12-04-2030", []),
    ],
)
def test_find_sim_numbers(text: str, want: list[str]) -> None:
    assert find_sim_numbers(text) == want


@pytest.mark.parametrize("seed", range(10))
def test_fields_from_ground_truth(seed: int) -> None:
    _, rec = render_sim(seed)
    ocr = gt_ocr(rec)
    assert detect_doctype([b.text for b in ocr.boxes]) is SIM
    fm = field_map(detect_fields(ocr, TODAY, doc=SIM))
    for key in ("no_sim", "nama", "ttl", "darah_kelamin", "pekerjaan", "penerbit", "berlaku"):
        assert fm[key].value_text == rec.field(key).value, key
    alamat = [f.value for f in rec.fields if f.key == "alamat"]
    assert fm["alamat"].value_text == " ".join(alamat)
    assert len(fm["alamat"].value_boxes) == 3


def test_numbered_prefix_stays_visible() -> None:
    _, rec = render_sim(1)
    fm = field_map(detect_fields(gt_ocr(rec), TODAY, doc=SIM))
    # kotak sensor nama dimulai setelah "1." supaya nomor urut tetap terlihat
    assert fm["nama"].bbox[0] > rec.field("nama").label_box[2] - 4


def test_bare_number_box_and_missing_dot() -> None:
    boxes = [
        OcrBox.from_rect("9938-7808-375441", 0.9, 320, 110, 620, 140),
        OcrBox.from_rect("2.", 0.9, 322, 212, 344, 225),
        OcrBox.from_rect("SAMPEL,05-04-1995", 0.9, 336, 209, 576, 229),
        OcrBox.from_rect("6POLDACONTOH", 0.9, 319, 424, 627, 446),
    ]
    fm = field_map(detect_fields(OcrResult("t", boxes), TODAY, doc=SIM))
    assert fm["ttl"].value_text == "SAMPEL,05-04-1995"
    assert fm["penerbit"].value_text == "POLDACONTOH"
    assert fm["no_sim"].value_text == "9938-7808-375441"


def test_presets_for_sim() -> None:
    _, rec = render_sim(2)
    ocr = gt_ocr(rec)
    analysis = Analysis(ocr, detect_fields(ocr, TODAY, doc=SIM), [], SIM)
    kyc = {b.key for b in build_plan(analysis, PRESETS["kyc"]).active}
    assert {"alamat", "pekerjaan", "darah_kelamin", "penerbit"} <= kyc
    assert not {"no_sim", "nama", "ttl", "berlaku"} & kyc
    maks = {b.key for b in build_plan(analysis, PRESETS["maksimal"]).active}
    assert {"no_sim", "nama", "alamat"} <= maks


def test_ktp_cards_not_detected_as_sim() -> None:
    from make_synthetic_ktp import render_ktp

    _, rec = render_ktp(3)
    texts = [f.label for f in rec.fields] + [f.value for f in rec.fields]
    assert detect_doctype(texts).key == "ktp"


@pytest.mark.ocr
@pytest.mark.parametrize("kinds", [[], ["rotate"], ["dark"], ["lowres"]])
def test_sim_ocr_end_to_end(kinds: list[str]) -> None:
    from safektp.ocr.engine import get_engine

    try:
        engine = get_engine("rapidocr")
    except Exception as e:  # pragma: no cover
        pytest.skip(f"rapidocr tidak tersedia: {e}")
    for seed in (100, 101):
        img, rec = generate("sim", seed, kinds)
        res = engine.recognize(img)
        assert detect_doctype([b.text for b in res.boxes]) is SIM
        fm = field_map(detect_fields(res, TODAY, doc=SIM))
        assert fm["no_sim"].value_text == rec.ids["no_sim"]
        assert {"nama", "alamat", "berlaku"} <= set(fm)
