#!/usr/bin/env python3
"""WindowManager – cửa sổ kéo thả tự do hoàn toàn, không bị cản"""
import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QSizeGrip, QApplication
)
from PyQt6.QtCore import Qt, QPoint, QRect, QSize, pyqtSignal
from PyQt6.QtGui import (
    QFont, QColor, QPainter, QLinearGradient,
    QIcon, QPixmap, QPen
)

def _emoji_icon(emoji: str, size: int = 24) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setFont(QFont("Segoe UI Emoji", int(size * 0.72)))
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, emoji)
    p.end()
    return QIcon(pix)

_WINDOW_META = {
    "MixtralrTerminal":    ("🖥",  "Terminal"),
    "MixtralrExplorer":    ("📁",  "File Explorer"),
    "MixtralrBrowser":     ("🌐",  "Browser"),
    "MixtralrSettings":    ("⚙",  "Settings"),
    "MixtralrCalculator":  ("🧮", "Calculator"),
    "MixtralrTextEditor":  ("📝",  "Text Editor"),
    "MixtralrImageViewer": ("🖼",  "Image Viewer"),
    "MixtralrTaskManager": ("📊",  "Task Manager"),
}

TITLEBAR_H = 34
BORDER     = 3
RESIZE_HIT = 8


class TitleBar(QWidget):
    sig_close = pyqtSignal()
    sig_max   = pyqtSignal()
    sig_min   = pyqtSignal()
    sig_drag  = pyqtSignal(QPoint)

    def __init__(self, title="", icon="", parent=None):
        super().__init__(parent)
        self.setFixedHeight(TITLEBAR_H)
        self._drag_pos = None
        self._maximized = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 4, 0)
        lay.setSpacing(4)

        self._icon_lbl = QLabel(icon or "⬜")
        self._icon_lbl.setFont(QFont("Segoe UI Emoji", 14))
        self._icon_lbl.setFixedWidth(22)
        self._icon_lbl.setStyleSheet("background:transparent;color:#e6edf3;")
        lay.addWidget(self._icon_lbl)

        self._title_lbl = QLabel(title)
        self._title_lbl.setFont(QFont("DejaVu Sans", 10, QFont.Weight.Bold))
        self._title_lbl.setStyleSheet("background:transparent;color:#e6edf3;")
        lay.addWidget(self._title_lbl, 1)

        def _btn(text, color, hover, cb):
            b = QPushButton(text)
            b.setFixedSize(26, 22)
            b.setFlat(True)
            b.setCursor(Qt.CursorShape.ArrowCursor)
            b.setStyleSheet(
                f"QPushButton{{background:transparent;color:{color};border:none;"
                f"border-radius:4px;font-size:12px;}}"
                f"QPushButton:hover{{background:{hover};}}"
            )
            b.clicked.connect(cb)
            return b

        lay.addWidget(_btn("─", "#8b949e", "#30363d", self.sig_min.emit))
        self._max_btn = _btn("□", "#8b949e", "#30363d", self.sig_max.emit)
        lay.addWidget(self._max_btn)
        lay.addWidget(_btn("✕", "#f85149", "#4a1010", self.sig_close.emit))

    def set_title(self, t): self._title_lbl.setText(t)
    def set_icon(self, i):  self._icon_lbl.setText(i)
    def set_maximized(self, v):
        self._maximized = v
        self._max_btn.setText("❐" if v else "□")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = e.globalPosition().toPoint()

    def mouseMoveEvent(self, e):
        if self._drag_pos and e.buttons() & Qt.MouseButton.LeftButton:
            delta = e.globalPosition().toPoint() - self._drag_pos
            self._drag_pos = e.globalPosition().toPoint()
            self.sig_drag.emit(delta)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.sig_max.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0, QColor("#1c2128"))
        grad.setColorAt(1, QColor("#161b22"))
        p.fillRect(self.rect(), grad)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#58a6ff"))
        p.drawRect(0, self.height()-2, self.width(), 2)


