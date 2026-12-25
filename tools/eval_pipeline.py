"""Evaluasi alur lengkap SafeKTP pada dokumen SINTETIS (metrik untuk README).

Untuk setiap jenis dokumen (KTP, SIM, NPWP, KK) x kartu x variasi foto:

1. OCR + deteksi otomatis jenis dokumen + deteksi kolom:
   - apakah jenis dokumen ditebak benar?
   - apakah SEMUA nomor identitas ditemukan (NIK; No. SIM; NPWP & NIK; No. KK & NIK semua
     anggota)? (recall nomor identitas)
2. Sensor preset "maksimal" (hitam) -> OCR ulang -> apakah nomor identitas/potongannya atau
   wajah masih terbaca? (tingkat lolos sensor)
3. Cek ground truth langsung pada piksel (termasuk kartu miring): apakah kotak nomor identitas dan
   pas foto asli benar-benar tertutup?
4. Kegagalan diam-diam: ada nomor yang pikselnya tidak tertutup DAN aplikasi tidak
   memperingatkan apa pun (tidak ada peringatan nomor hilang maupun kebocoran).

Contoh:
    python tools/eval_pipeline.py --count 10 --out docs/evaluation.md
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import random
import re
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import synthetic_docs
from make_synthetic_ktp import AUGMENTATIONS
from make_synthetic_ktp import generate as generate_ktp
from safektp.ocr.engine import get_engine
from safektp.pipeline import analyze, build_plan, render, verify
from safektp.presets import PRESETS
from safektp.redact.boxes import Mode

TODAY = date(2026, 12, 19)
HARD = ["rotate", "lowres", "dark", "noise"]
DOCS = ["ktp", "sim", "npwp", "kk"]
SEEDS = {"ktp": 5000, "sim": 5100, "npwp": 5200, "kk": 5300}
ID_TITLES = {
    "ktp": "NIK",
    "sim": "No. SIM",
    "npwp": "NPWP + NIK",
    "kk": "No. KK + NIK semua anggota",
}


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def generate(doc: str, seed: int, kinds: list[str]):
    """Gambar + daftar (key, nilai, kotak) nomor identitas + kotak pas foto (atau None)."""
    if doc == "ktp":
        img, rec = generate_ktp(seed, kinds)
        ids = [("nik", rec.nik, rec.fields[0].value_box)]
        return img, ids, rec.photo_box
    img, rec = synthetic_docs.generate(doc, seed, kinds)
    id_keys = {"sim": {"no_sim"}, "npwp": {"npwp", "nik"}, "kk": {"no_kk", "nik"}}[doc]
    ids = [(f.key, f.value, f.value_box) for f in rec.fields if f.key in id_keys]
    return img, ids, rec.photo_box


def gt_mapper(size: tuple[int, int], seed: int, kinds: list[str], out_size: tuple[int, int]):
    """Fungsi titik kartu tegak -> titik gambar akhir (mengulang sudut acak dari ``augment``)."""
    if "rotate" not in kinds:
        return lambda x, y: (x, y)
    if kinds[0] != "rotate":
        raise ValueError("rotate harus augmentasi pertama supaya sudutnya bisa diulang")
    a = math.radians(random.Random(seed * 7919 + 1).uniform(-6, 6))
    c, s = math.cos(a), math.sin(a)
    (w, h), (ow, oh) = size, out_size

    def fwd(x: float, y: float) -> tuple[float, float]:  # PIL: berlawanan jarum jam
        dx, dy = x - w / 2, y - h / 2
        return dx * c + dy * s + ow / 2, -dx * s + dy * c + oh / 2

    return fwd


def box_covered(redacted, box, fwd=lambda x, y: (x, y)) -> bool:
    x0, y0, x1, y1 = box
    mask = Image.new("L", redacted.size, 0)
    quad = [fwd(x0, y0), fwd(x1 - 1, y0), fwd(x1 - 1, y1 - 1), fwd(x0, y1 - 1)]
    ImageDraw.Draw(mask).polygon(quad, fill=255)
    region = np.asarray(redacted.convert("L"))[np.asarray(mask) > 0]
    return bool((region < 40).mean() > 0.97)


VARIANTS = {"clean": [], **{a: [a] for a in AUGMENTATIONS}, "berat": HARD}
_engine = None  # satu engine per proses pekerja


def _init_worker(engine_name: str, threads: int) -> None:
    """Batasi thread OCR per proses; tanpa ini semua proses berebut seluruh inti CPU."""
    global _engine
    import cv2
    import onnxruntime

    original = onnxruntime.InferenceSession

    def limited(*args, sess_options=None, **kwargs):
        sess_options = sess_options or onnxruntime.SessionOptions()
        sess_options.intra_op_num_threads = threads
        return original(*args, sess_options=sess_options, **kwargs)

    onnxruntime.InferenceSession = limited
    cv2.setNumThreads(threads)
    _engine = get_engine(engine_name)


def eval_image(task: tuple[str, int, str]) -> dict:
    doc, seed, variant = task
    kinds = VARIANTS[variant]
    preset = PRESETS["maksimal"]
    img, ids, photo_box = generate(doc, seed, kinds)
    analysis = analyze(_engine, img, today=TODAY)
    found = defaultdict(set)
    for f in analysis.fields:
        found[f.key].add(_digits(f.value_text))
    detected = all(_digits(val) in found[key] for key, val, _ in ids)
    plan = build_plan(analysis, preset, Mode.BLACK)
    redacted = render(img, plan)
    result = verify(_engine, redacted, analysis, plan, TODAY, preset.redact_keys)
    upright_size = generate(doc, seed, [])[0].size
    fwd = gt_mapper(upright_size, seed, kinds, img.size)
    covered = all(box_covered(redacted.redacted, b, fwd) for _, _, b in ids)
    warned = bool(analysis.missing_ids) or analysis.table_estimated or result.critical
    return {
        "doc_ok": analysis.doc.key == doc,
        "detected": detected,
        "leak_ocr": result.critical,
        "covered_gt": covered,
        "silent": not covered and not warned,
        "estimated": analysis.table_estimated,
        "face_gt": box_covered(redacted.redacted, photo_box, fwd) if photo_box else None,
    }


def run(docs: list[str], count: int, engine_name: str, jobs: int) -> dict:
    tasks = [(d, SEEDS[d] + i, v) for d in docs for i in range(count) for v in VARIANTS]
    rows: dict[str, dict[str, list[dict]]] = {d: defaultdict(list) for d in docs}
    threads = max(1, (os.cpu_count() or 2) // (2 * jobs))
    t0 = time.perf_counter()
    with ProcessPoolExecutor(jobs, initializer=_init_worker, initargs=(engine_name, threads)) as ex:
        for k, (task, row) in enumerate(zip(tasks, ex.map(eval_image, tasks), strict=True), 1):
            rows[task[0]][task[2]].append(row)
            print(f"\r{k}/{len(tasks)}", end="", flush=True)
    print()
    return {
        "count": count,
        "seeds": {d: SEEDS[d] for d in docs},
        "engine": _engine_version(engine_name),
        "seconds": time.perf_counter() - t0,
        "docs": {
            d: {
                "variants": {v: _agg(r) for v, r in rows[d].items()},
                "overall": _agg([x for r in rows[d].values() for x in r]),
            }
            for d in docs
        },
    }


def _ratio(rows: list[dict], key: str, want: bool = True) -> tuple[float, int]:
    vals = [r[key] for r in rows if r[key] is not None]
    if not vals:
        return 0.0, 0
    return sum(v == want for v in vals) / len(vals), len(vals)


def _agg(rows: list[dict]) -> dict:
    detected = [r for r in rows if r["detected"]]
    face, face_n = _ratio(rows, "face_gt", False)
    gt, gt_n = _ratio(rows, "covered_gt", False)
    return {
        "n": len(rows),
        "doc_accuracy": sum(r["doc_ok"] for r in rows) / len(rows),
        "id_recall": sum(r["detected"] for r in rows) / len(rows),
        # lolos sensor dihitung atas kartu yang nomornya terdeteksi (yang tidak terdeteksi sudah
        # tercatat sebagai kegagalan recall dan memicu peringatan di aplikasi)
        "leak_rate": (sum(r["leak_ocr"] for r in detected) / len(detected)) if detected else 0.0,
        "gt_uncovered": gt,
        "gt_n": gt_n,
        "silent_rate": sum(r["silent"] for r in rows) / len(rows),
        "table_estimated": sum(r["estimated"] for r in rows) / len(rows),
        "face_uncovered": face,
        "face_n": face_n,
    }


def _engine_version(name: str) -> str:
    package = {"rapidocr": "rapidocr-onnxruntime"}.get(name, name)
    try:
        return f"{name} {version(package)}"
    except PackageNotFoundError:
        return name


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def to_markdown(r: dict) -> str:
    n_total = sum(d["overall"]["n"] for d in r["docs"].values())
    lines = [
        "# Evaluasi SafeKTP pada dokumen sintetis",
        "",
        f"Dibuat oleh `tools/eval_pipeline.py` pada {date.today().isoformat()} dengan engine "
        f"`{r['engine']}`. {r['count']} dokumen fiktif per jenis x 7 variasi foto = "
        f"{n_total} gambar. Jenis dokumen ditebak otomatis (tanpa `--doc`). "
        f"Mesin: {platform.system()} {platform.release()}, CPU. "
        f"Durasi {r['seconds'] / 60:.1f} menit.",
        "",
        "| Dokumen | Nomor identitas | Jenis dokumen benar | Recall nomor | Lolos sensor "
        "| Nomor tidak tertutup (GT) | Tanpa peringatan | Foto tidak tertutup (GT) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for doc, d in r["docs"].items():
        o = d["overall"]
        face = _pct(o["face_uncovered"]) if o["face_n"] else "tanpa foto"
        lines.append(
            f"| {doc.upper()} | {ID_TITLES[doc]} | {_pct(o['doc_accuracy'])} "
            f"| **{_pct(o['id_recall'])}** | **{_pct(o['leak_rate'])}** "
            f"| {_pct(o['gt_uncovered'])} | {_pct(o['silent_rate'])} | {face} |"
        )
    lines += ["", "Target SPEC: recall >= 95%, lolos sensor 0%.", ""]
    for doc, d in r["docs"].items():
        lines += [
            f"## {doc.upper()} per variasi",
            "",
            "| Variasi | n | Jenis benar | Recall nomor | Lolos sensor | Tidak tertutup (GT) "
            "| Tanpa peringatan |",
            "|---|---|---|---|---|---|---|",
        ]
        for v, a in d["variants"].items():
            lines.append(
                f"| {v} | {a['n']} | {_pct(a['doc_accuracy'])} | {_pct(a['id_recall'])} "
                f"| {_pct(a['leak_rate'])} | {_pct(a['gt_uncovered'])} "
                f"| {_pct(a['silent_rate'])} |"
            )
        lines.append("")
    lines += [
        "## Catatan",
        "",
        "- Preset `maksimal`, mode hitam solid. Lolos sensor = verifikasi OCR ulang menemukan",
        "  nomor identitas utuh/potongan >= 6 digit, atau detektor wajah masih menemukan wajah;",
        "  dihitung atas dokumen yang nomornya terdeteksi.",
        "- Recall nomor = SEMUA nomor identitas dokumen itu ditemukan (untuk KK: No. KK dan NIK",
        "  setiap anggota keluarga).",
        "- Cek ground truth (GT) memeriksa piksel kotak asli tertutup hitam, termasuk pada kartu",
        "  miring, dan dihitung atas SEMUA dokumen (juga yang nomornya tidak terdeteksi).",
        "- Tanpa peringatan = ada nomor yang tidak tertutup dan aplikasi tidak memperingatkan.",
        "- Pas foto pada dokumen sintetis adalah wajah kartun gambaran kode, bukan foto orang.",
        f"- Variasi `berat` = gabungan {', '.join(HARD)}.",
        "- Dokumen sintetis lebih bersih dan tata letaknya hanya meniru struktur umum; angka ini",
        "  batas atas, bukan jaminan untuk foto dokumen asli.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Evaluasi alur SafeKTP pada dokumen sintetis")
    p.add_argument("--count", type=int, default=10)
    p.add_argument("--docs", default=",".join(DOCS), help="mis. ktp,sim")
    p.add_argument("--engine", default="rapidocr")
    default_jobs = max(1, (os.cpu_count() or 2) // 4)
    p.add_argument("--jobs", type=int, default=default_jobs, help="jumlah proses paralel")
    p.add_argument("--out", type=Path, default=Path("docs/evaluation.md"))
    args = p.parse_args(argv)
    report = run(args.docs.split(","), args.count, args.engine, args.jobs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(to_markdown(report), encoding="utf-8")
    args.out.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Hasil ditulis ke {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
