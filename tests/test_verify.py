"""Tes verifikasi pasca-sensor. Integrasi: KTP sintetis -> sensor -> OCR ulang tanpa NIK."""

from datetime import date

import pytest

from make_synthetic_ktp import generate, render_ktp
from safektp.detect.fields import DetectedField, detect_fields, field_map
from safektp.ocr.engine import EngineUnavailable, OcrBox, OcrResult, get_engine
from safektp.redact.boxes import Mode, RedactBox, boxes_from_fields
from safektp.redact.render import apply_redactions
from safektp.redact.verify import VerifyReport, find_leaks, verify_redaction
from safektp.redact.watermark import apply_watermark, watermark_text

TODAY = date(2026, 12, 19)
NIK = render_ktp(0)[1].nik


def secret(key: str, value: str) -> DetectedField:
    # kotak kolom menutupi seluruh area tes supaya pengecekan lokasi selalu cocok
    return DetectedField(key, key, value, [OcrBox.from_rect(value, 1, 0, 0, 1000, 1000)])


def ocr(*texts: str) -> OcrResult:
    return OcrResult(
        "x", [OcrBox.from_rect(t, 0.9, 0, i * 30, 300, i * 30 + 20) for i, t in enumerate(texts)]
    )


def test_clean_result_is_ok() -> None:
    leaks = find_leaks(ocr("NIK", "Nama", "LAKI-LAKI", "WNI"), [secret("nik", NIK)], TODAY)
    assert leaks == []
    assert VerifyReport(leaks).ok


def test_full_nik_is_critical() -> None:
    leaks = find_leaks(ocr("NIK", ":" + NIK.replace("0", "O")), [], TODAY)
    assert [(lk.kind, lk.text) for lk in leaks] == [("nik", NIK)]
    report = VerifyReport(leaks)
    assert report.critical and not report.ok
    assert "PERINGATAN" in report.summary()


def test_partial_nik_detected() -> None:
    leaks = find_leaks(ocr("NIK", ":" + NIK[8:]), [secret("nik", NIK)], TODAY)
    assert [lk.kind for lk in leaks] == ["nik_partial"]


def test_short_digit_runs_are_not_partial_leaks() -> None:
    texts = ("Untuk keperluan: KYC - 19-12-2026", "005/013", "24-09-1997")
    assert find_leaks(ocr(*texts), [secret("nik", NIK)], TODAY) == []


def test_value_leak_fuzzy() -> None:
    leaks = find_leaks(ocr(": SlTI RAHAYU"), [secret("nama", "SITI RAHAYU")], TODAY)
    assert [(lk.kind, lk.key) for lk in leaks] == [("value", "nama")]


def test_similar_text_elsewhere_is_not_a_value_leak() -> None:
    kec = DetectedField(
        "kecamatan", "Kecamatan", "KEC. SAMPEL", [OcrBox.from_rect("x", 1, 260, 400, 430, 425)]
    )
    header = OcrResult("x", [OcrBox.from_rect("KAB. SAMPEL", 0.9, 400, 57, 610, 83)])
    assert find_leaks(header, [kec], TODAY) == []
    same_place = OcrResult("x", [OcrBox.from_rect(": KEC. SAMPEL", 0.9, 255, 402, 432, 424)])
    assert [lk.key for lk in find_leaks(same_place, [kec], TODAY)] == ["kecamatan"]


def test_short_values_ignored() -> None:
    assert find_leaks(ocr("WNI", "A"), [secret("kewarganegaraan", "WNI")], TODAY) == []


# --- Integrasi dengan engine nyata (dilewati jika RapidOCR tidak ada) ---------------------

SENSITIVE = {"nik", "nama", "ttl", "alamat", "rt_rw", "kel_desa", "kecamatan"}


@pytest.fixture(scope="module")
def engine():
    try:
        return get_engine("rapidocr")
    except EngineUnavailable as e:
        pytest.skip(str(e))


@pytest.mark.ocr
@pytest.mark.parametrize("mode", list(Mode))
@pytest.mark.parametrize("kinds", [[], ["rotate"], ["dark"], ["lowres"]])
def test_pipeline_leaves_no_nik(engine, mode: Mode, kinds: list[str]) -> None:
    for seed in (3000, 3001, 3002):
        img, rec = generate(seed, kinds)
        fields = detect_fields(engine.recognize(img), today=TODAY)
        assert field_map(fields)["nik"].value_text == rec.nik
        boxes = boxes_from_fields(fields, SENSITIVE, mode)
        redacted = apply_redactions(img, boxes)
        secrets = [f for f in fields if f.key in SENSITIVE]
        report = verify_redaction(engine, redacted, secrets, TODAY)
        assert report.ok, report.summary()
        final = apply_watermark(redacted, watermark_text("KYC Contoh", TODAY))
        assert not verify_redaction(engine, final, secrets, TODAY).critical


@pytest.mark.ocr
def test_unredacted_image_fails_verification(engine) -> None:
    img, rec = generate(3003)
    fields = detect_fields(engine.recognize(img), today=TODAY)
    report = verify_redaction(engine, img, fields, TODAY)
    assert report.critical
    assert any(lk.kind == "nik" and lk.text == rec.nik for lk in report.leaks)


@pytest.mark.ocr
def test_half_covered_nik_is_caught(engine) -> None:
    img, rec = generate(3004)
    fields = detect_fields(engine.recognize(img), today=TODAY)
    x0, y0, x1, y1 = rec.fields[0].value_box
    half = RedactBox.from_rect(x0 - 3, y0 - 3, (x0 + x1) / 2 - 20, y1 + 3)
    report = verify_redaction(engine, apply_redactions(img, [half]), fields, TODAY)
    assert any(lk.kind == "nik_partial" for lk in report.leaks), report.summary()
