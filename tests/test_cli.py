"""Tes CLI. Tes end-to-end memakai KTP sintetis dan RapidOCR (dilewati jika tidak ada)."""

import json

import numpy as np
import pytest
from PIL import Image

from make_synthetic_ktp import generate
from safektp.cli import main, mask
from safektp.detect.nik import find_niks
from safektp.ocr.engine import EngineUnavailable, get_engine
from safektp.presets import PRESETS, get_preset


def test_mask() -> None:
    assert mask("9901012409970001", "nik") == "99**********0001"
    assert mask("SITI RAHAYU", "nama") == "S*********U"
    assert mask("A", "gol_darah") == "*"


def test_presets() -> None:
    kyc = PRESETS["kyc"]
    assert "nik" not in kyc.redact_keys and "alamat" in kyc.redact_keys
    assert kyc.require_watermark
    assert "nik" in PRESETS["maksimal"].redact_keys
    assert get_preset("kustom", {"nik", "alamat"}).redact_keys == {"nik", "alamat"}
    with pytest.raises(ValueError):
        get_preset("kustom", {"hobi"})
    with pytest.raises(ValueError):
        get_preset("kyc", {"nik"})


@pytest.fixture
def ktp_file(tmp_path):
    img, rec = generate(4000)
    path = tmp_path / "ktp.png"
    img.save(path)
    return path, rec


def test_missing_file(tmp_path, capsys) -> None:
    assert main([str(tmp_path / "tidak_ada.jpg")]) == 1
    assert "tidak ditemukan" in capsys.readouterr().err


def test_refuses_to_overwrite_input(ktp_file) -> None:
    path, _ = ktp_file
    assert main([str(path), "-o", str(path)]) == 1


def test_kyc_requires_watermark(ktp_file, capsys) -> None:
    path, _ = ktp_file
    assert main([str(path), "--preset", "kyc", "--no-watermark"]) == 1
    assert "mewajibkan watermark" in capsys.readouterr().err


def test_bad_fields_and_date(ktp_file) -> None:
    path, _ = ktp_file
    assert main([str(path), "--preset", "kustom", "--fields", "hobi"]) == 1
    assert main([str(path), "--watermark", "X", "--watermark-date", "2026/12/19"]) == 1


@pytest.fixture(scope="module")
def engine():
    try:
        return get_engine("rapidocr")
    except EngineUnavailable as e:
        pytest.skip(str(e))


@pytest.mark.ocr
def test_end_to_end_maksimal(ktp_file, engine, tmp_path, capsys) -> None:
    path, rec = ktp_file
    out = tmp_path / "hasil.jpg"
    assert main([str(path), "--preset", "maksimal", "-o", str(out)]) == 0
    text = capsys.readouterr().out
    assert "AMAN" in text
    assert rec.nik not in text  # NIK tidak tercetak utuh di terminal
    with Image.open(out) as im:
        assert not im.getexif()
        result = engine.recognize(im)
    assert find_niks(result.text) == []


@pytest.mark.ocr
def test_end_to_end_kyc_keeps_nik_and_adds_watermark(ktp_file, engine, tmp_path) -> None:
    path, rec = ktp_file
    out = tmp_path / "kyc.png"
    assert main([str(path), "--watermark", "Bank Contoh", "-o", str(out)]) == 0
    with Image.open(out) as im:
        result = np.asarray(im.convert("RGB"), dtype=int)
    original = np.asarray(Image.open(path).convert("RGB"), dtype=int)
    x0, y0, x1, y1 = rec.fields[0].value_box  # NIK: tidak disensor di preset KYC
    nik_region = result[y0:y1, x0:x1]
    assert (nik_region.sum(axis=2) < 60).mean() < 0.6  # bukan kotak hitam
    ax0, ay0, ax1, ay1 = next(f.value_box for f in rec.fields if f.key == "alamat")
    assert result[ay0 + 2 : ay1 - 2, ax0 + 2 : ax1 - 2].mean() < 40  # alamat hitam (+watermark)
    changed = (np.abs(result - original).sum(axis=2) > 30).mean()
    assert changed > 0.05  # watermark + sensor mengubah sebagian gambar


