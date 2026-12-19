"""Tes validasi NIK. Semua NIK di sini FIKTIF (kode provinsi 99)."""

from datetime import date

import pytest

from make_synthetic_ktp import render_ktp
from safektp.detect.nik import (
    find_niks,
    is_valid_nik,
    normalize_ocr,
    parse_nik,
    province_name,
    validate_nik,
)

TODAY = date(2026, 12, 19)


def fake_nik(dd: int = 24, mm: int = 9, yy: int = 97, serial: int = 1) -> str:
    return f"990101{dd:02d}{mm:02d}{yy:02d}{serial:04d}"


def test_valid_male() -> None:
    info = parse_nik(fake_nik(24, 9, 97), today=TODAY)
    assert info.gender == "L"
    assert info.birth_date == date(1997, 9, 24)
    assert (info.province_code, info.regency_code, info.district_code) == ("99", "01", "01")
    assert info.serial == "0001"
    assert info.is_synthetic and not info.province_known


def test_valid_female_day_plus_40() -> None:
    info = parse_nik(fake_nik(24 + 40, 9, 97), today=TODAY)
    assert info.gender == "P"
    assert info.birth_date == date(1997, 9, 24)


def test_century_inference() -> None:
    assert parse_nik(fake_nik(1, 1, 5), today=TODAY).birth_date.year == 2005
    assert parse_nik(fake_nik(1, 1, 26), today=TODAY).birth_date.year == 2026
    assert parse_nik(fake_nik(1, 1, 27), today=TODAY).birth_date.year == 1927


@pytest.mark.parametrize(
    ("nik", "reason"),
    [
        ("990101240997001", "panjang 15"),
        ("99010124099700012", "panjang 17"),
        ("", "panjang 0"),
        ("9901012409970A01", "bukan angka"),
        ("0001012409970001", "provinsi 00"),
        ("9900012409970001", "kabupaten/kota 00"),
        ("9901002409970001", "kecamatan 00"),
        ("9901012409970000", "nomor urut 0000"),
        ("9901013209970001", "hari lahir 32"),
        ("9901014009970001", "hari lahir 40"),
        ("9901017209970001", "hari lahir 72"),
        ("9901012413970001", "bulan lahir 13"),
        ("9901012400970001", "bulan lahir 00"),
        ("9901013002970001", "kalender"),  # 30 Februari
        ("9901017102970001", "kalender"),  # perempuan 31 Feb
        ("9901012902970001", "kalender"),  # 29 Feb 1997 bukan kabisat
        ("9901012012260001", "masa depan"),  # 20-12-2026 > TODAY
    ],
)
def test_invalid(nik: str, reason: str) -> None:
    res = validate_nik(nik, today=TODAY, correct_ocr=False)
    assert not res.valid
    assert any(reason in e for e in res.errors), res.errors


def test_leap_day_valid() -> None:
    assert is_valid_nik("9901012902960001", today=TODAY)  # 29 Feb 1996


def test_require_known_province() -> None:
    nik = fake_nik()
    assert is_valid_nik(nik, today=TODAY)
    res = validate_nik(nik, today=TODAY, require_known_province=True)
    assert not res.valid and "tidak dikenal" in res.errors[0]


def test_province_lookup() -> None:
    assert province_name("32") == "Jawa Barat"
    assert province_name("31") == "DKI Jakarta"
    assert province_name("99") is None


def test_separators_ignored() -> None:
    assert is_valid_nik("9901 0124 0997 0001", today=TODAY)
    assert is_valid_nik("99.01.01.240997.0001", today=TODAY)


@pytest.mark.parametrize(
    ("ocr_text", "expected"),
    [
        ("99O1O124O997OOO1", "9901012409970001"),  # huruf O
        ("99o1o124o997ooo1", "9901012409970001"),  # huruf o kecil
        ("99I1I124O997000I", "9911112409970001"),  # I kapital
        ("99l10124O9970001", "9911012409970001"),  # l kecil
        ("99|1012409970001", "9911012409970001"),  # garis tegak
        ("99010124O99700S1", "9901012409970051"),  # S -> 5
        ("990101240997OOB1", "9901012409970081"),  # B -> 8
    ],
)
def test_ocr_correction(ocr_text: str, expected: str) -> None:
    assert normalize_ocr(ocr_text) == expected
    res = validate_nik(ocr_text, today=TODAY)
    assert res.valid, res.errors
    assert res.info is not None and res.info.nik == expected


def test_ocr_correction_can_be_disabled() -> None:
    assert not is_valid_nik("99O1O124O997OOO1", today=TODAY, correct_ocr=False)


def test_find_niks_in_ocr_text() -> None:
    text = (
        "PROVINSI CONTOH SINTETIS\n"
        "NIK : 99O1O164O997OOO1\n"
        "Nama : SITI RAHAYU\n"
        "RT/RW : 005/013  Telp 081234567890\n"
    )
    found = find_niks(text, today=TODAY)
    assert len(found) == 1
    m = found[0]
    assert m.info.nik == "9901016409970001"
    assert m.info.gender == "P"
    assert m.corrected
    assert text[m.start : m.end] == "99O1O164O997OOO1"


def test_find_niks_ignores_non_nik_numbers() -> None:
    text = "HP 0812345678901234 rek 1234567890123456 kode 9901012409970001X"
    assert find_niks(text, today=TODAY) == []


def test_find_niks_ignores_words() -> None:
    # Kata yang seluruhnya huruf mirip angka tidak boleh dianggap NIK.
    assert find_niks("SIDOBOSSIOOOOOOO lalala", today=TODAY) == []


def test_find_multiple() -> None:
    a, b = fake_nik(1, 2, 90, 11), fake_nik(45, 3, 85, 12)
    found = find_niks(f"{a} dan {b}", today=TODAY)
    assert [m.info.nik for m in found] == [a, b]


@pytest.mark.parametrize("seed", range(50))
def test_synthetic_generator_niks_validate(seed: int) -> None:
    """Semua NIK dari generator sintetis lolos validasi dan cocok dengan metadata-nya."""
    _, rec = render_ktp(seed)
    info = parse_nik(rec.nik, today=TODAY)
    assert info.is_synthetic
    assert info.birth_date.isoformat() == rec.birth_date
    assert info.gender == ("P" if rec.gender == "PEREMPUAN" else "L")
