"""Jendela utama SafeKTP."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from safektp import __version__
from safektp.doctypes import AUTO, DOCTYPES
from safektp.ocr.engine import DEFAULT_ENGINE, OcrEngine, get_engine
from safektp.pipeline import (
    Analysis,
    Rendered,
    Verification,
    analyze,
    analyze_ocr,
    build_plan,
    render,
    verify,
)
from safektp.presets import PRESETS, Preset
from safektp.redact.boxes import Mode, RedactBox, RedactPlan
from safektp.redact.metadata import load_image, save_clean
from safektp.redact.watermark import watermark_text
from safektp.ui.canvas import Canvas
from safektp.ui.history import History
from safektp.ui.icon import app_icon
from safektp.ui.settings import GuiSettings, default_qsettings

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
OPEN_FILTER = "Gambar (*.jpg *.jpeg *.png *.webp)"
SAVE_FILTER = "PNG (*.png);;JPEG (*.jpg)"
MODE_LABELS = {Mode.BLACK: "Hitam solid", Mode.BLUR: "Blur kuat", Mode.PIXELATE: "Pixelate"}


@dataclass(frozen=True)
class EditState:
    """Keadaan yang bisa di-undo: kotak sensor serta preset dan mode yang membentuknya."""

    preset: str
    mode: str
    boxes: tuple[RedactBox, ...]


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as e:  # tampilkan ke pengguna, jangan crash
            self.signals.failed.emit(f"{type(e).__name__}: {e}")
        else:
            self.signals.done.emit(result)


class MainWindow(QMainWindow):
    """Alur: Buka -> OCR otomatis -> atur kotak/preset -> Ekspor (dengan verifikasi ulang)."""

    def __init__(
        self,
        engine_factory: Callable[[], OcrEngine] | None = None,
        threaded: bool = True,
        qsettings: QSettings | None = None,
    ) -> None:
        super().__init__()
        self.setWindowIcon(app_icon())
        self.setAcceptDrops(True)
        self._qsettings = qsettings if qsettings is not None else default_qsettings()
        self.settings = GuiSettings.load(self._qsettings)
        self.setWindowTitle(f"SafeKTP {__version__} - semua diproses di laptopmu")
        self.setMinimumSize(900, 600)
        self._initial_size = (1200, 760)
        self.resize(*self._initial_size)
        self._engine_factory = engine_factory or (lambda: get_engine(DEFAULT_ENGINE))
        self._engine: OcrEngine | None = None
        self._threaded = threaded
        self._pool = QThreadPool.globalInstance()
        self._tasks: list[_Task] = []
        self.image: Image.Image | None = None
        self.source_path: Path | None = None
        self.analysis: Analysis | None = None
        self.last_verification: Verification | None = None
        self._syncing = False
        self._engine_lock = threading.Lock()
        self._history: History[EditState] = History()
        self._build_ui()
        self._apply_settings()
        self._reset_history()
        self._set_busy(False)
        if threaded:
            self._pool.start(self._warm_up)

    # --- UI ------------------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.canvas = Canvas()
        self.canvas.boxes_changed.connect(self._sync_list)
        self.canvas.boxes_changed.connect(self._record)
        self.canvas.box_moved.connect(self._record)

        tb = self.addToolBar("Utama")
        tb.setMovable(False)
        self.act_open = QAction("Buka gambar", self, shortcut=QKeySequence.StandardKey.Open)
        self.act_open.triggered.connect(self.choose_image)
        self.act_export = QAction("Ekspor", self, shortcut=QKeySequence.StandardKey.Save)
        self.act_export.triggered.connect(self.choose_export)
        self.act_preview = QAction("Pratinjau hasil", self, checkable=True)
        self.act_preview.toggled.connect(self.toggle_preview)
        self.act_delete = QAction(
            "Hapus kotak terpilih", self, shortcut=QKeySequence.StandardKey.Delete
        )
        self.act_delete.triggered.connect(self.canvas.remove_selected)
        self.act_undo = QAction("Undo", self, shortcut=QKeySequence.StandardKey.Undo)
        self.act_undo.setToolTip("Batalkan perubahan kotak terakhir (Ctrl+Z)")
        self.act_undo.triggered.connect(self.undo)
        self.act_redo = QAction("Redo", self)
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self.act_redo.setToolTip("Ulangi perubahan yang dibatalkan (Ctrl+Y)")
        self.act_redo.triggered.connect(self.redo)
        for act in (
            self.act_open,
            self.act_export,
            self.act_preview,
            self.act_undo,
            self.act_redo,
            self.act_delete,
        ):
            tb.addAction(act)
            self.addAction(act)

        self.preset_box = QComboBox()
        for p in PRESETS.values():
            self.preset_box.addItem(p.title, p.name)
        self.preset_box.setToolTip(
            "\n".join(f"{p.title}: {p.description}" for p in PRESETS.values())
        )
        self.preset_box.currentIndexChanged.connect(self.apply_preset)

        self.doc_box = QComboBox()
        self.doc_box.addItem("Otomatis", AUTO)
        for d in DOCTYPES.values():
            self.doc_box.addItem(d.title, d.key)
        self.doc_box.setToolTip("Jenis dokumen. Otomatis = ditebak dari teks yang terbaca.")
        self.doc_box.currentIndexChanged.connect(self.apply_doctype)

        self.mode_box = QComboBox()
        for m, label in MODE_LABELS.items():
            self.mode_box.addItem(label, m.value)
        self.mode_box.currentIndexChanged.connect(self.apply_mode)

        self.wm_check = QCheckBox("Tambahkan watermark")
        self.wm_check.setChecked(True)
        self.wm_purpose = QLineEdit()
        self.wm_purpose.setPlaceholderText("mis. KYC Bank X")
        self.wm_preview = QLabel()
        self.wm_preview.setWordWrap(True)
        self.wm_opacity = QSlider(Qt.Orientation.Horizontal)
        self.wm_opacity.setRange(5, 100)
        self.wm_opacity.setValue(35)
        self.wm_opacity.setToolTip("Turunkan jika penerima memakai OCR otomatis untuk membaca KTP.")
        self.wm_opacity_label = QLabel()
        self.wm_purpose.textChanged.connect(self._update_wm_label)
        self.wm_check.toggled.connect(self._update_wm_label)
        self.wm_opacity.valueChanged.connect(self._update_wm_label)
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(self.wm_opacity, 1)
        opacity_row.addWidget(self.wm_opacity_label)

        settings = QGroupBox("Pengaturan")
        form = QFormLayout(settings)
        form.addRow("Dokumen", self.doc_box)
        form.addRow("Preset", self.preset_box)
        form.addRow("Mode sensor", self.mode_box)
        form.addRow(self.wm_check)
        form.addRow("Tujuan", self.wm_purpose)
        form.addRow("Kepekatan", opacity_row)
        form.addRow(self.wm_preview)

        self.box_list = QListWidget()
        self.box_list.itemChanged.connect(self._list_item_changed)
        boxes_group = QGroupBox("Kotak sensor (centang = disensor)")
        bl = QVBoxLayout(boxes_group)
        bl.addWidget(self.box_list)
        hint = QLabel(
            "Seret di gambar untuk menambah kotak. Geser kotak dengan mouse. Del = hapus, "
            "Ctrl+Z = undo, Ctrl+Y = redo."
        )
        hint.setWordWrap(True)
        bl.addWidget(hint)

        self.status = QLabel(
            "Buka atau seret foto KTP milikmu ke jendela ini. Tidak ada yang diunggah."
        )
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(60)
        self.export_btn = QPushButton("Ekspor hasil...")
        self.export_btn.clicked.connect(self.choose_export)

        side = QWidget()
        sl = QVBoxLayout(side)
        sl.addWidget(settings)
        sl.addWidget(boxes_group, 1)
        sl.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.export_btn)
        sl.addLayout(row)

        splitter = QSplitter()
        splitter.addWidget(self.canvas)
        splitter.addWidget(side)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 0)
        splitter.setCollapsible(0, False)
        side.setMinimumWidth(300)
        side.setMaximumWidth(400)
        self.canvas.setMinimumWidth(480)
        splitter.setSizes([860, 340])
        self.setCentralWidget(splitter)
        self._update_wm_label()

    def _apply_settings(self) -> None:
        st = self.settings
        self.preset_box.setCurrentIndex(max(0, self.preset_box.findData(st.preset)))
        self.doc_box.setCurrentIndex(max(0, self.doc_box.findData(st.doc)))
        self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(st.mode)))
        self.wm_check.setChecked(st.watermark)
        self.wm_purpose.setText(st.purpose)
        self.wm_opacity.setValue(round(st.opacity * 100))
        for signal in (
            self.doc_box.currentIndexChanged,
            self.preset_box.currentIndexChanged,
            self.mode_box.currentIndexChanged,
            self.wm_check.toggled,
            self.wm_purpose.editingFinished,
            self.wm_opacity.sliderReleased,
        ):
            signal.connect(self.save_settings)
        self._update_wm_label()

    def save_settings(self) -> None:
        st = self.settings
        st.preset = self.preset_box.currentData()
        st.doc = self.doc_box.currentData()
        st.mode = self.mode_box.currentData()
        st.watermark = self.wm_check.isChecked()
        st.purpose = self.wm_purpose.text().strip()
        st.opacity = self.wm_opacity.value() / 100
        st.save(self._qsettings)

    def closeEvent(self, event) -> None:
        self.save_settings()
        super().closeEvent(event)

    # --- drag & drop -----------------------------------------------------------------------
    @staticmethod
    def _dropped_image(mime) -> Path | None:
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            if url.isLocalFile():
                path = Path(url.toLocalFile())
                if path.suffix.lower() in IMAGE_SUFFIXES:
                    return path
        return None

    def dragEnterEvent(self, event) -> None:
        if self._dropped_image(event.mimeData()) is not None and self.act_open.isEnabled():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        path = self._dropped_image(event.mimeData())
        if path is not None:
            event.acceptProposedAction()
            self.open_image(path)

    def showEvent(self, event) -> None:
        # Di Windows ukuran awal kadang diabaikan saat jendela pertama kali muncul.
        super().showEvent(event)
        if self._initial_size is not None:
            size = self._initial_size
            self._initial_size = None
            QTimer.singleShot(0, lambda: (self.resize(*size), self.canvas.fit()))

    # --- helpers -------------------------------------------------------------------------
    @property
    def preset(self) -> Preset:
        return PRESETS[self.preset_box.currentData()]

    @property
    def mode(self) -> Mode:
        return Mode(self.mode_box.currentData())

    def watermark(self) -> str | None:
        if not self.wm_check.isChecked():
            return None
        purpose = self.wm_purpose.text().strip() or self.preset.default_purpose or "pengiriman"
        return watermark_text(purpose, date.today())

    def _update_wm_label(self) -> None:
        self.wm_opacity_label.setText(f"{self.wm_opacity.value()}%")
        self.wm_opacity.setEnabled(self.wm_check.isChecked())
        wm = self.watermark()
        self.wm_preview.setText(f"Teks: {wm}" if wm else "Tanpa watermark")

    def set_status(self, text: str, level: str = "info") -> None:
        colors = {"info": "#333", "ok": "#1b7f2a", "warn": "#b36b00", "error": "#c62828"}
        self.status.setStyleSheet(
            f"color: {colors[level]}; font-weight: {'bold' if level != 'info' else 'normal'};"
        )
        self.status.setText(text)

    def _set_busy(self, busy: bool) -> None:
        has_image = self.image is not None
        for w in (self.act_export, self.export_btn, self.act_preview):
            w.setEnabled(has_image and not busy)
        self.act_open.setEnabled(not busy)

    def _engine_get(self) -> OcrEngine:
        with self._engine_lock:
            if self._engine is None:
                self._engine = self._engine_factory()
            return self._engine

    def _warm_up(self) -> None:
        """Muat model OCR di latar belakang supaya gambar pertama tidak menunggu lama."""
        try:
            image = Image.new("RGB", (320, 64), "white")
            ImageDraw.Draw(image).text((10, 10), "SafeKTP 123", fill="black", font_size=32)
            self._engine_get().recognize(image)
        except Exception:  # kesalahan ditampilkan saat gambar benar-benar dibuka
            return

    def _run(self, fn: Callable[[], Any], on_done: Callable[[Any], None]) -> None:
        self._set_busy(True)

        def done(result: Any) -> None:
            self._set_busy(False)
            on_done(result)

        def failed(msg: str) -> None:
            self._set_busy(False)
            self.set_status(f"Gagal: {msg}", "error")

        if not self._threaded:
            try:
                result = fn()
            except Exception as e:
                failed(f"{type(e).__name__}: {e}")
            else:
                done(result)
            return
        task = _Task(fn)
        task.signals.done.connect(done)
        task.signals.failed.connect(failed)
        self._tasks.append(task)  # jaga referensi sampai selesai
        task.signals.done.connect(lambda _=None, t=task: self._tasks.remove(t))
        task.signals.failed.connect(lambda _=None, t=task: self._tasks.remove(t))
        self._pool.start(task)

    # --- alur utama ----------------------------------------------------------------------
    def choose_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Buka foto KTP", self.settings.last_dir, OPEN_FILTER
        )
        if path:
            self.open_image(Path(path))

    def open_image(self, path: Path) -> None:
        try:
            image = load_image(path)
        except Exception as e:
            self.set_status(f"Tidak bisa membuka {path.name}: {e}", "error")
            return
        self.source_path = path
        self.settings.last_dir = str(path.parent)
        self.save_settings()
        self.image = image
        self.analysis = None
        self.last_verification = None
        self.act_preview.setChecked(False)
        self.canvas.set_image(image)
        self.canvas.set_plan(RedactPlan())
        self._reset_history()
        self.set_status("Membaca teks (OCR lokal)...")
        doc = self.doc_box.currentData()
        self._run(lambda: analyze(self._engine_get(), image, doc=doc), self._on_analysis)

    def apply_doctype(self) -> None:
        """Ganti jenis dokumen: deteksi kolom ulang dari hasil OCR yang sama (tanpa OCR ulang)."""
        if self.analysis is None or self.image is None:
            return
        analysis = analyze_ocr(self.analysis.ocr, self.image, doc=self.doc_box.currentData())
        self._on_analysis(analysis)

    def _on_analysis(self, analysis: Analysis) -> None:
        self.analysis = analysis
        self.apply_preset()
        self._reset_history()  # kotak dari dokumen/deteksi lama tidak boleh kembali lewat undo
        n = len(analysis.fields)
        doc_note = f"{analysis.doc.title}: "
        faces = [p for p in analysis.photos if p.source == "face"]
        photo_note = " Foto wajah terdeteksi." if faces else ""
        if analysis.photos and not faces:
            photo_note = " Area foto diperkirakan dari tata letak."
        missing = analysis.missing_ids
        table_covered = analysis.table_covered(self.preset)
        if table_covered:
            missing = [k for k in missing if k != "nik"]  # tertutup bersama tabel
        if table_covered and not missing:
            self.set_status(
                f"{doc_note}Tabel anggota KK tidak terbaca lengkap, jadi seluruh area tabel "
                "ditutup sebagai perkiraan. Periksa batasnya sebelum mengekspor.",
                "warn",
            )
        elif not missing:
            self.set_status(
                f"{doc_note}{n} kolom terdeteksi.{photo_note} Periksa kotaknya, lalu Ekspor.",
                "info",
            )
        else:
            names = "/".join(analysis.doc.display(k) for k in missing)
            self.set_status(
                f"{doc_note}{names} tidak terdeteksi otomatis. Pilih jenis dokumen yang benar "
                "atau gambar kotak secara manual sebelum mengekspor.",
                "warn",
            )

    def apply_preset(self) -> None:
        if self.analysis is None:
            return
        manual = [i.current_box() for i in self.canvas.items_list() if i.box.key == "manual"]
        plan = build_plan(self.analysis, self.preset, self.mode)
        plan.boxes.extend(manual)
        self.canvas.set_plan(plan)
        self.wm_check.setChecked(self.preset.require_watermark or self.wm_check.isChecked())
        self._update_wm_label()

    def apply_mode(self) -> None:
        for item in self.canvas.items_list():
            item.box.mode = self.mode
        self.canvas.boxes_changed.emit()

    # --- undo/redo ------------------------------------------------------------------------
    def _state(self) -> EditState:
        return EditState(self.preset.name, self.mode.value, tuple(self.canvas.plan().boxes))

    def _reset_history(self) -> None:
        self._history.reset(self._state())
        self._update_history_actions()

    def _record(self) -> None:
        self._history.record(self._state())
        self._update_history_actions()

    def _update_history_actions(self) -> None:
        self.act_undo.setEnabled(self._history.can_undo)
        self.act_redo.setEnabled(self._history.can_redo)

    def undo(self) -> None:
        self._restore(self._history.undo())

    def redo(self) -> None:
        self._restore(self._history.redo())

    def _restore(self, state: EditState | None) -> None:
        if state is None:
            return
        for combo, value in ((self.preset_box, state.preset), (self.mode_box, state.mode)):
            combo.blockSignals(True)  # jangan membangun ulang kotak dari preset
            combo.setCurrentIndex(combo.findData(value))
            combo.blockSignals(False)
        # set_plan memicu _record, tetapi keadaannya sama dengan posisi riwayat jadi diabaikan
        self.canvas.set_plan(RedactPlan([replace(b) for b in state.boxes]))
        self._update_wm_label()
        self.save_settings()

    def _sync_list(self) -> None:
        self._syncing = True
        self.box_list.clear()
        for idx, item in enumerate(self.canvas.items_list()):
            b = item.box
            li = QListWidgetItem(f"{b.label or b.key}  [{MODE_LABELS[b.mode]}]")
            li.setFlags(li.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            li.setCheckState(Qt.CheckState.Checked if b.enabled else Qt.CheckState.Unchecked)
            li.setData(Qt.ItemDataRole.UserRole, idx)
            self.box_list.addItem(li)
        self._syncing = False
        self.canvas.refresh()
        if self.act_preview.isChecked():
            self._refresh_preview()

    def _list_item_changed(self, li: QListWidgetItem) -> None:
        if self._syncing:
            return
        items = self.canvas.items_list()
        idx = li.data(Qt.ItemDataRole.UserRole)
        if idx is not None and 0 <= idx < len(items):
            items[idx].box.enabled = li.checkState() == Qt.CheckState.Checked
            items[idx].refresh()
            self._record()
            if self.act_preview.isChecked():
                self._refresh_preview()

    def rendered(self) -> Rendered:
        assert self.image is not None
        return render(
            self.image, self.canvas.plan(), self.watermark(), self.wm_opacity.value() / 100
        )

    def toggle_preview(self, on: bool) -> None:
        if self.image is None:
            return
        self.canvas.set_boxes_visible(not on)
        self.canvas.draw_enabled = not on
        if on:
            self._refresh_preview()
        else:
            self.canvas.show_preview(self.image)

    def _refresh_preview(self) -> None:
        self.canvas.show_preview(self.rendered().final)

    def choose_export(self) -> None:
        if self.image is None:
            return
        default = ""
        if self.source_path is not None:
            default = str(self.source_path.with_name(f"{self.source_path.stem}_aman.png"))
        path, _ = QFileDialog.getSaveFileName(self, "Simpan hasil", default, SAVE_FILTER)
        if path:
            self.export(Path(path))

    def export(self, path: Path) -> None:
        if self.image is None:
            return
        if self.source_path is not None and path.resolve() == self.source_path.resolve():
            self.set_status("Tidak boleh menimpa gambar asli. Pilih nama file lain.", "error")
            return
        if self.analysis is None:
            self.set_status("Tunggu OCR selesai sebelum mengekspor.", "warn")
            return
        rendered = self.rendered()
        plan = self.canvas.plan()
        analysis = self.analysis
        expected = set(self.preset.redact_keys)
        self.set_status("Memverifikasi hasil (OCR ulang)...")
        self._run(
            lambda: verify(self._engine_get(), rendered, analysis, plan, expected_keys=expected),
            lambda result: self._after_verify(result, rendered, path),
        )

    def _after_verify(self, result: Verification, rendered: Rendered, path: Path) -> None:
        self.last_verification = result
        if result.critical:
            self.set_status(result.summary(), "error")
            answer = self.ask_save_anyway(result)
            if not answer:
                return
        elif not result.ok:
            self.set_status(result.summary(), "warn")
        save_clean(rendered.final, path)
        msg = f"Disimpan ke {path.name} (tanpa metadata)."
        if result.ok:
            self.set_status(
                f"AMAN: tidak ada nomor identitas/wajah/data tersensor yang terbaca ulang. {msg}",
                "ok",
            )
        else:
            self.status.setText(self.status.text() + f"\n{msg}")

    def ask_save_anyway(self, result: Verification) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle("Data masih terbaca!")
        box.setText("NIK masih terbaca setelah disensor. Perbesar atau tambah kotak sensor.")
        box.setDetailedText(result.summary())
        save = box.addButton("Tetap simpan", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Batal", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is save
