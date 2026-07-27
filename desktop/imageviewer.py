#!/usr/bin/env python3
"""Image Viewer – zoom, pan, rotate, slideshow, info"""
import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QScrollArea, QSizePolicy,
    QSlider, QStatusBar, QFrame
)
from PyQt6.QtCore import Qt, QTimer, QPoint, QSize
from PyQt6.QtGui import (
    QPixmap, QPainter, QColor, QTransform,
    QWheelEvent, QMouseEvent, QFont, QKeySequence
)

SUPPORTED = ("*.png","*.jpg","*.jpeg","*.bmp","*.gif","*.webp",
             "*.tiff","*.tif","*.ico","*.svg")

class ImageCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self._pixmap = None
        self._zoom = 1.0
        self._rotation = 0
        self._pan = QPoint(0,0)
        self._drag_start = None
        self._drag_pan = None
        self.setMinimumSize(200,200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_pixmap(self, pix: QPixmap):
        self._pixmap = pix
        self._zoom = 1.0
        self._rotation = 0
        self._pan = QPoint(0,0)
        self.fit_to_window()
        self.update()

    def fit_to_window(self):
        if not self._pixmap: return
        pw, ph = self._pixmap.width(), self._pixmap.height()
        ww, wh = self.width() or 800, self.height() or 600
        self._zoom = min(ww/pw, wh/ph, 1.0)
        self._pan = QPoint(0,0)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#0d1117"))
        if not self._pixmap:
            p.setPen(QColor("#484f58"))
            p.setFont(QFont("DejaVu Sans",14))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "🖼  No image\n\nDrag & drop or open a file")
            return
        cx, cy = self.width()//2, self.height()//2
        p.translate(cx + self._pan.x(), cy + self._pan.y())
        p.rotate(self._rotation)
        p.scale(self._zoom, self._zoom)
        pw, ph = self._pixmap.width(), self._pixmap.height()
        p.drawPixmap(-pw//2, -ph//2, self._pixmap)

    def wheelEvent(self, e: QWheelEvent):
        delta = e.angleDelta().y()
        factor = 1.15 if delta > 0 else 1/1.15
        self._zoom = max(0.05, min(self._zoom * factor, 50.0))
        self.update()

    def mousePressEvent(self, e: QMouseEvent):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_start = e.pos()
            self._drag_pan = QPoint(self._pan)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e: QMouseEvent):
        if self._drag_start:
            delta = e.pos() - self._drag_start
            self._pan = self._drag_pan + delta
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag_start = None
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def rotate_left(self):
        self._rotation = (self._rotation - 90) % 360; self.update()

    def rotate_right(self):
        self._rotation = (self._rotation + 90) % 360; self.update()

    def zoom_in(self):
        self._zoom = min(self._zoom*1.25, 50); self.update()

    def zoom_out(self):
        self._zoom = max(self._zoom/1.25, 0.05); self.update()

    def zoom_reset(self):
        self._zoom=1.0; self._pan=QPoint(0,0); self.update()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if os.path.isfile(path):
                self.parent().load_image(path)

    zoom_level = property(lambda self: self._zoom)


