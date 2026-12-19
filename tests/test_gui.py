"""Tes GUI dengan pytest-qt. Engine OCR palsu supaya cepat dan tidak butuh model."""

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PIL import Image
from PySide6.QtCore import QPoint, Qt

from make_synthetic_ktp import render_ktp
from safektp.ocr.engine import OcrBox, OcrEngine
from safektp.ui.main_window import MainWindow


class FakeEngine(OcrEngine):
    """Mengembalikan kotak ground truth untuk gambar asli; untuk gambar lain, ``leak_boxes``."""

    name = "fake"

    def __init__(self, original: Image.Image, rec, leak: bool = False) -> None:
        self.original = np.asarray(original.convert("RGB"))[:, :, ::-1]
        self.boxes = []
        for f in rec.fields:
            self.boxes.append(OcrBox.from_rect(f.label, 0.9, *f.label_box))
            _x0, y0, x1, y1 = f.value_box
            self.boxes.append(OcrBox.from_rect(f": {f.value}", 0.9, 250, y0, x1, y1))
        self.leak_boxes = [self.boxes[1]] if leak else []
        self.calls = 0

    def _run(self, bgr):
        self.calls += 1
        if bgr.shape == self.original.shape and np.array_equal(bgr, self.original):
            return self.boxes
        return self.leak_boxes


@pytest.fixture
def ktp(tmp_path):
    img, rec = render_ktp(5)
    path = tmp_path / "ktp.png"
    img.save(path)
    return path, img, rec


def make_window(qtbot, ktp, leak=False) -> MainWindow:
    path, img, rec = ktp
    engine = FakeEngine(img, rec, leak)
    win = MainWindow(engine_factory=lambda: engine, threaded=False)
    qtbot.addWidget(win)
    win.open_image(path)
    return win


def checked_keys(win: MainWindow) -> set[str]:
    return {i.box.key for i in win.canvas.items_list() if i.box.enabled}


def test_open_detects_fields_and_applies_kyc_preset(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    assert win.analysis is not None and len(win.analysis.fields) == 14
    assert win.box_list.count() == len(win.canvas.items_list()) >= 14
    keys = checked_keys(win)
    assert "alamat" in keys and "nik" not in keys  # preset default: KYC
    assert win.wm_check.isChecked()


def test_switch_preset_to_maksimal(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    win.preset_box.setCurrentIndex(win.preset_box.findData("maksimal"))
    assert {"nik", "nama", "alamat"} <= checked_keys(win)


def test_list_checkbox_toggles_box(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    idx = next(i for i, it in enumerate(win.canvas.items_list()) if it.box.key == "nik")
    win.box_list.item(idx).setCheckState(Qt.CheckState.Checked)
    assert win.canvas.items_list()[idx].box.enabled


def test_draw_manual_box_with_mouse(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    win.show()
    qtbot.waitExposed(win)
    before = len(win.canvas.items_list())
    view = win.canvas.viewport()
    start = win.canvas.mapFromScene(800, 450)
    end = win.canvas.mapFromScene(950, 520)
    qtbot.mousePress(view, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(view, pos=QPoint((start.x() + end.x()) // 2, (start.y() + end.y()) // 2))
    qtbot.mouseMove(view, pos=end)
    qtbot.mouseRelease(view, Qt.MouseButton.LeftButton, pos=end)
    items = win.canvas.items_list()
    assert len(items) == before + 1
    assert items[-1].box.key == "manual"
    x0, _y0, _x1, y1 = items[-1].box.bbox
    assert abs(x0 - 800) < 15 and abs(y1 - 520) < 15


def test_manual_box_survives_preset_change(qtbot, ktp) -> None:
    from safektp.redact.boxes import RedactBox

    win = make_window(qtbot, ktp)
    win.canvas.add_box(RedactBox.from_rect(10, 10, 50, 50, label="Manual"))
    win.preset_box.setCurrentIndex(win.preset_box.findData("maksimal"))
    assert any(i.box.key == "manual" for i in win.canvas.items_list())


def test_moved_box_is_used_for_render(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    item = next(i for i in win.canvas.items_list() if i.box.key == "alamat")
    x0, *_ = item.box.bbox
    item.setPos(30, 0)
    moved = next(b for b in win.canvas.plan().boxes if b.key == "alamat")
    assert moved.bbox[0] == x0 + 30


def test_export_ok(qtbot, ktp, tmp_path) -> None:
    win = make_window(qtbot, ktp)
    out = tmp_path / "hasil.png"
    win.export(out)
    assert out.exists()
    assert win.last_verification is not None and win.last_verification.ok
    assert "AMAN" in win.status.text()
    with Image.open(out) as im:
        assert not im.getexif()


def test_export_refuses_overwrite(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    win.export(ktp[0])
    assert "menimpa" in win.status.text()


def test_export_leak_cancel_and_force(qtbot, ktp, tmp_path, monkeypatch) -> None:
    win = make_window(qtbot, ktp, leak=True)
    win.preset_box.setCurrentIndex(win.preset_box.findData("maksimal"))
    out = tmp_path / "bocor.png"
    monkeypatch.setattr(win, "ask_save_anyway", lambda result: False)
    win.export(out)
    assert not out.exists()
    assert win.last_verification is not None and win.last_verification.critical
    assert "PERINGATAN" in win.status.text()
    monkeypatch.setattr(win, "ask_save_anyway", lambda result: True)
    win.export(out)
    assert out.exists()


def test_preview_toggle(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    win.act_preview.setChecked(True)
    assert all(not i.isVisible() for i in win.canvas.items_list())
    win.act_preview.setChecked(False)
    assert all(i.isVisible() for i in win.canvas.items_list())


def test_watermark_label(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    win.wm_purpose.setText("KYC Bank Contoh")
    assert "Untuk keperluan: KYC Bank Contoh" in win.wm_preview.text()
    win.wm_check.setChecked(False)
    assert win.watermark() is None
