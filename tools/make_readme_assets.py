"""Buat gambar README dari KTP SINTETIS: sebelum/sesudah, GIF demo, dan tangkapan layar GUI.

    python tools/make_readme_assets.py            # tulis ke docs/screenshots/

Butuh RapidOCR; tangkapan layar GUI butuh PySide6 dan layar (dilewati jika tidak ada).
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from make_synthetic_ktp import generate
from safektp.ocr.engine import get_engine
from safektp.pipeline import analyze, build_plan, render, verify
from safektp.presets import PRESETS
from safektp.redact.boxes import Mode
from safektp.redact.watermark import watermark_text

SEED = 1000
KINDS = ["rotate"]
WHEN = date(2026, 12, 19)
FONT = ["arialbd.ttf", "DejaVuSans-Bold.ttf"]


def _font(size: int):
    for name in FONT:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _caption(img: Image.Image, text: str, color=(255, 255, 255), bg=(33, 33, 33)) -> Image.Image:
    bar = 56
    out = Image.new("RGB", (img.width, img.height + bar), bg)
    out.paste(img, (0, bar))
    d = ImageDraw.Draw(out)
    f = _font(28)
    tw = d.textlength(text, font=f)
    d.text(((img.width - tw) / 2, 12), text, font=f, fill=color)
    return out


def _boxes_overlay(img: Image.Image, plan) -> Image.Image:
    out = img.convert("RGB").copy()
    d = ImageDraw.Draw(out, "RGBA")
    for b in plan.boxes:
        pts = [tuple(p) for p in b.quad]
        if b.enabled:
            d.polygon(pts, fill=(229, 57, 53, 70), outline=(229, 57, 53, 255), width=3)
        else:
            d.polygon(pts, outline=(120, 120, 120, 200), width=2)
    return out


def _shrink(img: Image.Image, width: int) -> Image.Image:
    h = round(img.height * width / img.width)
    return img.resize((width, h), Image.Resampling.LANCZOS)


def make_images(out: Path) -> dict:
    engine = get_engine("rapidocr")
    img, _ = generate(SEED, KINDS)
    preset = PRESETS["kyc"]
    analysis = analyze(engine, img, today=WHEN)
    plan = build_plan(analysis, preset, Mode.BLACK)
    rendered = render(img, plan, watermark_text("KYC Bank Contoh", WHEN))
    result = verify(engine, rendered, analysis, plan, WHEN, preset.redact_keys)

    w = 640
    before = _caption(_shrink(img, w), "Sebelum: foto KTP (sintetis)")
    after = _caption(_shrink(rendered.final, w), "Sesudah: preset KYC + watermark")
    pair = Image.new("RGB", (w * 2 + 24, before.height), (255, 255, 255))
    pair.paste(before, (0, 0))
    pair.paste(after, (w + 24, 0))
    pair.save(out / "before_after.png", optimize=True)

    verdict = "AMAN: NIK tidak terbaca ulang" if result.ok else "PERINGATAN: data masih terbaca"
    green, red = (27, 127, 42), (198, 40, 40)
    frames = [
        _caption(_shrink(img, w), "1. Seret foto KTP ke SafeKTP"),
        _caption(_shrink(_boxes_overlay(img, plan), w), "2. OCR lokal menemukan kolom"),
        _caption(_shrink(rendered.redacted, w), "3. Sensor hitam solid"),
        _caption(_shrink(rendered.final, w), "4. Watermark tujuan + tanggal"),
        _caption(_shrink(rendered.final, w), verdict, bg=green if result.ok else red),
    ]
    frames[0].save(
        out / "demo.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[1800, 2200, 1800, 1800, 2400],
        loop=0,
        optimize=True,
    )
    return {"ok": result.ok, "fields": len(analysis.fields)}


def make_gui_screenshot(out: Path) -> bool:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return False
    from safektp.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    from PySide6.QtCore import QSettings

    settings = QSettings(str(out / "_tmp_settings.ini"), QSettings.Format.IniFormat)
    win = MainWindow(threaded=False, qsettings=settings)
    win.show()
    for _ in range(10):
        app.processEvents()
    img, _ = generate(SEED, KINDS)
    tmp = out / "_tmp_ktp.png"
    img.save(tmp)
    try:
        win.open_image(tmp)
        win.wm_purpose.setText("KYC Bank Contoh")
        win.source_path = None  # jangan tampilkan path sementara
        for _ in range(10):
            app.processEvents()
        win.canvas.fit()
        app.processEvents()
        win.grab().save(str(out / "gui.png"))
    finally:
        win.close()
        tmp.unlink(missing_ok=True)
        (out / "_tmp_settings.ini").unlink(missing_ok=True)
    return True


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=Path("docs/screenshots"))
    p.add_argument("--no-gui", action="store_true")
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    info = make_images(args.out)
    print(f"before_after.png dan demo.gif ditulis ({info['fields']} kolom, aman={info['ok']})")
    if not args.no_gui and make_gui_screenshot(args.out):
        print("gui.png ditulis")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
