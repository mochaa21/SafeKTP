"""Abstraksi OCR: satu antarmuka untuk beberapa engine yang bisa diganti.

Setiap engine mengembalikan :class:`OcrResult` berisi daftar :class:`OcrBox`
(teks + kotak + confidence) dengan koordinat piksel gambar masukan.

Engine yang didukung (semua berjalan lokal):

- ``rapidocr``  : RapidOCR (PaddleOCR via ONNX Runtime). ``pip install safektp[rapidocr]``
- ``easyocr``   : EasyOCR (PyTorch). ``pip install safektp[easyocr]``
- ``tesseract`` : Tesseract + data bahasa ``ind``. Butuh program tesseract terpasang.

Privasi: engine tidak pernah mengunduh apa pun saat dipakai, kecuali secara eksplisit
diizinkan lewat ``allow_download=True`` (sekali saat setup model EasyOCR).
"""

from __future__ import annotations

import importlib
import math
import sys
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

ImageInput = Image.Image | np.ndarray | str | Path
Point = tuple[float, float]


class EngineUnavailable(RuntimeError):
    """Engine OCR tidak terpasang atau modelnya belum tersedia secara lokal."""


@dataclass(frozen=True)
class OcrBox:
    text: str
    confidence: float  # 0..1
    quad: tuple[Point, Point, Point, Point]  # kiri-atas, kanan-atas, kanan-bawah, kiri-bawah

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        """Kotak sejajar sumbu (x0, y0, x1, y1) yang membungkus ``quad``."""
        xs = [p[0] for p in self.quad]
        ys = [p[1] for p in self.quad]
        return (math.floor(min(xs)), math.floor(min(ys)), math.ceil(max(xs)), math.ceil(max(ys)))

    @classmethod
    def from_rect(cls, text: str, confidence: float, x0: float, y0: float, x1: float, y1: float):
        return cls(text, confidence, ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))


@dataclass
class OcrResult:
    engine: str
    boxes: list[OcrBox] = field(default_factory=list)
    elapsed: float = 0.0  # detik, hanya waktu inferensi
    image_size: tuple[int, int] = (0, 0)

    @property
    def text(self) -> str:
        """Teks gabungan, diurutkan per baris (atas ke bawah, lalu kiri ke kanan)."""
        return "\n".join(" ".join(b.text for b in line) for line in self.lines())

    def lines(self, tolerance: float = 0.5) -> list[list[OcrBox]]:
        """Kelompokkan kotak menjadi baris berdasarkan tumpang tindih vertikal."""
        rows: list[list[OcrBox]] = []
        for box in sorted(self.boxes, key=lambda b: (b.bbox[1] + b.bbox[3]) / 2):
            _, y0, _, y1 = box.bbox
            cy = (y0 + y1) / 2
            for row in rows:
                ry0 = min(b.bbox[1] for b in row)
                ry1 = max(b.bbox[3] for b in row)
                if ry0 - (ry1 - ry0) * tolerance <= cy <= ry1 + (ry1 - ry0) * tolerance:
                    row.append(box)
                    break
            else:
                rows.append([box])
        return [sorted(r, key=lambda b: b.bbox[0]) for r in rows]


def to_bgr_array(image: ImageInput) -> np.ndarray:
    """Ubah masukan apa pun menjadi array uint8 BGR (format yang diharapkan engine)."""
    if isinstance(image, str | Path):
        image = Image.open(image)
    if isinstance(image, Image.Image):
        arr = np.asarray(image.convert("RGB"))
        return np.ascontiguousarray(arr[:, :, ::-1])
    arr = np.asarray(image)
    if arr.ndim == 2:
        arr = np.stack([arr] * 3, axis=-1)
    if arr.shape[2] == 4:
        arr = arr[:, :, :3]
    return np.ascontiguousarray(arr.astype(np.uint8))


class OcrEngine(ABC):
    name: str = "base"

    @abstractmethod
    def _run(self, bgr: np.ndarray) -> list[OcrBox]: ...

    def recognize(self, image: ImageInput) -> OcrResult:
        bgr = to_bgr_array(image)
        t0 = time.perf_counter()
        boxes = [b for b in self._run(bgr) if b.text.strip()]
        elapsed = time.perf_counter() - t0
        h, w = bgr.shape[:2]
        return OcrResult(self.name, boxes, elapsed, (w, h))


def _quad(points: Sequence[Sequence[float]]) -> tuple[Point, Point, Point, Point]:
    p = [(float(x), float(y)) for x, y in points]
    return (p[0], p[1], p[2], p[3])


def _alias_rapidocr_submodules() -> None:
    """RapidOCR 1.2.x memuat submodul lewat nama level atas (``ch_ppocr_v3_det``) dengan
    mengubah ``sys.path``. Di dalam ``.exe`` PyInstaller cara itu gagal, jadi daftarkan alias
    ke submodul paketnya. Tidak berpengaruh saat berjalan dari source.
    """
    if not getattr(sys, "frozen", False):
        return
    for name in ("ch_ppocr_v2_cls", "ch_ppocr_v3_det", "ch_ppocr_v3_rec"):
        if name not in sys.modules:
            try:
                sys.modules[name] = importlib.import_module(f"rapidocr_onnxruntime.{name}")
            except ImportError:
                continue


