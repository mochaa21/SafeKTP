"""Evaluasi alur lengkap SafeKTP pada KTP SINTETIS (metrik untuk README).

Untuk setiap kartu x variasi foto:
1. OCR + deteksi kolom -> apakah NIK ditemukan dengan benar? (recall deteksi NIK)
2. Sensor preset "maksimal" (hitam) -> OCR ulang -> apakah NIK/potongannya masih terbaca?
   (tingkat lolos sensor; dihitung dari OCR, dan juga dicek langsung dengan ground truth:
   apakah kotak NIK asli benar-benar tertutup)

Contoh:
    python tools/eval_pipeline.py --count 15 --out docs/evaluation.md
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

from make_synthetic_ktp import AUGMENTATIONS, generate
from safektp.ocr.engine import get_engine
from safektp.pipeline import analyze, build_plan, render, verify
from safektp.presets import PRESETS
from safektp.redact.boxes import Mode

TODAY = date(2026, 12, 19)
HARD = ["rotate", "lowres", "dark", "noise"]


def nik_box_covered(redacted, rec, kinds: list[str]) -> bool | None:
    """Cek ground truth: piksel teks NIK asli tertutup hitam (hanya kartu tanpa rotasi)."""
    if "rotate" in kinds:
        return None
    x0, y0, x1, y1 = rec.fields[0].value_box
    region = np.asarray(redacted.convert("L"))[y0:y1, x0:x1]
    return bool((region < 40).mean() > 0.97)


def run(count: int, seed: int, engine_name: str) -> dict:
    engine = get_engine(engine_name)
    preset = PRESETS["maksimal"]
    variants = {"clean": [], **{a: [a] for a in AUGMENTATIONS}, "berat": HARD}
    rows: dict[str, list[dict]] = defaultdict(list)
    t0 = time.perf_counter()
    total = count * len(variants)
    k = 0
    for i in range(count):
        for v, kinds in variants.items():
            k += 1
            img, rec = generate(seed + i, kinds)
            analysis = analyze(engine, img, today=TODAY)
            found = [f.value_text for f in analysis.fields if f.key == "nik"]
            detected = rec.nik in found
            plan = build_plan(analysis, preset, Mode.BLACK)
            rendered = render(img, plan)
            result = verify(engine, rendered, analysis, plan, TODAY, preset.redact_keys)
            rows[v].append(
                {
                    "detected": detected,
                    "leak_ocr": result.critical,
                    "covered_gt": nik_box_covered(rendered.redacted, rec, kinds),
                }
            )
            print(f"\r{k}/{total}", end="", flush=True)
    print()
    return {
        "count": count,
        "seed": seed,
        "engine": engine_name,
        "seconds": time.perf_counter() - t0,
        "variants": {v: _agg(r) for v, r in rows.items()},
        "overall": _agg([x for r in rows.values() for x in r]),
    }


def _agg(rows: list[dict]) -> dict:
    gt = [r["covered_gt"] for r in rows if r["covered_gt"] is not None]
    detected = [r for r in rows if r["detected"]]
    return {
        "n": len(rows),
        "nik_recall": sum(r["detected"] for r in rows) / len(rows),
        # lolos sensor dihitung atas kartu yang NIK-nya terdeteksi (yang tidak terdeteksi sudah
        # tercatat sebagai kegagalan recall dan memicu peringatan di aplikasi)
        "leak_rate": (sum(r["leak_ocr"] for r in detected) / len(detected)) if detected else 0.0,
        "gt_uncovered": (sum(not c for c in gt) / len(gt)) if gt else 0.0,
        "gt_n": len(gt),
    }


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def to_markdown(r: dict) -> str:
    o = r["overall"]
    lines = [
        "# Evaluasi SafeKTP pada KTP sintetis",
        "",
        f"Dibuat oleh `tools/eval_pipeline.py` pada {date.today().isoformat()} dengan engine "
        f"`{r['engine']}`. {r['count']} KTP fiktif (seed {r['seed']}) x "
        f"{len(r['variants'])} variasi = {o['n']} gambar. "
        f"Mesin: {platform.system()} {platform.release()}, CPU. "
        f"Durasi {r['seconds'] / 60:.1f} menit.",
        "",
        "| Metrik | Hasil | Target SPEC |",
        "|---|---|---|",
        f"| Recall deteksi NIK | **{_pct(o['nik_recall'])}** | >= 95% |",
        f"| Lolos sensor (NIK terbaca ulang setelah sensor) | **{_pct(o['leak_rate'])}** | 0% |",
        f"| Kotak NIK asli tidak tertutup (cek ground truth, {o['gt_n']} kartu tegak) "
        f"| **{_pct(o['gt_uncovered'])}** | 0% |",
        "",
        "## Per variasi",
        "",
        "| Variasi | n | Recall NIK | Lolos sensor | Tidak tertutup (GT) |",
        "|---|---|---|---|---|",
    ]
    for v, a in r["variants"].items():
        gt = _pct(a["gt_uncovered"]) if a["gt_n"] else "n/a (miring)"
        lines.append(
            f"| {v} | {a['n']} | {_pct(a['nik_recall'])} | {_pct(a['leak_rate'])} | {gt} |"
        )
    lines += [
        "",
        "## Catatan",
        "",
        "- Preset `maksimal`, mode hitam solid. Lolos sensor = verifikasi OCR ulang menemukan NIK",
        "  utuh atau potongan >= 6 digit, dihitung atas kartu yang NIK-nya terdeteksi.",
        "- Kartu yang NIK-nya tidak terdeteksi tidak disensor otomatis; aplikasi menampilkan",
        "  peringatan agar pengguna menggambar kotak manual.",
        f"- Variasi `berat` = gabungan {', '.join(HARD)}.",
        "- KTP sintetis lebih bersih daripada foto asli; angka ini batas atas, bukan jaminan.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Evaluasi alur SafeKTP pada KTP sintetis")
    p.add_argument("--count", type=int, default=15)
    p.add_argument("--seed", type=int, default=5000)
    p.add_argument("--engine", default="rapidocr")
    p.add_argument("--out", type=Path, default=Path("docs/evaluation.md"))
    args = p.parse_args(argv)
    report = run(args.count, args.seed, args.engine)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(to_markdown(report), encoding="utf-8")
    args.out.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Hasil ditulis ke {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
