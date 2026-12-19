import json
from datetime import date

import pytest

from make_synthetic_ktp import AUGMENTATIONS, CARD_SIZE, generate, render_ktp, write_dataset


@pytest.mark.parametrize("seed", range(30))
def test_nik_is_fictional_and_well_formed(seed: int) -> None:
    _, rec = render_ktp(seed)
    nik = rec.nik
    assert len(nik) == 16 and nik.isdigit()
    assert nik[:2] == "99"  # kode provinsi fiktif
    birth = date.fromisoformat(rec.birth_date)
    day = int(nik[6:8])
    if rec.gender == "PEREMPUAN":
        assert day == birth.day + 40
    else:
        assert day == birth.day
    assert nik[8:12] == f"{birth:%m%y}"
    assert nik[12:] != "0000"


def test_deterministic() -> None:
    a_img, a = render_ktp(5)
    b_img, b = render_ktp(5)
    assert a.to_json() == b.to_json()
    assert a_img.tobytes() == b_img.tobytes()
    assert render_ktp(6)[1].nik != a.nik


def test_field_boxes_inside_card() -> None:
    img, rec = render_ktp(1)
    assert img.size == CARD_SIZE
    keys = [f.key for f in rec.fields]
    assert keys[0] == "nik" and "nama" in keys and "alamat" in keys
    w, h = img.size
    for f in rec.fields:
        x0, y0, x1, y1 = f.value_box
        assert 0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h


@pytest.mark.parametrize("kind", AUGMENTATIONS)
def test_augmentations(kind: str) -> None:
    img, rec = generate(3, [kind])
    assert rec.augment == [kind]
    assert img.mode == "RGB"


def test_write_dataset(tmp_path) -> None:
    paths = write_dataset(tmp_path, count=2, seed=10, with_augment=True)
    assert len(paths) == 2 * (1 + len(AUGMENTATIONS))
    meta = json.loads(paths[0].with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["nik"].startswith("99")
