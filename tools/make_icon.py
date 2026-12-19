"""Tulis ikon aplikasi ke file .ico (untuk PyInstaller). File hasil tidak di-commit."""

from __future__ import annotations

import sys
from pathlib import Path

from safektp.ui.icon import save_ico


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    out = Path(args[0] if args else "build/safektp.ico")
    out.parent.mkdir(parents=True, exist_ok=True)
    save_ico(str(out))
    print(f"Ikon ditulis ke {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
