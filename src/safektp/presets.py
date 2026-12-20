"""Preset sensor.

- ``kyc``      : untuk dikirim ke fintech/bank yang wajib melihat identitas. NIK, nama, TTL, dan
                 jenis kelamin tetap terlihat; data lain disensor; watermark wajib.
- ``maksimal`` : sensor semua teks kecuali label kolom (dokumen tetap dikenali sebagai KTP).
- ``kustom``   : pengguna memilih sendiri kolom yang disensor.
"""

from __future__ import annotations

from dataclasses import dataclass

from safektp.doctypes import all_keys


@dataclass(frozen=True)
class Preset:
    name: str
    title: str
    description: str
    redact_keys: frozenset[str]
    redact_other_text: bool = False  # sensor juga teks yang bukan kolom (kop, tempat terbit)
    require_watermark: bool = False
    default_purpose: str = ""


PHOTO_KEY = "foto"
ALL_KEYS = frozenset(all_keys()) | {PHOTO_KEY}
# Nomor identitas utama tiap dokumen.
ID_KEYS = frozenset({"nik", "no_sim", "npwp", "no_kk"})
# KYC: penerima perlu mencocokkan identitas dan wajah, jadi nomor identitas, nama, data lahir,
# dan foto tetap terlihat. Untuk KK: nomor KK dan kepala keluarga.
KYC_VISIBLE = frozenset(
    {"nama", "ttl", "jenis_kelamin", "berlaku", "kepala_keluarga", PHOTO_KEY} | ID_KEYS
)

PRESETS: dict[str, Preset] = {
    "kyc": Preset(
        "kyc",
        "Kirim untuk KYC fintech",
        "NIK, nama, TTL, dan foto tetap terlihat; alamat dan data lain disensor; watermark wajib.",
        ALL_KEYS - KYC_VISIBLE,
        require_watermark=True,
        default_purpose="verifikasi KYC",
    ),
    "maksimal": Preset(
        "maksimal",
        "Maksimal",
        "Semua isi termasuk foto wajah disensor, hanya label kolom yang tersisa.",
        ALL_KEYS,
        redact_other_text=True,
    ),
    "kustom": Preset(
        "kustom",
        "Kustom",
        "Pilih sendiri kolom yang disensor (default: nomor identitas: NIK/SIM/NPWP/KK).",
        ID_KEYS,
    ),
}
DEFAULT_PRESET = "kyc"


def get_preset(name: str, keys: set[str] | None = None) -> Preset:
    """Ambil preset. Untuk ``kustom``, ``keys`` menggantikan kolom default."""
    try:
        preset = PRESETS[name]
    except KeyError as e:
        raise ValueError(f"preset tidak dikenal: {name!r}; pilihan: {sorted(PRESETS)}") from e
    if keys is not None:
        unknown = set(keys) - ALL_KEYS
        if unknown:
            raise ValueError(f"kolom tidak dikenal: {sorted(unknown)}; pilihan: {sorted(ALL_KEYS)}")
        if name != "kustom":
            raise ValueError("pilihan kolom hanya untuk preset 'kustom'")
        preset = Preset(
            preset.name,
            preset.title,
            preset.description,
            frozenset(keys),
            preset.redact_other_text,
            preset.require_watermark,
            preset.default_purpose,
        )
    return preset
