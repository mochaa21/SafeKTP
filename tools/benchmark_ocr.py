"""Benchmark engine OCR pada KTP SINTETIS.

Untuk setiap engine dan setiap gambar (kartu bersih + variasi augmentasi) diukur:

- ``nik_raw``     : NIK ground truth muncul persis di teks OCR mentah.
- ``nik_found``   : NIK ditemukan oleh ``find_niks`` (dengan koreksi O/0, I/1, dst).
- ``nik_box``     : kotak OCR yang memuat NIK tumpang tindih dengan kotak ground truth
                    (penting untuk sensor: teks benar tapi kotak salah = bocor).
- ``field_acc``   : rata-rata kolom (nama, alamat, dst) yang terbaca dengan kemiripan >= 0.9.
- ``sec/img``     : waktu inferensi per gambar (tanpa waktu memuat model).

Contoh:
    python tools/benchmark_ocr.py --engines rapidocr easyocr --count 10 \
        --out docs/benchmark-ocr.md
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from collections import defaultdict
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

from make_synthetic_ktp import AUGMENTATIONS, generate
from safektp.detect.nik import find_niks
from safektp.ocr.engine import EngineUnavailable, OcrResult, get_engine

TODAY = date(2026, 12, 19)
FIELD_THRESHOLD = 0.9
# Variasi gabungan: foto HP miring, buram karena resolusi rendah, gelap, dan bernoise.
HARD = ["rotate", "lowres", "dark", "noise"]


def _norm(s: str) -> str:
    return "".join(s.upper().split())


def _overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def score(res: OcrResult, rec, nik_box_gt: tuple[int, int, int, int] | None) -> dict:
    text_norm = _norm(res.text)
    found = {m.info.nik for m in find_niks(res.text, today=TODAY)}
    nik_box = False
    for b in res.boxes:
        if any(m.info.nik == rec.nik for m in find_niks(b.text, today=TODAY)):
            # Box hanya dinilai pada kartu tanpa rotasi (ground truth berlaku untuk kartu tegak).
            nik_box = nik_box_gt is None or _overlap(b.bbox, nik_box_gt)
            break
    box_texts = [_norm(b.text) for b in res.boxes]
    hits = []
    for f in rec.fields[1:]:
        target = _norm(f.value)
        best = max((SequenceMatcher(None, target, t).ratio() for t in box_texts if t), default=0.0)
        # Nilai bisa bergabung dengan label/titik dua di satu kotak -> cek substring juga.
        hits.append(best >= FIELD_THRESHOLD or target in text_norm)
    return {
        "nik_raw": rec.nik in text_norm,
        "nik_found": rec.nik in found,
        "nik_box": nik_box,
        "field_acc": sum(hits) / len(hits),
        "sec": res.elapsed,
    }


def run(engines: list[str], count: int, seed: int, allow_download: bool) -> dict:
    variant_kinds = {"clean": [], **{a: [a] for a in AUGMENTATIONS}, "berat": HARD}
    variants = list(variant_kinds)
    samples = []
    for i in range(count):
        for v, kinds in variant_kinds.items():
            img, rec = generate(seed + i, kinds)
            gt_box = None if "rotate" in kinds else rec.fields[0].value_box
            samples.append((v, img, rec, gt_box))

    report: dict = {"count": count, "seed": seed, "variants": variants, "engines": {}}
    for name in engines:
        kwargs = {"allow_download": True} if name == "easyocr" and allow_download else {}
        t0 = time.perf_counter()
        try:
            engine = get_engine(name, **kwargs)
        except EngineUnavailable as e:
            print(f"[lewati] {name}: {e}")
            report["engines"][name] = {"error": str(e)}
            continue
        load = time.perf_counter() - t0
        engine.recognize(samples[0][1])  # pemanasan
        per_variant: dict[str, list[dict]] = defaultdict(list)
        for k, (v, img, rec, gt_box) in enumerate(samples, 1):
            per_variant[v].append(score(engine.recognize(img), rec, gt_box))
            print(f"\r{name}: {k}/{len(samples)}", end="", flush=True)
        print()
        report["engines"][name] = {
            "load_sec": load,
            "variants": {v: _aggregate(rows) for v, rows in per_variant.items()},
            "overall": _aggregate([r for rows in per_variant.values() for r in rows]),
        }
    return report


def _aggregate(rows: list[dict]) -> dict:
    return {
        "n": len(rows),
        "nik_raw": sum(r["nik_raw"] for r in rows) / len(rows),
        "nik_found": sum(r["nik_found"] for r in rows) / len(rows),
        "nik_box": sum(r["nik_box"] for r in rows) / len(rows),
        "field_acc": statistics.mean(r["field_acc"] for r in rows),
        "sec_per_img": statistics.mean(r["sec"] for r in rows),
    }


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def to_markdown(report: dict) -> str:
    ok = {k: v for k, v in report["engines"].items() if "error" not in v}
    lines = [
        "# Benchmark OCR pada KTP sintetis",
        "",
        f"Dibuat oleh `tools/benchmark_ocr.py` pada {date.today().isoformat()}. "
        f"{report['count']} KTP fiktif (seed {report['seed']}) x {len(report['variants'])} "
        f"variasi ({', '.join(report['variants'])}) = "
        f"{report['count'] * len(report['variants'])} gambar per engine.",
        "",
        f"Mesin: {platform.system()} {platform.release()}, {platform.processor() or 'CPU'}, "
        f"Python {platform.python_version()}, CPU saja (tanpa GPU).",
        "",
        "## Ringkasan",
        "",
        "| Engine | NIK mentah | NIK + koreksi | Kotak NIK tepat | Kolom lain | detik/gambar "
        "| Muat model (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, r in ok.items():
        o = r["overall"]
        lines.append(
            f"| {name} | {_pct(o['nik_raw'])} | {_pct(o['nik_found'])} | {_pct(o['nik_box'])} "
            f"| {_pct(o['field_acc'])} | {o['sec_per_img']:.2f} | {r['load_sec']:.1f} |"
        )
    lines += ["", "## Per variasi (NIK + koreksi / kolom lain)", ""]
    header = "| Variasi | " + " | ".join(ok) + " |"
    lines += [header, "|---|" + "---|" * len(ok)]
    for v in report["variants"]:
        cells = [
            f"{_pct(r['variants'][v]['nik_found'])} / {_pct(r['variants'][v]['field_acc'])}"
            for r in ok.values()
        ]
        lines.append(f"| {v} | " + " | ".join(cells) + " |")
    skipped = {k: v["error"] for k, v in report["engines"].items() if "error" in v}
    if skipped:
        lines += ["", "Dilewati: " + "; ".join(f"{k} ({e})" for k, e in skipped.items())]
    lines += [
        "",
        "## Definisi metrik",
        "",
        "- **NIK mentah**: 16 digit NIK muncul persis di teks OCR tanpa koreksi.",
        "- **NIK + koreksi**: NIK ditemukan `find_niks` (koreksi O/0, I/1, dll).",
        "  Ini metrik *recall deteksi NIK* dari SPEC (target >= 95%).",
        "- **Kotak NIK tepat**: kotak OCR berisi NIK tumpang tindih dengan kotak ground truth",
        "  (variasi dengan rotasi hanya dicek teksnya).",
        f"- **berat**: gabungan {', '.join(HARD)}.",
        f"- **Kolom lain**: proporsi 13 kolom (nama, TTL, alamat, ...) yang terbaca dengan "
        f"kemiripan >= {FIELD_THRESHOLD}.",
        "- **detik/gambar**: waktu inferensi rata-rata, tanpa memuat model.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Benchmark OCR pada KTP sintetis")
    p.add_argument("--engines", nargs="+", default=["rapidocr", "easyocr"])
    p.add_argument("--count", type=int, default=10)
    p.add_argument("--seed", type=int, default=1000)
    p.add_argument("--out", type=Path, default=Path("docs/benchmark-ocr.md"))
    p.add_argument(
        "--allow-download",
        action="store_true",
        help="izinkan EasyOCR mengunduh model sekali (hanya untuk setup dev)",
    )
    args = p.parse_args(argv)
    report = run(args.engines, args.count, args.seed, args.allow_download)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(to_markdown(report), encoding="utf-8")
    args.out.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Hasil ditulis ke {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