class FloatWindow(QWidget):
    closed = pyqtSignal(object)

    def __init__(self, child: QWidget, title: str, icon: str = "",
                 parent: QWidget = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        # ── KÉOTHẢ TỰ DO: không dùng SubWindow flag ──────────────
        # Để cửa sổ là widget con bình thường, có thể di chuyển
        # ra khỏi vùng cha hoàn toàn tự do
        self.setWindowFlags(Qt.WindowType.Widget)

        self._child    = child
        self._icon     = icon
        self._title    = title
        self._is_max   = False
        self._pre_max  = QRect()
        self._resizing = False
        self._resize_dir = None
        self._resize_start_pos  = None
        self._resize_start_geo  = None
        self.setMouseTracking(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(BORDER, 0, BORDER, BORDER)
        outer.setSpacing(0)

        self._titlebar = TitleBar(title, icon, self)
        self._titlebar.sig_close.connect(self.close)
        self._titlebar.sig_max.connect(self._toggle_max)
        self._titlebar.sig_min.connect(self._minimize)
        self._titlebar.sig_drag.connect(self._on_drag)
        outer.addWidget(self._titlebar)

        self._content = QWidget()
        self._content.setObjectName("FloatWindowContent")
        cl = QVBoxLayout(self._content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(child)
        outer.addWidget(self._content, 1)

        self._grip = QSizeGrip(self)
        self._grip.setFixedSize(16, 16)
        self.setMinimumSize(200, 120)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#30363d"), BORDER)
        p.setPen(pen)
        p.setBrush(QColor("#0d1117"))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 6, 6)

    # ── Drag – di chuyển HOÀN TOÀN tự do, không clip ─────────────
    def _on_drag(self, delta: QPoint):
        if self._is_max:
            return
        new_pos = self.pos() + delta
        # KHÔNG có giới hạn nào – tự do hoàn toàn
        self.move(new_pos)

    def _toggle_max(self):
        parent = self.parentWidget()
        if self._is_max:
            self._is_max = False
            self._titlebar.set_maximized(False)
            self.setGeometry(self._pre_max)
        else:
            self._pre_max = self.geometry()
            self._is_max = True
            self._titlebar.set_maximized(True)
            if parent:
                self.setGeometry(0, 0, parent.width(), parent.height())
            else:
                screen = QApplication.primaryScreen().geometry()
                self.setGeometry(screen)
        self.raise_()

    def _minimize(self):
        self.hide()

    # ── Resize edges ──────────────────────────────────────────────
    def _edge_hit(self, pos: QPoint):
        r = self.rect()
        x, y = pos.x(), pos.y()
        w, h = r.width(), r.height()
        HIT = RESIZE_HIT
        left   = x < HIT
        right  = x > w - HIT
        top    = y < HIT
        bottom = y > h - HIT
        if top and left:     return "TL"
        if top and right:    return "TR"
        if bottom and left:  return "BL"
        if bottom and right: return "BR"
        if left:   return "L"
        if right:  return "R"
        if top:    return "T"
        if bottom: return "B"
        return None

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            hit = self._edge_hit(e.pos())
            if hit:
                self._resizing = True
                self._resize_dir = hit
                self._resize_start_pos = e.globalPosition().toPoint()
                self._resize_start_geo = self.geometry()
            self.raise_()

    def mouseMoveEvent(self, e):
        if self._resizing and e.buttons() & Qt.MouseButton.LeftButton:
            delta = e.globalPosition().toPoint() - self._resize_start_pos
            geo   = QRect(self._resize_start_geo)
            dx, dy = delta.x(), delta.y()
            d = self._resize_dir
            if "R" in d: geo.setRight(geo.right() + dx)
            if "B" in d: geo.setBottom(geo.bottom() + dy)
            if "L" in d: geo.setLeft(geo.left() + dx)
            if "T" in d: geo.setTop(geo.top() + dy)
            if geo.width() >= self.minimumWidth() and \
               geo.height() >= self.minimumHeight():
                self.setGeometry(geo)
            return

        hit = self._edge_hit(e.pos())
        cursors = {
            "TL": Qt.CursorShape.SizeFDiagCursor,
            "BR": Qt.CursorShape.SizeFDiagCursor,
            "TR": Qt.CursorShape.SizeBDiagCursor,
            "BL": Qt.CursorShape.SizeBDiagCursor,
            "L":  Qt.CursorShape.SizeHorCursor,
            "R":  Qt.CursorShape.SizeHorCursor,
            "T":  Qt.CursorShape.SizeVerCursor,
            "B":  Qt.CursorShape.SizeVerCursor,
        }
        self.setCursor(cursors.get(hit, Qt.CursorShape.ArrowCursor))

    def mouseReleaseEvent(self, e):
        self._resizing   = False
        self._resize_dir = None

    def closeEvent(self, e):
        self.closed.emit(self)
        super().closeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._grip.move(self.width() - 16, self.height() - 16)

    def windowTitle(self):     return self._title
    def setWindowTitle(self, t):
        self._title = t
        self._titlebar.set_title(t)
    def widget(self): return self._child


class WindowManager(QWidget):
    def __init__(self, desktop, parent=None):
        super().__init__(parent)
        self.desktop  = desktop
        self._windows = []
        self.setMouseTracking(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

    class _MdiCompat:
        def __init__(self, wm): self._wm = wm
        def subWindowList(self): return self._wm._windows
        def activeSubWindow(self):
            vis = [w for w in self._wm._windows if w.isVisible()]
            return vis[-1] if vis else None
        def setActiveSubWindow(self, w):
            if w: w.raise_(); w.activateWindow()
        @property
        def width(self):  return self._wm.width
        @property
        def height(self): return self._wm.height

    @property
    def mdi(self): return self._MdiCompat(self)

    def open_window(self, child: QWidget) -> FloatWindow:
        cls = type(child).__name__
        emoji, label = _WINDOW_META.get(
            cls, ("⬜", child.windowTitle() or cls))

        win = FloatWindow(child, label, emoji, parent=self)
        win.closed.connect(self._on_closed)

        default_sizes = {
            "MixtralrCalculator": (400, 580),
            "MixtralrTerminal":   (780, 460),
        }
        w, h = default_sizes.get(cls, (840, 560))
        win.resize(w, h)

        offset   = len(self._windows) * 30
        parent_w = self.width()
        parent_h = self.height()
        x = min(offset + 40, max(0, parent_w - w - 20))
        y = min(offset + 40, max(0, parent_h - h - 40))
        win.move(x, y)

        self._windows.append(win)
        win.show()
        win.raise_()
        return win

    def _on_closed(self, win: FloatWindow):
        if win in self._windows:
            self._windows.remove(win)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        for w in self._windows:
            if w._is_max:
                w.setGeometry(0, 0, self.width(), self.height())
