"""Pengaman repo: tolak file gambar/PDF yang mungkin berisi dokumen identitas asli.

Dipakai oleh pre-commit dan CI. Hanya gambar di docs/screenshots/ yang boleh di-commit
(dan itu pun harus berasal dari KTP sintetis).
"""

from __future__ import annotations

import sys
from pathlib import PurePosixPath

BLOCKED_SUFFIXES = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
    ".heic",
    ".pdf",
}
ALLOWED_DIRS = ("docs/screenshots/",)


def blocked(paths: list[str]) -> list[str]:
    bad = []
    for raw in paths:
        p = PurePosixPath(raw.replace("\\", "/"))
        if p.suffix.lower() in BLOCKED_SUFFIXES and not str(p).startswith(ALLOWED_DIRS):
            bad.append(str(p))
    return bad


def main(argv: list[str]) -> int:
    bad = blocked(argv)
    if bad:
        print("Ditolak: file berikut mungkin berisi dokumen asli dan tidak boleh di-commit:")
        for b in bad:
            print(f"  - {b}")
        print("Fixture tes dibuat ulang dari tools/make_synthetic_ktp.py saat pytest berjalan.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
