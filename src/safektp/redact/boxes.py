"""Model data kotak sensor.

Kotak disimpan sebagai poligon 4 titik (bisa miring, mengikuti hasil OCR) supaya sensor tetap
rapat pada foto yang miring. Kotak buatan tangan di GUI cukup dibuat dari persegi panjang.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from safektp.detect.fields import DetectedField
from safektp.ocr.engine import Point

Quad = tuple[Point, Point, Point, Point]


class Mode(StrEnum):
    BLACK = "black"  # default: tidak bisa dipulihkan
    BLUR = "blur"
    PIXELATE = "pixelate"


@dataclass
class RedactBox:
    quad: Quad
    mode: Mode = Mode.BLACK
    enabled: bool = True
    key: str = "manual"  # nama kolom asal ("nik", "nama", ...) atau "manual"
    label: str = ""

    @classmethod
    def from_rect(cls, x0: float, y0: float, x1: float, y1: float, **kwargs: Any) -> RedactBox:
        return cls(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), **kwargs)

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        xs = [p[0] for p in self.quad]
        ys = [p[1] for p in self.quad]
        return (
            math.floor(min(xs)),
            math.floor(min(ys)),
            math.ceil(max(xs)),
            math.ceil(max(ys)),
        )

    @property
    def height(self) -> float:
        (x0, y0), (x3, y3) = self.quad[0], self.quad[3]
        return math.hypot(x3 - x0, y3 - y0)

    def moved(self, dx: float, dy: float) -> RedactBox:
        quad = tuple((x + dx, y + dy) for x, y in self.quad)
        return RedactBox(quad, self.mode, self.enabled, self.key, self.label)  # type: ignore[arg-type]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["quad"] = [list(p) for p in self.quad]
        d["mode"] = str(self.mode)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RedactBox:
        quad = tuple((float(x), float(y)) for x, y in d["quad"])
        return cls(
            quad,  # type: ignore[arg-type]
            Mode(d.get("mode", "black")),
            bool(d.get("enabled", True)),
            str(d.get("key", "manual")),
            str(d.get("label", "")),
        )


def expand_quad(quad: Quad, pad_x: float, pad_y: float | None = None) -> Quad:
    """Perbesar poligon ke luar sejauh ``pad`` piksel, mengikuti arah kemiringannya."""
    pad_y = pad_x if pad_y is None else pad_y
    (x0, y0), (x1, y1), _, (x3, y3) = quad
    ux, uy = x1 - x0, y1 - y0
    vx, vy = x3 - x0, y3 - y0
    lu = math.hypot(ux, uy) or 1.0
    lv = math.hypot(vx, vy) or 1.0
    ux, uy, vx, vy = ux / lu, uy / lu, vx / lv, vy / lv
    signs = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    return tuple(  # type: ignore[return-value]
        (x + su * pad_x * ux + sv * pad_y * vx, y + su * pad_x * uy + sv * pad_y * vy)
        for (x, y), (su, sv) in zip(quad, signs, strict=True)
    )


@dataclass
class PadSpec:
    """Padding relatif terhadap tinggi kotak, supaya ujung huruf tidak lolos."""

    x: float = 0.35
    y: float = 0.25
    min_px: float = 3.0


def boxes_from_fields(
    fields: list[DetectedField],
    keys: set[str] | None = None,
    mode: Mode = Mode.BLACK,
    pad: PadSpec | None = None,
) -> list[RedactBox]:
    """Buat kotak sensor dari kolom terdeteksi. ``keys=None`` berarti semua kolom.

    Kolom yang tidak termasuk ``keys`` tetap dibuat tetapi ``enabled=False``, supaya pengguna
    bisa mencentangnya di pratinjau.
    """
    pad = pad or PadSpec()
    out = []
    for f in fields:
        for b in f.value_boxes:
            rb = RedactBox(b.quad, mode, keys is None or f.key in keys, f.key, f.label)
            if getattr(f, "exact", False):
                out.append(rb)
                continue
            h = rb.height
            rb.quad = expand_quad(rb.quad, max(pad.min_px, h * pad.x), max(pad.min_px, h * pad.y))
            out.append(rb)
    return out


@dataclass
class RedactPlan:
    """Semua kotak untuk satu gambar (bisa disimpan sebagai JSON untuk CLI/GUI)."""

    boxes: list[RedactBox] = field(default_factory=list)

    @property
    def active(self) -> list[RedactBox]:
        return [b for b in self.boxes if b.enabled]

    def to_dict(self) -> dict[str, Any]:
        return {"boxes": [b.to_dict() for b in self.boxes]}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RedactPlan:
        return cls([RedactBox.from_dict(b) for b in d.get("boxes", [])])
