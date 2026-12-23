"""CLI SafeKTP.

Contoh:
    safektp ktp.jpg --preset kyc --watermark "Bank X"
    safektp ktp.jpg --preset maksimal -o ktp_aman.png
    safektp ktp.jpg --preset kustom --fields nik,alamat --mode pixelate
    safektp ktp.jpg --save-plan kotak.json      # simpan kotak untuk diedit, lalu:
    safektp ktp.jpg --plan kotak.json
    safektp sim.jpg --doc sim --preset maksimal  # SIM, NPWP, KK juga didukung (--doc auto)

Kode keluar: 0 = berhasil, 1 = kesalahan masukan, 2 = verifikasi gagal (nomor identitas atau
wajah masih terbaca;
output tidak ditulis kecuali memakai --force).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from datetime import date, datetime
from pathlib import Path

from safektp import __version__
from safektp.doctypes import AUTO, DOCTYPES
from safektp.ocr.engine import DEFAULT_ENGINE, ENGINES, EngineUnavailable, get_engine
from safektp.pipeline import analyze, build_plan, render, verify
from safektp.presets import ALL_KEYS, DEFAULT_PRESET, ID_KEYS, PHOTO_KEY, PRESETS, get_preset
from safektp.redact.boxes import Mode, RedactPlan
from safektp.redact.metadata import load_image, save_clean
from safektp.redact.watermark import watermark_text

INPUT_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


def mask(value: str, key: str) -> str:
    """Samarkan nilai saat ditampilkan di terminal (aman untuk screenshot)."""
    if key in ID_KEYS and len(value) >= 10:
        return value[:2] + "*" * (len(value) - 6) + value[-4:]
    if len(value) <= 2:
        return "*" * len(value)
    return value[0] + "*" * (len(value) - 2) + value[-1]


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="safektp",
        description="Sensor foto KTP milik sendiri sebelum dikirim. 100%% offline.",
        epilog="Selalu periksa hasilnya sebelum dikirim: OCR bisa salah.",
    )
    p.add_argument("input", type=Path, help="gambar KTP/SIM/NPWP/KK (JPG/PNG/WEBP)")
    p.add_argument(
        "-o", "--output", type=Path, help="file hasil .png/.jpg (default: <nama>_aman.png)"
    )
    p.add_argument(
        "--doc",
        choices=[AUTO, *DOCTYPES],
        default=AUTO,
        help="jenis dokumen (default: deteksi otomatis)",
    )
    p.add_argument("--preset", choices=sorted(PRESETS), default=DEFAULT_PRESET)
    p.add_argument(
        "--fields",
        help=f"kolom yang disensor untuk preset kustom, dipisah koma: {','.join(sorted(ALL_KEYS))}",
    )
    p.add_argument("--mode", choices=[m.value for m in Mode], default=Mode.BLACK.value)
    p.add_argument("--watermark", metavar="TUJUAN", help='tujuan pengiriman, mis. "Bank X"')
    p.add_argument(
        "--watermark-date", metavar="DD-MM-YYYY", help="tanggal watermark (default hari ini)"
    )
    p.add_argument(
        "--no-watermark", action="store_true", help="tanpa watermark (tidak untuk preset kyc)"
    )
    p.add_argument(
        "--watermark-opacity",
        type=float,
        default=0.35,
        metavar="0-1",
        help="kepekatan watermark (default 0.35). Turunkan jika penerima memakai OCR otomatis.",
    )
    p.add_argument("--engine", choices=sorted(ENGINES), default=DEFAULT_ENGINE)
    p.add_argument(
        "--plan", type=Path, help="pakai kotak sensor dari file JSON (hasil --save-plan)"
    )
    p.add_argument("--save-plan", type=Path, help="simpan kotak sensor ke JSON untuk diedit")
    p.add_argument("--no-verify", action="store_true", help="lewati OCR ulang (tidak disarankan)")
    p.add_argument("--force", action="store_true", help="tetap tulis output walau verifikasi gagal")
    p.add_argument("--version", action="version", version=f"safektp {__version__}")
    return p.parse_args(argv)


def _fail(msg: str) -> int:
    print(f"Kesalahan: {msg}", file=sys.stderr)
    return 1


def _safe_console() -> None:
    """Jangan crash karena encoding konsol (mis. cp1252 di Windows): ganti karakter asing."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            with contextlib.suppress(ValueError, OSError):
                reconfigure(errors="replace")


