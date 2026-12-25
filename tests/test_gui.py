"""Tes GUI dengan pytest-qt. Engine OCR palsu supaya cepat dan tidak butuh model."""

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent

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


def isolated_settings(tmp_path) -> QSettings:
    """Pengaturan di file sementara: tes tidak menyentuh registry/pengaturan pengguna."""
    return QSettings(str(tmp_path / "safektp.ini"), QSettings.Format.IniFormat)


def make_window(qtbot, ktp, leak=False, settings=None, open_image=True) -> MainWindow:
    path, img, rec = ktp
    engine = FakeEngine(img, rec, leak)
    settings = settings or isolated_settings(path.parent)
    win = MainWindow(engine_factory=lambda: engine, threaded=False, qsettings=settings)
    qtbot.addWidget(win)
    if open_image:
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
    # pojok kiri atas kartu: kosong (tidak ada kotak kolom maupun foto)
    start = win.canvas.mapFromScene(40, 20)
    end = win.canvas.mapFromScene(220, 95)
    qtbot.mousePress(view, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(view, pos=QPoint((start.x() + end.x()) // 2, (start.y() + end.y()) // 2))
    qtbot.mouseMove(view, pos=end)
    qtbot.mouseRelease(view, Qt.MouseButton.LeftButton, pos=end)
    items = win.canvas.items_list()
    assert len(items) == before + 1
    assert items[-1].box.key == "manual"
    x0, _y0, _x1, y1 = items[-1].box.bbox
    assert abs(x0 - 40) < 15 and abs(y1 - 95) < 15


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


def test_settings_persist_between_sessions(qtbot, ktp) -> None:
    settings = isolated_settings(ktp[0].parent)
    win = make_window(qtbot, ktp, settings=settings)
    win.preset_box.setCurrentIndex(win.preset_box.findData("maksimal"))
    win.mode_box.setCurrentIndex(win.mode_box.findData("pixelate"))
    win.wm_purpose.setText("Sewa Kos Contoh")
    win.wm_opacity.setValue(20)
    win.close()
    again = make_window(qtbot, ktp, settings=settings, open_image=False)
    assert again.preset.name == "maksimal"
    assert again.mode.value == "pixelate"
    assert again.wm_purpose.text() == "Sewa Kos Contoh"
    assert again.wm_opacity.value() == 20
    assert again.settings.last_dir == str(ktp[0].parent)


def test_corrupt_settings_fall_back_to_defaults(qtbot, ktp) -> None:
    settings = isolated_settings(ktp[0].parent)
    settings.setValue("preset", "tidak-ada")
    settings.setValue("mode", "laser")
    settings.setValue("opacity", "abc")
    win = make_window(qtbot, ktp, settings=settings, open_image=False)
    assert win.preset.name == "kyc" and win.mode.value == "black"
    assert win.wm_opacity.value() == 35


def _mime(path) -> QMimeData:
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    return mime


def test_drag_and_drop_opens_image(qtbot, ktp, tmp_path) -> None:
    win = make_window(qtbot, ktp, open_image=False)
    mime = _mime(ktp[0])
    enter = QDragEnterEvent(
        QPoint(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    win.dragEnterEvent(enter)
    assert enter.isAccepted()
    drop = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    win.dropEvent(drop)
    assert win.source_path == ktp[0]
    assert win.analysis is not None


def test_drag_rejects_non_image(qtbot, ktp, tmp_path) -> None:
    win = make_window(qtbot, ktp, open_image=False)
    doc = tmp_path / "catatan.txt"
    doc.write_text("bukan gambar")
    mime = _mime(doc)  # simpan referensi: event Qt tidak memiliki objek mime
    enter = QDragEnterEvent(
        QPoint(1, 1),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    win.dragEnterEvent(enter)
    assert not enter.isAccepted()


def test_icon_and_opacity(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    assert not win.windowIcon().isNull()
    win.wm_opacity.setValue(10)
    light = np.asarray(win.rendered().final, dtype=int)
    win.wm_opacity.setValue(80)
    strong = np.asarray(win.rendered().final, dtype=int)
    base = np.asarray(win.rendered().redacted, dtype=int)
    assert np.abs(strong - base).sum() > np.abs(light - base).sum() * 2


def test_make_icon_tool(tmp_path) -> None:
    from make_icon import main as make_icon

    out = tmp_path / "ikon.ico"
    assert make_icon([str(out)]) == 0
    with Image.open(out) as im:
        assert im.format == "ICO"


def test_photo_box_follows_preset(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    photo = [i for i in win.canvas.items_list() if i.box.key == "foto"]
    assert len(photo) == 1 and not photo[0].box.enabled  # KYC: foto tetap terlihat
    assert "foto" in win.status.text().lower()  # wajah (OpenCV) atau perkiraan tata letak
    win.preset_box.setCurrentIndex(win.preset_box.findData("maksimal"))
    photo = [i for i in win.canvas.items_list() if i.box.key == "foto"]
    assert photo[0].box.enabled


def test_doc_combo_redetects_without_ocr(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    calls = win._engine_get().calls if hasattr(win._engine_get(), "calls") else None
    win.doc_box.setCurrentIndex(win.doc_box.findData("ktp"))
    assert win.analysis.doc.key == "ktp"
    assert "KTP" in win.status.text()
    if calls is not None:
        assert win._engine_get().calls == calls


def test_unreadable_kk_table_is_covered_with_warning(qtbot, tmp_path) -> None:
    from synthetic_docs import ground_truth_boxes, render_kk

    img, rec = render_kk(1)
    path = tmp_path / "kk.png"
    img.save(path)
    engine = FakeEngine(img, rec=type("Kosong", (), {"fields": []}))
    engine.boxes = [
        OcrBox.from_rect(t, 0.9, *b) for t, b in ground_truth_boxes(rec) if t not in ("NIK", "No")
    ]
    win = MainWindow(
        engine_factory=lambda: engine, threaded=False, qsettings=isolated_settings(tmp_path)
    )
    qtbot.addWidget(win)
    win.open_image(path)
    assert "tabel anggota KK tidak terbaca lengkap" in win.status.text().replace("Tabel", "tabel")
    assert "tabel_anggota" in checked_keys(win)


def _boxes(win):
    return [b.to_dict() for b in win.canvas.plan().boxes]


def test_undo_redo_add_delete_toggle(qtbot, ktp) -> None:
    from safektp.redact.boxes import RedactBox

    win = make_window(qtbot, ktp)
    assert not win.act_undo.isEnabled() and not win.act_redo.isEnabled()
    states = [_boxes(win)]
    win.canvas.add_box(RedactBox.from_rect(10, 10, 60, 40, label="Manual"))
    states.append(_boxes(win))
    win.box_list.item(0).setCheckState(Qt.CheckState.Unchecked)
    win.box_list.item(1).setCheckState(Qt.CheckState.Checked)
    states.append(_boxes(win))
    win.canvas.items_list()[-1].setSelected(True)
    win.act_delete.trigger()
    states.append(_boxes(win))
    assert len({str(s) for s in states}) == 4
    seen = [_boxes(win)]
    while win.act_undo.isEnabled():
        win.act_undo.trigger()
        seen.append(_boxes(win))
    assert seen[-1] == states[0] and states[1] in seen and states[2] in seen
    while win.act_redo.isEnabled():
        win.act_redo.trigger()
    assert _boxes(win) == states[-1]
    assert win.box_list.count() == len(states[-1])


def test_undo_drag_is_one_step_and_new_edit_clears_redo(qtbot, ktp) -> None:
    from safektp.redact.boxes import RedactBox

    win = make_window(qtbot, ktp)
    win.show()
    win.canvas.fit()
    box = RedactBox.from_rect(600, 500, 700, 560, label="Manual")
    win.canvas.add_box(box)
    before = _boxes(win)
    vp = win.canvas.viewport()
    start = win.canvas.mapFromScene(650, 530)
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=start)
    for i in range(1, 6):
        qtbot.mouseMove(vp, start + QPoint(4 * i, 0))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=start + QPoint(20, 0))
    assert _boxes(win) != before
    win.act_undo.trigger()  # seluruh geseran dibatalkan sekaligus
    assert _boxes(win) == before
    assert win.act_redo.isEnabled()
    win.canvas.add_box(RedactBox.from_rect(1, 1, 30, 30))
    assert not win.act_redo.isEnabled()


def test_undo_restores_preset_and_mode_with_their_boxes(qtbot, ktp) -> None:
    win = make_window(qtbot, ktp)
    kyc = _boxes(win)
    win.preset_box.setCurrentIndex(win.preset_box.findData("maksimal"))
    maksimal = _boxes(win)
    win.mode_box.setCurrentIndex(win.mode_box.findData("blur"))
    win.act_undo.trigger()
    assert win.mode.value == "black" and _boxes(win) == maksimal
    win.act_undo.trigger()
    assert win.preset.name == "kyc" and _boxes(win) == kyc
    win.act_redo.trigger()
    assert win.preset.name == "maksimal" and _boxes(win) == maksimal


def test_undo_history_cleared_for_new_image_and_hidden_in_preview(qtbot, ktp) -> None:
    from safektp.redact.boxes import RedactBox

    win = make_window(qtbot, ktp)
    win.canvas.add_box(RedactBox.from_rect(10, 10, 60, 40, label="Manual"))
    win.act_preview.setChecked(True)
    win.act_undo.trigger()
    assert not any(i.isVisible() for i in win.canvas.items_list())  # pratinjau tetap bersih
    win.act_preview.setChecked(False)
    win.act_redo.trigger()
    win.open_image(ktp[0])
    assert not win.act_undo.isEnabled() and not win.act_redo.isEnabled()


def test_history_limit() -> None:
    from safektp.ui.history import History

    h = History(limit=3)
    h.reset(0)
    for i in range(1, 10):
        h.record(i)
    assert [h.undo(), h.undo(), h.undo(), h.undo()] == [8, 7, 6, None]
