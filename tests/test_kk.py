"""KK sintetis: kop dua kolom, tabel anggota, No. KK, pita kolom, dan sensor."""

from collections import Counter
from datetime import date

import numpy as np
import pytest

from safektp.detect.fields import detect_fields, field_map
from safektp.doc_kk import KK, TABLE_KEY, _column_key
from safektp.doctypes import detect_doctype
from safektp.ocr.engine import OcrBox, OcrResult
from safektp.pipeline import Analysis, analyze_ocr, build_plan, render
from safektp.presets import PRESETS, get_preset
from synthetic_docs import generate, ground_truth_boxes, render_kk

TODAY = date(2026, 12, 19)


def gt_ocr(rec, drop=()) -> OcrResult:
    boxes = [
        OcrBox.from_rect(t, 0.95, *b) for t, b in ground_truth_boxes(rec) if t not in set(drop)
    ]
    return OcrResult("gt", boxes)


def text_fields(fields):
    return [f for f in fields if f.value_text]


def overlap(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def test_generator() -> None:
    img_a, a = render_kk(3)
    img_b, b = render_kk(3)
    assert a.to_json() == b.to_json() and img_a.tobytes() == img_b.tobytes()
    niks = [f.value for f in a.fields if f.key == "nik"]
    assert 2 <= len(niks) <= 5 and all(n.startswith("99") for n in niks)
    assert a.ids["no_kk"].startswith("99") and len(a.ids["no_kk"]) == 16


@pytest.mark.parametrize(
    ("text", "col"),
    [
        ("Nama Lengkap", "nama"),
        ("NamaLengkap", "nama"),
        ("NIK", "nik"),
        ("Status Hubungan Dalam Keluarga", "hubungan"),
        ("No", "no"),
        ("Nomor", None),
        ("HENDRA SETIAWAN", None),
    ],
)
def test_column_key(text: str, col: str | None) -> None:
    assert _column_key(text) == col


@pytest.mark.parametrize("seed", range(8))
def test_fields_from_ground_truth(seed: int) -> None:
    _, rec = render_kk(seed)
    ocr = gt_ocr(rec)
    assert detect_doctype([b.text for b in ocr.boxes]) is KK
    fields = detect_fields(ocr, TODAY, doc=KK)
    got = Counter(f.key for f in text_fields(fields))
    want = Counter(f.key for f in rec.fields if not f.key.startswith("kolom_"))
    assert got == want
    fm = field_map(fields)
    assert fm["no_kk"].value_text == rec.ids["no_kk"]
    assert fm["kepala_keluarga"].value_text == rec.field("kepala_keluarga").value
    assert {f.value_text for f in fields if f.key == "nik"} - {""} == {
        f.value for f in rec.fields if f.key == "nik"
    }


def test_column_bands_cover_cells_only_of_their_column() -> None:
    _, rec = render_kk(1)
    fields = detect_fields(gt_ocr(rec), TODAY, doc=KK)
    bands = [f for f in fields if f.exact]
    cells = [f for f in rec.fields if f.label == "" and not f.key.startswith("kolom_")]
    assert {b.key for b in bands} == {c.key for c in cells}
    for band in bands:
        for cell in cells:
            covered = overlap(band.bbox, cell.value_box)
            if cell.key == band.key:
                # sel kolomnya sendiri (di tabel yang sama) harus tertutup sepenuhnya
                table_cells = [b for b in bands if b.key == cell.key]
                assert any(overlap(b.bbox, cell.value_box) for b in table_cells)
            else:
                assert not covered, (band.key, cell.key, cell.value)


def test_bands_respect_kyc_visibility() -> None:
    _, rec = render_kk(2)
    ocr = gt_ocr(rec)
    analysis = Analysis(ocr, detect_fields(ocr, TODAY, doc=KK), [], KK)
    plan = build_plan(analysis, PRESETS["kyc"])
    active = {b.key for b in plan.active}
    assert {"tempat_lahir", "tgl_lahir", "nama_ibu", "alamat"} <= active
    assert not {"nik", "nama", "no_kk", "kepala_keluarga"} & active
    nik_cells = [f.value_box for f in rec.fields if f.key == "nik"]
    for box in plan.active:
        for cell in nik_cells:
            assert not overlap(box.bbox, cell), box.key


def test_cell_missed_by_ocr_is_still_covered() -> None:
    img, rec = render_kk(4)
    missed = next(f for f in rec.fields if f.key == "nama_ibu" and f.value != "-")
    ocr = gt_ocr(rec, drop=[missed.value])
    analysis = Analysis(ocr, detect_fields(ocr, TODAY, doc=KK), [], KK)
    out = render(img, build_plan(analysis, PRESETS["maksimal"])).final
    x0, y0, x1, y1 = missed.value_box
    region = np.asarray(out.convert("L"))[y0:y1, x0:x1]
    assert region.mean() < 10  # tertutup hitam walau sel tidak terbaca OCR


def test_no_kk_not_reported_as_member_nik() -> None:
    _, rec = render_kk(5)
    fields = detect_fields(gt_ocr(rec), TODAY, doc=KK)
    member = [f.value_text for f in fields if f.key == "nik" and f.value_text]
    assert rec.ids["no_kk"] not in member


@pytest.mark.ocr
@pytest.mark.parametrize("kinds", [[], ["rotate"], ["lowres"]])
def test_kk_ocr_end_to_end(kinds: list[str]) -> None:
    from safektp.ocr.engine import get_engine

    try:
        engine = get_engine("rapidocr")
    except Exception as e:  # pragma: no cover
        pytest.skip(f"rapidocr tidak tersedia: {e}")
    img, rec = generate("kk", 300, kinds)
    res = engine.recognize(img)
    assert detect_doctype([b.text for b in res.boxes]) is KK
    fields = detect_fields(res, TODAY, doc=KK)
    assert field_map(fields)["no_kk"].value_text == rec.ids["no_kk"]
    assert {f.value_text for f in fields if f.key == "nik"} - {""} == {
        f.value for f in rec.fields if f.key == "nik"
    }


def test_missing_member_niks_are_reported() -> None:
    _, rec = render_kk(6)
    niks = [f.value for f in rec.fields if f.key == "nik"]
    ocr = gt_ocr(rec, drop=["NIK", *niks])  # judul kolom & NIK anggota tidak terbaca
    analysis = Analysis(ocr, detect_fields(ocr, TODAY, doc=KK), [], KK)
    assert analysis.missing_ids == ["nik"]
    full = gt_ocr(rec)
    assert Analysis(full, detect_fields(full, TODAY, doc=KK), [], KK).missing_ids == []


def _covered(img, box) -> bool:
    x0, y0, x1, y1 = map(int, box)
    return np.asarray(img.convert("L"))[y0:y1, x0:x1].max() == 0


def _table_cells(rec):
    return [f for f in rec.fields if f.label == "" and not f.key.startswith("kolom_")]


def test_readable_table_is_not_estimated() -> None:
    img, rec = render_kk(3)
    analysis = analyze_ocr(gt_ocr(rec), img, TODAY, detect_photo=False, doc=KK)
    assert not analysis.table_estimated
    assert TABLE_KEY not in {b.key for b in build_plan(analysis, PRESETS["kyc"]).boxes}


@pytest.mark.parametrize("preset", ["maksimal", "kyc", "kustom"])
@pytest.mark.parametrize("seed", range(4))
def test_unrecognised_headers_cover_whole_table(seed: int, preset: str) -> None:
    img, rec = render_kk(seed)
    titles = [f.value for f in rec.fields if f.key.startswith("kolom_")]
    niks = [f.value for f in rec.fields if f.key == "nik"]
    # judul kolom tidak terbaca, dan hanya satu NIK anggota yang kebetulan terbaca
    ocr = gt_ocr(rec, drop=[*titles, *niks[1:]])
    analysis = analyze_ocr(ocr, img, TODAY, detect_photo=False, doc=KK)
    assert analysis.table_estimated
    assert analysis.missing_ids == ["nik"]  # satu NIK terbaca tidak mematikan peringatan
    out = render(img, build_plan(analysis, PRESETS[preset])).final
    assert all(_covered(out, c.value_box) for c in _table_cells(rec))
    if preset == "kyc":  # kop yang boleh terlihat tidak ikut tertutup
        assert not _covered(out, rec.field("kepala_keluarga").value_box)
        assert not _covered(out, rec.field("no_kk").value_box)


@pytest.mark.parametrize("title", ["NIK", "Tempat Lahir", "Nama Ibu"])
def test_single_missing_header_covers_whole_table(title: str) -> None:
    img, rec = render_kk(2)
    ocr = gt_ocr(rec, drop=[title])
    assert len(ocr.boxes) < len(gt_ocr(rec).boxes)
    analysis = analyze_ocr(ocr, img, TODAY, detect_photo=False, doc=KK)
    assert analysis.table_estimated
    out = render(img, build_plan(analysis, PRESETS["kyc"])).final
    assert all(_covered(out, c.value_box) for c in _table_cells(rec))


def test_table_area_covered_when_kop_is_unread() -> None:
    img, rec = render_kk(1)
    ocr = OcrResult("gt", [b for b in gt_ocr(rec).boxes if b.text == "KEPALA KELUARGA"])
    analysis = analyze_ocr(ocr, img, TODAY, detect_photo=False, doc=KK)
    out = render(img, build_plan(analysis, PRESETS["maksimal"])).final
    assert all(_covered(out, c.value_box) for c in _table_cells(rec))


def test_estimated_table_follows_selected_columns() -> None:
    img, rec = render_kk(1)
    analysis = analyze_ocr(gt_ocr(rec, drop=["NIK"]), img, TODAY, detect_photo=False, doc=KK)
    assert TABLE_KEY in {b.key for b in build_plan(analysis, get_preset("kustom", {"nik"})).active}
    plan = build_plan(analysis, get_preset("kustom", {"alamat"}))
    assert TABLE_KEY not in {b.key for b in plan.active}
