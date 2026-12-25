"""Kanvas pratinjau: gambar + kotak sensor yang bisa dicentang, digeser, dan digambar manual."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
)

from safektp.redact.boxes import RedactBox, RedactPlan


def pil_to_qimage(image: Image.Image) -> QImage:
    rgba = image.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    return QImage(
        data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888
    ).copy()


class BoxItem(QGraphicsPolygonItem):
    """Satu kotak sensor. Posisi item (geseran) dicatat sebagai offset dari poligon asal."""

    def __init__(self, box: RedactBox) -> None:
        super().__init__(QPolygonF([QPointF(x, y) for x, y in box.quad]))
        self.box = box
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
        )
        self.setZValue(1)
        self.refresh()

    def refresh(self) -> None:
        if self.box.enabled:
            self.setBrush(QBrush(QColor(0, 0, 0, 200)))
            self.setPen(QPen(QColor(220, 40, 40), 2))
        else:
            self.setBrush(QBrush(Qt.BrushStyle.NoBrush))
            self.setPen(QPen(QColor(120, 120, 120), 1.5, Qt.PenStyle.DashLine))

    def current_box(self) -> RedactBox:
        p = self.pos()
        return self.box.moved(p.x(), p.y())


class Canvas(QGraphicsView):
    """Tampilkan gambar dan kotak. Seret di area kosong untuk menggambar kotak baru."""

    boxes_changed = Signal()  # daftar kotak berubah (tambah, hapus, ganti rencana)
    box_moved = Signal()  # geseran selesai (tombol mouse dilepas)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setBackgroundBrush(QColor(60, 63, 68))
        self._pixmap: QGraphicsPixmapItem | None = None
        self._items: list[BoxItem] = []
        self._drag_start: QPointF | None = None
        self._rubber: QGraphicsRectItem | None = None
        self.draw_enabled = True
        self._boxes_visible = True

    # --- gambar & kotak ---------------------------------------------------------------
    def set_image(self, image: Image.Image) -> None:
        scene = self.scene()
        scene.clear()
        self._items = []
        self._pixmap = scene.addPixmap(QPixmap.fromImage(pil_to_qimage(image)))
        scene.setSceneRect(QRectF(0, 0, image.width, image.height))
        self.fit()

    def show_preview(self, image: Image.Image) -> None:
        """Ganti gambar dasar tanpa menghapus kotak (dipakai untuk pratinjau hasil)."""
        if self._pixmap is not None:
            self._pixmap.setPixmap(QPixmap.fromImage(pil_to_qimage(image)))

    def set_boxes_visible(self, visible: bool) -> None:
        self._boxes_visible = visible
        for item in self._items:
            item.setVisible(visible)

    def fit(self) -> None:
        if self._pixmap is not None:
            self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def set_plan(self, plan: RedactPlan) -> None:
        for item in self._items:
            self.scene().removeItem(item)
        self._items = [BoxItem(b) for b in plan.boxes]
        for item in self._items:
            item.setVisible(self._boxes_visible)
            self.scene().addItem(item)
        self.boxes_changed.emit()

    def plan(self) -> RedactPlan:
        """Rencana sensor terkini, termasuk geseran yang dilakukan pengguna."""
        return RedactPlan([item.current_box() for item in self._items])

    def items_list(self) -> list[BoxItem]:
        return list(self._items)

    def add_box(self, box: RedactBox) -> BoxItem:
        item = BoxItem(box)
        item.setVisible(self._boxes_visible)
        self.scene().addItem(item)
        self._items.append(item)
        self.boxes_changed.emit()
        return item

    def remove_selected(self) -> int:
        selected = [i for i in self._items if i.isSelected()]
        for item in selected:
            self.scene().removeItem(item)
            self._items.remove(item)
        if selected:
            self.boxes_changed.emit()
        return len(selected)

    def refresh(self) -> None:
        for item in self._items:
            item.refresh()

    # --- interaksi ----------------------------------------------------------------------
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def mousePressEvent(self, event) -> None:
        if (
            self.draw_enabled
            and self._pixmap is not None
            and event.button() == Qt.MouseButton.LeftButton
            and not isinstance(self.itemAt(event.position().toPoint()), BoxItem)
        ):
            self._drag_start = self.mapToScene(event.position().toPoint())
            self._rubber = self.scene().addRect(
                QRectF(self._drag_start, self._drag_start),
                QPen(QColor(220, 40, 40), 2, Qt.PenStyle.DashLine),
            )
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start is not None and self._rubber is not None:
            end = self.mapToScene(event.position().toPoint())
            self._rubber.setRect(QRectF(self._drag_start, end).normalized())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_start is not None and self._rubber is not None:
            rect = self._rubber.rect()
            self.scene().removeItem(self._rubber)
            self._rubber = None
            self._drag_start = None
            if rect.width() >= 4 and rect.height() >= 4:
                self.add_box(
                    RedactBox.from_rect(
                        rect.left(), rect.top(), rect.right(), rect.bottom(), label="Manual"
                    )
                )
            return
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.box_moved.emit()
