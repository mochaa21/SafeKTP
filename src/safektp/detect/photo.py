"""Deteksi pas foto wajah pada dokumen identitas (offline).

1. **YuNet** (model ONNX bawaan, lewat ``cv2.FaceDetectorYN``) mencari wajah. Kotak wajah
   diperluas menjadi area pas foto (kepala, rambut/hijab, bahu) supaya sensor menutup semuanya.
2. Jika tidak ada wajah terdeteksi (foto buram, terpotong, atau hologram), area pas foto
   **diperkirakan dari tata letak kartu**: di kanan kolom nilai, di bawah kop, dan di atas tulisan
   tempat/tanggal terbit. Hasil ini ditandai ``source="layout"`` dan berkepercayaan rendah.

Semua kotak dikembalikan dalam koordinat piksel gambar asli.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

import numpy as np
from PIL import Image

from safektp.detect.fields import DetectedField
from safektp.ocr.engine import OcrResult, to_bgr_array

MODEL_NAME = "face_detection_yunet_2023mar.onnx"
SCORE_THRESHOLD = 0.6
MAX_SIDE = 1280  # gambar besar diperkecil dulu supaya cepat

# Perluasan kotak wajah YuNet (x, y, w, h) menjadi area pas foto, relatif terhadap w/h wajah.
EXPAND_LEFT = 0.6
EXPAND_RIGHT = 0.6
EXPAND_TOP = 0.7
EXPAND_BOTTOM = 1.0


@dataclass(frozen=True)
class PhotoRegion:
    bbox: tuple[int, int, int, int]
    source: str  # "face" atau "layout"
    confidence: float

    @property
    def quad(self):
        x0, y0, x1, y1 = self.bbox
        return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


class FaceDetectorUnavailable(RuntimeError):
    pass


def _model_path() -> str:
    ref = resources.files("safektp.models").joinpath(MODEL_NAME)
    path = str(ref)
    try:
        open(path, "rb").close()
    except OSError as e:
        raise FaceDetectorUnavailable(f"model {MODEL_NAME} tidak ditemukan") from e
    return path


@lru_cache(maxsize=1)
def _detector_factory():
    try:
        import cv2
    except ImportError as e:
        raise FaceDetectorUnavailable(
            "OpenCV belum terpasang (pip install safektp[rapidocr])"
        ) from e

    if not hasattr(cv2, "FaceDetectorYN"):
        raise FaceDetectorUnavailable("OpenCV tanpa FaceDetectorYN")
    return cv2, _model_path()


def detect_faces(
    image: Image.Image | np.ndarray, score_threshold: float = SCORE_THRESHOLD
) -> list[tuple[int, int, int, int, float]]:
    """Kembalikan wajah sebagai ``(x0, y0, x1, y1, skor)`` dalam koordinat gambar asli."""
    cv2, model = _detector_factory()
    bgr = to_bgr_array(image)
    h, w = bgr.shape[:2]
    scale = min(1.0, MAX_SIDE / max(h, w))
    if scale < 1.0:
        bgr = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    sh, sw = bgr.shape[:2]
    det = cv2.FaceDetectorYN.create(model, "", (sw, sh), score_threshold, 0.3, 50)
    _, faces = det.detect(bgr)
    out = []
    for f in faces if faces is not None else []:
        x, y, fw, fh = (float(v) / scale for v in f[:4])
        out.append((int(x), int(y), int(x + fw), int(y + fh), float(f[-1])))
    return out


def _expand_face(face: tuple[int, int, int, int, float], size: tuple[int, int]) -> PhotoRegion:
    x0, y0, x1, y1, score = face
    fw, fh = x1 - x0, y1 - y0
    w, h = size
    box = (
        max(0, int(x0 - fw * EXPAND_LEFT)),
        max(0, int(y0 - fh * EXPAND_TOP)),
        min(w, int(x1 + fw * EXPAND_RIGHT)),
        min(h, int(y1 + fh * EXPAND_BOTTOM)),
    )
    return PhotoRegion(box, "face", score)


def _clip_below_text(
    region: PhotoRegion, face: tuple[int, int, int, int, float], ocr: OcrResult
) -> PhotoRegion:
    """Jangan menutupi tulisan (tempat/tanggal terbit) yang ada di bawah wajah."""
    x0, y0, x1, y1 = region.bbox
    face_bottom = face[3]
    below = [
        b.bbox[1]
        for b in ocr.boxes
        if b.bbox[1] > face_bottom and b.bbox[0] < x1 and b.bbox[2] > x0 and b.bbox[1] < y1
    ]
    if below:
        y1 = max(face_bottom + 2, min(below) - 2)
    return PhotoRegion((x0, y0, x1, y1), region.source, region.confidence)


def _layout_region(
    fields: list[DetectedField], ocr: OcrResult, size: tuple[int, int]
) -> PhotoRegion | None:
    """Perkiraan area pas foto KTP dari posisi kolom (cadangan jika wajah tak terdeteksi)."""
    labeled = [f for f in fields if f.from_label]
    if len(labeled) < 4:
        return None
    w, h = size
    nik = next((f for f in labeled if f.key == "nik"), None)
    taken = {id(b) for f in fields for b in f.value_boxes} | {
        id(f.label_box) for f in fields if f.label_box is not None
    }
    # Pas foto KTP mulai di bawah baris NIK.
    top = (nik.bbox[3] if nik else min(f.bbox[1] for f in labeled)) + int(0.01 * h)
    value_right = sorted(f.bbox[2] for f in labeled)
    x0 = value_right[len(value_right) // 2] + int(0.04 * w)
    right_texts = [
        b for b in ocr.boxes if id(b) not in taken and b.bbox[0] >= x0 and b.bbox[1] > top
    ]
    bottom = min((b.bbox[1] for b in right_texts), default=int(top + 0.55 * h)) - int(0.01 * h)
    # Geser batas kiri melewati nilai kolom mana pun yang barisnya berada di rentang foto.
    for f in labeled:
        _fx0, fy0, fx1, fy1 = f.bbox
        if fy1 > top and fy0 < bottom and fx1 > x0:
            x0 = fx1 + int(0.02 * w)
    x1 = w - int(0.02 * w)
    if x1 - x0 < 0.1 * w or bottom - top < 0.15 * h:
        return None
    return PhotoRegion((x0, top, x1, bottom), "layout", 0.3)


def find_photo_regions(
    image: Image.Image,
    fields: list[DetectedField] | None = None,
    ocr: OcrResult | None = None,
    *,
    use_layout_fallback: bool = True,
) -> list[PhotoRegion]:
    """Cari area pas foto. Wajah (YuNet) diutamakan; tata letak hanya sebagai cadangan."""
    size = image.size
    try:
        faces = detect_faces(image)
    except FaceDetectorUnavailable:
        faces = []
    regions = [_expand_face(f, size) for f in faces]
    if ocr is not None:
        regions = [_clip_below_text(r, f, ocr) for r, f in zip(regions, faces, strict=True)]
    if not regions and use_layout_fallback and fields and ocr is not None:
        guess = _layout_region(fields, ocr, size)
        if guess is not None:
            regions.append(guess)
    return regions
