"""Riwayat undo/redo berbasis salinan keadaan."""

from __future__ import annotations

from typing import Generic, TypeVar

T = TypeVar("T")


class History(Generic[T]):
    """Simpan keadaan setelah setiap perubahan. Keadaan harus tidak berubah setelah direkam."""

    def __init__(self, limit: int = 100) -> None:
        self._limit = limit
        self._states: list[T] = []
        self._pos = -1

    def reset(self, state: T) -> None:
        """Mulai riwayat baru; ``state`` menjadi titik terjauh untuk undo."""
        self._states = [state]
        self._pos = 0

    def record(self, state: T) -> None:
        """Rekam keadaan baru. Keadaan yang sama dengan yang terakhir diabaikan."""
        if self._pos >= 0 and self._states[self._pos] == state:
            return
        self._states = [*self._states[: self._pos + 1], state][-self._limit - 1 :]
        self._pos = len(self._states) - 1

    @property
    def can_undo(self) -> bool:
        return self._pos > 0

    @property
    def can_redo(self) -> bool:
        return self._pos < len(self._states) - 1

    def undo(self) -> T | None:
        if not self.can_undo:
            return None
        self._pos -= 1
        return self._states[self._pos]

    def redo(self) -> T | None:
        if not self.can_redo:
            return None
        self._pos += 1
        return self._states[self._pos]