def test_watermark_opacity_validated(ktp_file) -> None:
    path, _ = ktp_file
    assert main([str(path), "--watermark", "X", "--watermark-opacity", "2"]) == 1


@pytest.mark.ocr
def test_plan_without_nik_box_fails_verification(ktp_file, engine, tmp_path) -> None:
    path, _ = ktp_file
    plan_path = tmp_path / "plan.json"
    out = tmp_path / "x.png"
    args = [str(path), "--preset", "maksimal", "-o", str(out)]
    assert main([*args, "--save-plan", str(plan_path)]) == 0
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["boxes"] = [b for b in plan["boxes"] if b["key"] != "nik"]
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    out.unlink()
    assert main([*args, "--plan", str(plan_path)]) == 2
    assert not out.exists()
    assert main([*args, "--plan", str(plan_path), "--force"]) == 0
    assert out.exists()


def test_cli_survives_cp1252_console(ktp_file, monkeypatch) -> None:
    """Konsol Windows cp1252 tidak boleh membuat CLI crash saat mencetak teks Unicode."""
    import io
    import sys

    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", stream)
    from safektp.cli import _safe_console

    _safe_console()
    print("nilai \uff1a JL. CONTOH")
    stream.flush()
    assert b"JL. CONTOH" in raw.getvalue()


@pytest.mark.ocr
def test_end_to_end_maksimal_hides_face(ktp_file, engine, tmp_path, capsys) -> None:
    from safektp.detect.photo import detect_faces

    path, _ = ktp_file
    assert detect_faces(Image.open(path))  # kartu sintetis punya wajah kartun
    out = tmp_path / "tanpa_wajah.png"
    assert main([str(path), "--preset", "maksimal", "-o", str(out)]) == 0
    assert "Foto wajah" in capsys.readouterr().out
    with Image.open(out) as im:
        assert detect_faces(im) == []


@pytest.mark.ocr
def test_kustom_without_foto_keeps_face(ktp_file, engine, tmp_path) -> None:
    from safektp.detect.photo import detect_faces

    path, _ = ktp_file
    out = tmp_path / "x.png"
    assert main([str(path), "--preset", "kustom", "--fields", "nik", "-o", str(out)]) == 0
    with Image.open(out) as im:
        assert detect_faces(im)


@pytest.mark.ocr
def test_end_to_end_sim_auto_detect(engine, tmp_path, capsys) -> None:
    from synthetic_docs import generate as generate_doc

    img, rec = generate_doc("sim", 4100)
    path = tmp_path / "sim.png"
    img.save(path)
    out = tmp_path / "sim_aman.png"
    assert main([str(path), "--preset", "maksimal", "-o", str(out)]) == 0
    text = capsys.readouterr().out
    assert "Dokumen: SIM (otomatis)" in text
    assert rec.ids["no_sim"] not in text  # nomor disamarkan di terminal
    assert "AMAN" in text
    with Image.open(out) as im:
        again = engine.recognize(im)
    digits = rec.ids["no_sim"].replace("-", "")
    assert all(digits[:8] not in b.text.replace("-", "") for b in again.boxes)


def test_doc_option_rejects_unknown(ktp_file, capsys) -> None:
    path, _ = ktp_file
    with pytest.raises(SystemExit):
        main([str(path), "--doc", "paspor"])


@pytest.mark.parametrize("drop", [set(), {"NIK"}])
def test_kk_table_warning_only_when_estimated(drop, tmp_path, capsys, monkeypatch) -> None:
    from safektp.ocr.engine import OcrBox, OcrEngine
    from synthetic_docs import ground_truth_boxes, render_kk

    img, rec = render_kk(1)
    path = tmp_path / "kk.png"
    img.save(path)

    class Fake(OcrEngine):
        name = "fake"

        def _run(self, bgr):
            return [
                OcrBox.from_rect(t, 0.9, *b) for t, b in ground_truth_boxes(rec) if t not in drop
            ]

    monkeypatch.setattr("safektp.cli.get_engine", lambda name: Fake())
    args = [str(path), "--out", str(tmp_path / "o.png"), "--preset", "maksimal", "--no-verify"]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert ("tabel anggota KK tidak terbaca lengkap" in out) == bool(drop)
    assert "TIDAK ikut disensor" not in out