class RapidOcrEngine(OcrEngine):
    """RapidOCR (ONNX).

    Foto HP (12 MP ke atas) diperkecil hanya untuk tahap *mencari* letak teks; tahap membaca
    tetap memakai potongan resolusi penuh.
    """

    name = "rapidocr"
    MAX_SEARCH_SIDE = 2560

    def __init__(self, **kwargs: Any) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as e:
            raise EngineUnavailable("pip install safektp[rapidocr]") from e
        _alias_rapidocr_submodules()
        self._ocr = RapidOCR(**kwargs)
        self._lock = threading.Lock()  # setelan ukuran di bawah berlaku per gambar
        ops = getattr(getattr(self._ocr, "text_detector", None), "preprocess_op", [])
        self._resize = next((op for op in ops if hasattr(op, "limit_side_len")), None)
        if self._resize is not None:
            self._default_limit = (self._resize.limit_type, self._resize.limit_side_len)

    def _run(self, bgr: np.ndarray) -> list[OcrBox]:
        with self._lock:
            if self._resize is not None:
                large = max(bgr.shape[:2]) > self.MAX_SEARCH_SIDE
                limit = ("max", self.MAX_SEARCH_SIDE) if large else self._default_limit
                self._resize.limit_type, self._resize.limit_side_len = limit
            result, _ = self._ocr(bgr)
        return [OcrBox(str(text), float(score), _quad(pts)) for pts, text, score in result or []]


class EasyOcrEngine(OcrEngine):
    name = "easyocr"

    def __init__(
        self,
        languages: Sequence[str] = ("id", "en"),
        *,
        allow_download: bool = False,
        gpu: bool = False,
    ) -> None:
        try:
            import easyocr
        except ImportError as e:
            raise EngineUnavailable("pip install safektp[easyocr]") from e
        try:
            self._reader = easyocr.Reader(
                list(languages), gpu=gpu, verbose=False, download_enabled=allow_download
            )
        except FileNotFoundError as e:
            raise EngineUnavailable(
                "Model EasyOCR belum ada. Jalankan sekali dengan allow_download=True."
            ) from e

    def _run(self, bgr: np.ndarray) -> list[OcrBox]:
        out = self._reader.readtext(bgr)
        return [OcrBox(str(text), float(conf), _quad(pts)) for pts, text, conf in out]


class TesseractEngine(OcrEngine):
    name = "tesseract"

    def __init__(self, lang: str = "ind", config: str = "--psm 6") -> None:
        try:
            import pytesseract
        except ImportError as e:
            raise EngineUnavailable("pip install safektp[tesseract]") from e
        try:
            langs = pytesseract.get_languages(config="")
        except pytesseract.TesseractNotFoundError as e:
            raise EngineUnavailable("Program tesseract tidak ditemukan di PATH.") from e
        if lang not in langs:
            raise EngineUnavailable(f"Data bahasa tesseract '{lang}' belum terpasang.")
        self._pt = pytesseract
        self.lang = lang
        self.config = config

    def _run(self, bgr: np.ndarray) -> list[OcrBox]:
        rgb = bgr[:, :, ::-1]
        d = self._pt.image_to_data(
            rgb, lang=self.lang, config=self.config, output_type=self._pt.Output.DICT
        )
        # Gabungkan kata menjadi baris (block, par, line) supaya setara dengan engine lain.
        lines: dict[tuple[int, int, int], list[int]] = {}
        for i, word in enumerate(d["text"]):
            if word.strip() and float(d["conf"][i]) >= 0:
                lines.setdefault((d["block_num"][i], d["par_num"][i], d["line_num"][i]), []).append(
                    i
                )
        boxes = []
        for idx in lines.values():
            x0 = min(d["left"][i] for i in idx)
            y0 = min(d["top"][i] for i in idx)
            x1 = max(d["left"][i] + d["width"][i] for i in idx)
            y1 = max(d["top"][i] + d["height"][i] for i in idx)
            text = " ".join(d["text"][i] for i in idx)
            conf = sum(float(d["conf"][i]) for i in idx) / len(idx) / 100
            boxes.append(OcrBox.from_rect(text, conf, x0, y0, x1, y1))
        return boxes


ENGINES: dict[str, Callable[..., OcrEngine]] = {
    RapidOcrEngine.name: RapidOcrEngine,
    EasyOcrEngine.name: EasyOcrEngine,
    TesseractEngine.name: TesseractEngine,
}
DEFAULT_ENGINE = "rapidocr"


def get_engine(name: str = DEFAULT_ENGINE, **kwargs: Any) -> OcrEngine:
    """Buat engine berdasarkan nama. Melempar :class:`EngineUnavailable` jika tidak bisa."""
    try:
        factory = ENGINES[name]
    except KeyError as e:
        raise ValueError(f"engine tidak dikenal: {name!r}; pilihan: {sorted(ENGINES)}") from e
    return factory(**kwargs)


def available_engines() -> list[str]:
    """Nama engine yang bisa dibuat di mesin ini (tanpa mengunduh apa pun)."""
    ok = []
    for name in ENGINES:
        try:
            get_engine(name)
        except EngineUnavailable:
            continue
        ok.append(name)
    return ok
