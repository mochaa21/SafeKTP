"""Pengaturan GUI yang diingat antar sesi (disimpan lokal lewat QSettings).

Yang disimpan hanya pilihan tampilan: jenis dokumen, preset, mode sensor, watermark, dan
folder terakhir.
Gambar, hasil OCR, atau isi kolom tidak pernah disimpan.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSettings

from safektp.doctypes import AUTO, DOCTYPES
from safektp.presets import DEFAULT_PRESET, PRESETS
from safektp.redact.boxes import Mode


@dataclass
class GuiSettings:
    preset: str = DEFAULT_PRESET
    doc: str = AUTO
    mode: str = Mode.BLACK.value
    watermark: bool = True
    purpose: str = ""
    opacity: float = 0.35
    last_dir: str = ""

    @classmethod
    def load(cls, qs: QSettings) -> GuiSettings:
        d = cls()

        def get(key: str, default, typ):
            value = qs.value(key, default)
            try:
                if typ is bool:
                    return value in (True, "true", "1", 1)
                return typ(value)
            except (TypeError, ValueError):
                return default

        s = cls(
            preset=get("preset", d.preset, str),
            doc=get("doc", d.doc, str),
            mode=get("mode", d.mode, str),
            watermark=get("watermark", d.watermark, bool),
            purpose=get("purpose", d.purpose, str),
            opacity=get("opacity", d.opacity, float),
            last_dir=get("last_dir", d.last_dir, str),
        )
        if s.preset not in PRESETS:
            s.preset = d.preset
        if s.doc != AUTO and s.doc not in DOCTYPES:
            s.doc = d.doc
        if s.mode not in {m.value for m in Mode}:
            s.mode = d.mode
        s.opacity = min(1.0, max(0.05, s.opacity))
        return s

    def save(self, qs: QSettings) -> None:
        for key, value in self.__dict__.items():
            qs.setValue(key, value)
        qs.sync()


def default_qsettings() -> QSettings:
    return QSettings("SafeKTP", "SafeKTP")