class MixtralrImageViewer(QWidget):
    def __init__(self, path=None):
        super().__init__()
        self.setWindowTitle("🖼  Image Viewer")
        self.setMinimumSize(800,560)
        self.setAcceptDrops(True)

        self._files = []
        self._idx = 0
        self._slideshow_timer = QTimer()
        self._slideshow_timer.timeout.connect(self._next)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)

        # Toolbar
        tb = QWidget(); tb.setFixedHeight(44)
        tb.setObjectName("ImageToolbar")
        tbl = QHBoxLayout(tb)
        tbl.setContentsMargins(8,4,8,4); tbl.setSpacing(4)

        def btn(text, tip, cb):
            b = QPushButton(text)
            b.setFixedSize(34,34); b.setToolTip(tip)
            b.clicked.connect(cb)
            return b

        tbl.addWidget(btn("📂","Open file",self._open))
        tbl.addWidget(QFrame())
        tbl.addWidget(btn("←","Previous [←]",self._prev))
        tbl.addWidget(btn("→","Next [→]",self._next))
        tbl.addWidget(QFrame())
        tbl.addWidget(btn("↺","Rotate left",self.canvas.rotate_left if hasattr(self,'canvas') else lambda:None))
        tbl.addWidget(btn("↻","Rotate right",lambda:None))
        tbl.addWidget(QFrame())
        tbl.addWidget(btn("🔍+","Zoom in",lambda:None))
        tbl.addWidget(btn("🔍-","Zoom out",lambda:None))
        tbl.addWidget(btn("⊡","Fit to window",lambda:None))
        tbl.addWidget(btn("1:1","Actual size",lambda:None))
        tbl.addWidget(QFrame())
        self.btn_ss = btn("▶","Slideshow",self._toggle_slideshow)
        tbl.addWidget(self.btn_ss)
        tbl.addStretch()
        self.info_lbl = QLabel("")
        self.info_lbl.setStyleSheet("color:#8b949e; font-size:11px;")
        tbl.addWidget(self.info_lbl)
        layout.addWidget(tb)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(sep)

        # Canvas
        self.canvas = ImageCanvas()
        layout.addWidget(self.canvas, 1)

        # Re-bind buttons now canvas exists
        buttons_data = [
            ("📂","Open file",self._open),
            (None,None,None),
            ("←","Previous",self._prev),("→","Next",self._next),
            (None,None,None),
            ("↺","Rotate left",self.canvas.rotate_left),
            ("↻","Rotate right",self.canvas.rotate_right),
            (None,None,None),
            ("🔍+","Zoom in",self.canvas.zoom_in),
            ("🔍-","Zoom out",self.canvas.zoom_out),
            ("⊡","Fit to window",self.canvas.fit_to_window),
            ("1:1","Actual size",self.canvas.zoom_reset),
            (None,None,None),
        ]
        # Rebuild toolbar properly
        for i in reversed(range(tbl.count())): tbl.itemAt(i).widget() and tbl.itemAt(i).widget().deleteLater() if tbl.itemAt(i).widget() else None
        while tbl.count(): tbl.takeAt(0)
        for text, tip, cb in buttons_data:
            if text is None:
                f=QFrame();f.setFrameShape(QFrame.Shape.VLine);f.setFixedWidth(1)
                tbl.addWidget(f)
            else:
                b=QPushButton(text);b.setFixedSize(34,34);b.setToolTip(tip)
                b.clicked.connect(cb);tbl.addWidget(b)
        self.btn_ss = QPushButton("▶")
        self.btn_ss.setFixedSize(34,34); self.btn_ss.setToolTip("Slideshow")
        self.btn_ss.clicked.connect(self._toggle_slideshow)
        tbl.addWidget(self.btn_ss)
        tbl.addStretch()
        self.info_lbl = QLabel("")
        self.info_lbl.setStyleSheet("color:#8b949e; font-size:11px;")
        tbl.addWidget(self.info_lbl)

        # Status bar
        self.status = QLabel("  Open an image to begin")
        self.status.setFixedHeight(22)
        self.status.setStyleSheet("color:#8b949e;font-size:11px;padding-left:8px;")
        layout.addWidget(self.status)

        if path and os.path.isfile(path):
            self.load_image(path)

    def load_image(self, path):
        pix = QPixmap(path)
        if pix.isNull():
            self.status.setText(f"  ❌ Cannot load: {path}")
            return
        self.canvas.set_pixmap(pix)
        self.setWindowTitle(f"🖼  {os.path.basename(path)}")
        size = os.path.getsize(path)
        self.info_lbl.setText(
            f"{pix.width()}×{pix.height()}  |  "
            f"{size//1024}KB  |  "
            f"{os.path.basename(path)}")
        self.status.setText(f"  {path}")
        # Load adjacent files for prev/next
        folder = os.path.dirname(path)
        exts = {".png",".jpg",".jpeg",".bmp",".gif",".webp",".tiff",".tif",".ico"}
        try:
            self._files = sorted([
                os.path.join(folder,f) for f in os.listdir(folder)
                if os.path.splitext(f)[1].lower() in exts
            ])
            self._idx = self._files.index(path) if path in self._files else 0
        except Exception:
            self._files = [path]; self._idx = 0

    def _open(self):
        path, _ = QFileDialog.getOpenFileName(
            self,"Open Image","",
            "Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tiff *.ico)")
        if path: self.load_image(path)

    def _prev(self):
        if self._files:
            self._idx = (self._idx-1) % len(self._files)
            self.load_image(self._files[self._idx])

    def _next(self):
        if self._files:
            self._idx = (self._idx+1) % len(self._files)
            self.load_image(self._files[self._idx])

    def _toggle_slideshow(self):
        if self._slideshow_timer.isActive():
            self._slideshow_timer.stop()
            self.btn_ss.setText("▶")
        else:
            self._slideshow_timer.start(3000)
            self.btn_ss.setText("⏸")

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Left:  self._prev()
        elif k == Qt.Key.Key_Right: self._next()
        elif k == Qt.Key.Key_Plus or k == Qt.Key.Key_Equal: self.canvas.zoom_in()
        elif k == Qt.Key.Key_Minus: self.canvas.zoom_out()
        elif k == Qt.Key.Key_0: self.canvas.zoom_reset()
        elif k == Qt.Key.Key_F: self.canvas.fit_to_window()
        else: super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if urls: self.load_image(urls[0].toLocalFile())
