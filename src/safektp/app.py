"""Entry GUI: ``safektp-gui [gambar]`` atau ``python -m safektp.app``."""

from __future__ import annotations

import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("GUI butuh PySide6: pip install safektp[gui]", file=sys.stderr)
        return 1
    from safektp.ui.main_window import MainWindow

    args = sys.argv[1:] if argv is None else argv
    app = QApplication.instance() or QApplication([sys.argv[0], *args])
    app.setApplicationName("SafeKTP")
    from safektp.ui.icon import app_icon

    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    if args:
        win.open_image(Path(args[0]))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
