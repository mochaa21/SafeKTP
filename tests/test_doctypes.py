"""Kerangka jenis dokumen: registri, deteksi otomatis, preset, dan kebocoran nomor."""

from datetime import date

import pytest

from safektp.detect.fields import DetectedField, detect_fields
from safektp.doctypes import AUTO, DOCTYPES, KTP, detect_doctype, get_doctype, norm_text
from safektp.ocr.engine import OcrBox, OcrResult
from safektp.presets import ALL_KEYS, ID_KEYS, PRESETS
from safektp.redact.verify import find_leaks

TODAY = date(2026, 12, 19)


def test_registry_has_all_documents() -> None:
    assert set(DOCTYPES) == {"ktp", "sim", "npwp", "kk"}
    assert get_doctype("ktp") is KTP
    with pytest.raises(ValueError):
        get_doctype("paspor")


def test_all_keys_cover_every_document() -> None:
    for doc in DOCTYPES.values():
        assert set(doc.keys) <= ALL_KEYS, doc.key
        for key in doc.id_keys:
            assert key in ID_KEYS


def test_presets_hide_or_show_id_numbers() -> None:
    assert PRESETS["maksimal"].redact_keys >= ID_KEYS & ALL_KEYS
    assert not ID_KEYS & PRESETS["kyc"].redact_keys
    assert PRESETS["kustom"].redact_keys == ID_KEYS


def test_norm_text() -> None:
    assert norm_text("NlK :") == "NIK"
    assert norm_text("Kartu Tanda Penduduk") == "KARTUTANDAPENDUDUK"


def test_detect_doctype_defaults_to_ktp() -> None:
    assert detect_doctype([]) is KTP
    assert detect_doctype(["sesuatu", "acak"]) is KTP
    assert detect_doctype(["NIK", ": 9901010101900001", "Berlaku Hingga"]) is KTP


@pytest.mark.parametrize(
    ("texts", "key"),
    [
        (["KARTU TANDA PENDUDUK"], "ktp"),
        (["SURAT IZIN MENGEMUDI", "A"], "sim"),
        (["NPWP : 99.123.456.7-890.000"], "npwp"),
        (["KARTU NPWP", "BUDI"], "npwp"),
        (["KARTU KELUARGA", "No. 9901010101200001"], "kk"),
    ],
)
def test_detect_doctype_keywords(texts: list[str], key: str) -> None:
    assert detect_doctype(texts).key == key


def test_detect_fields_default_doc_is_ktp() -> None:
    res = OcrResult("t", [OcrBox.from_rect("Nama : BUDI CONTOH", 0.9, 10, 10, 300, 40)])
    assert [f.key for f in detect_fields(res)] == ["nama"]
    assert [f.key for f in detect_fields(res, doc=KTP)] == ["nama"]


def test_number_leak_for_non_nik_id() -> None:
    secret = DetectedField(
        "npwp",
        "NPWP",
        "99.123.456.7-890.000",
        [OcrBox.from_rect("x", 0.9, 0, 0, 10, 10)],
    )
    leak_box = OcrBox.from_rect("99.123.456.7", 0.9, 400, 400, 600, 430)
    leaks = find_leaks(OcrResult("t", [leak_box]), [secret], TODAY)
    assert [(lk.kind, lk.key) for lk in leaks] == [("number", "npwp")]
    assert leaks[0].critical
    clean = find_leaks(OcrResult("t", [OcrBox.from_rect("TANPA ANGKA", 0.9, 0, 0, 9, 9)]), [secret])
    assert clean == []


def test_auto_constant() -> None:
    assert AUTO not in DOCTYPES
