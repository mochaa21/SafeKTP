# PyInstaller spec SafeKTP: satu folder berisi SafeKTP.exe (GUI) dan safektp-cli.exe (CLI).
#
#   python tools/make_icon.py build/safektp.ico
#   pyinstaller packaging/safektp.spec --noconfirm
#
# Hanya RapidOCR (ONNX) yang dibundel. EasyOCR/PyTorch dan Tesseract dikeluarkan supaya
# ukuran kecil; model RapidOCR sudah ada di dalam paketnya sehingga .exe jalan 100% offline.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 (disediakan PyInstaller)
ICON = ROOT / "build" / "safektp.ico"

EXCLUDES = [
    "easyocr", "torch", "torchvision", "pytesseract", "tkinter", "matplotlib", "scipy",
    "pandas", "IPython", "pytest", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.Qt3DCore", "PySide6.QtMultimedia",
]
datas = collect_data_files("rapidocr_onnxruntime") + [
    (str(ROOT / "src" / "safektp" / "models" / "face_detection_yunet_2023mar.onnx"), "safektp/models"),
]
hiddenimports = collect_submodules("rapidocr_onnxruntime")

# File besar yang tidak dipakai SafeKTP (video FFmpeg, Qt Quick/QML/PDF, OpenGL software,
# terjemahan Qt). Dibuang setelah analisis supaya ukuran rilis jauh lebih kecil.
DROP = (
    "opencv_videoio_ffmpeg",
    "opengl32sw",
    "qt6quick",
    "qt6qml",
    "qt6pdf",
    "qt6virtualkeyboard",
    "qt6opengl",
    "pyside6/translations",
)


def _keep(entry) -> bool:
    name = entry[0].replace(chr(92), "/").lower()  # chr(92) = backslash di path Windows
    return not any(d in name for d in DROP)


def analysis(script):
    a = Analysis(  # noqa: F821
        [str(ROOT / "packaging" / script)],
        pathex=[str(ROOT / "src")],
        datas=datas,
        hiddenimports=hiddenimports,
        excludes=EXCLUDES,
        noarchive=False,
    )
    a.binaries = [b for b in a.binaries if _keep(b)]
    a.datas = [d for d in a.datas if _keep(d)]
    return a


gui_a = analysis("gui_entry.py")
cli_a = analysis("cli_entry.py")

gui_exe = EXE(  # noqa: F821
    PYZ(gui_a.pure),  # noqa: F821
    gui_a.scripts,
    exclude_binaries=True,
    name="SafeKTP",
    console=False,
    icon=str(ICON) if ICON.exists() else None,
)
cli_exe = EXE(  # noqa: F821
    PYZ(cli_a.pure),  # noqa: F821
    cli_a.scripts,
    exclude_binaries=True,
    name="safektp-cli",
    console=True,
    icon=str(ICON) if ICON.exists() else None,
)
COLLECT(  # noqa: F821
    gui_exe, gui_a.binaries, gui_a.datas,
    cli_exe, cli_a.binaries, cli_a.datas,
    name="SafeKTP",
)