def main(argv: list[str] | None = None) -> int:
    _safe_console()
    args = _parse_args(argv)
    src: Path = args.input
    if not src.is_file():
        return _fail(f"file tidak ditemukan: {src}")
    if src.suffix.lower() not in INPUT_SUFFIXES:
        return _fail(f"format masukan tidak didukung: {src.suffix}")
    out: Path = args.output or src.with_name(f"{src.stem}_aman.png")
    if out.resolve() == src.resolve():
        return _fail("output tidak boleh menimpa gambar asli")

    keys = {k.strip() for k in args.fields.split(",") if k.strip()} if args.fields else None
    try:
        preset = get_preset(args.preset, keys)
    except ValueError as e:
        return _fail(str(e))

    when = date.today()
    if args.watermark_date:
        try:
            when = datetime.strptime(args.watermark_date, "%d-%m-%Y").date()
        except ValueError:
            return _fail("format --watermark-date harus DD-MM-YYYY")
    wm: str | None = None
    if args.no_watermark:
        if preset.require_watermark:
            return _fail(f"preset {preset.name} mewajibkan watermark")
    elif args.watermark or preset.require_watermark:
        wm = watermark_text(args.watermark or preset.default_purpose, when)

    try:
        engine = get_engine(args.engine)
    except EngineUnavailable as e:
        return _fail(f"engine OCR {args.engine} tidak tersedia: {e}")

    image = load_image(src)
    print(f"SafeKTP {__version__} | preset: {preset.title} | engine: {engine.name}")
    analysis = analyze(engine, image, doc=args.doc)
    print(f"Dokumen: {analysis.doc.title}" + (" (otomatis)" if args.doc == AUTO else ""))
    if analysis.fields:
        print("Kolom terdeteksi:")
        groups: dict[str, list] = {}
        for f in analysis.fields:
            if f.value_text:  # pita kolom tabel (tanpa teks) tidak perlu ditampilkan
                groups.setdefault(f.key, []).append(f)
        for key, fs in groups.items():
            flag = "sensor" if key in preset.redact_keys else "terlihat"
            more = f" (+{len(fs) - 1} lagi)" if len(fs) > 1 else ""
            value = mask(fs[0].value_text, key) + more
            print(f"  {fs[0].label:<18} {value:<36} [{flag}]")
    else:
        print(
            f"Peringatan: tidak ada kolom {analysis.doc.title} yang terdeteksi. "
            "Periksa gambar, pilih --doc, atau pakai --plan."
        )
    missing = analysis.missing_ids
    if args.plan is None and analysis.table_covered(preset):
        print(
            "Peringatan: tabel anggota KK tidak terbaca lengkap. Seluruh area tabel ditutup "
            "sebagai perkiraan; periksa batasnya di hasil."
        )
        missing = [k for k in missing if k != "nik"]  # NIK anggota tertutup bersama tabel
    if analysis.fields and missing:
        names = ", ".join(analysis.doc.display(k) for k in missing)
        print(
            f"Peringatan: {names} tidak terdeteksi otomatis dan TIDAK ikut disensor. "
            "Periksa hasilnya; tutup manual dengan --save-plan/--plan atau lewat GUI."
        )
    flag = "sensor" if PHOTO_KEY in preset.redact_keys else "terlihat"
    for photo in analysis.photos:
        how = "wajah terdeteksi" if photo.source == "face" else "perkiraan tata letak"
        print(f"  {'Foto wajah':<18} {how:<28} [{flag}]")

    if args.plan:
        plan = RedactPlan.from_dict(json.loads(args.plan.read_text(encoding="utf-8")))
    else:
        plan = build_plan(analysis, preset, Mode(args.mode))
    if args.save_plan:
        args.save_plan.write_text(json.dumps(plan.to_dict(), indent=2), encoding="utf-8")
        print(f"Kotak sensor disimpan ke {args.save_plan}")

    if not 0.05 <= args.watermark_opacity <= 1:
        return _fail("--watermark-opacity harus antara 0.05 dan 1")
    rendered = render(image, plan, wm, args.watermark_opacity)
    if not args.no_verify:
        result = verify(engine, rendered, analysis, plan, expected_keys=preset.redact_keys)
        print(result.summary())
        if result.critical and not args.force:
            print("Output TIDAK ditulis. Perbesar kotak sensor (--save-plan/--plan) atau --force.")
            return 2
    else:
        print("Verifikasi dilewati (--no-verify). Periksa hasilnya secara manual!")

    save_clean(rendered.final, out)
    print(f"Hasil (tanpa metadata) disimpan ke {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
