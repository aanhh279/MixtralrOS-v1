#!/usr/bin/env python3
"""Notification system thật – popup góc màn hình, queue, timeout"""
import os
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QApplication
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint, pyqtProperty
from PyQt6.QtGui import QFont, QColor, QPainter, QLinearGradient

NOTIF_W = 320
NOTIF_H = 80
NOTIF_MARGIN = 12
NOTIF_DURATION = 4000  # ms

class NotificationPopup(QWidget):
    def __init__(self, title, text, icon="🔔", level="info", on_close=None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._on_close = on_close
        self._opacity = 0.0
        self.setFixedSize(NOTIF_W, NOTIF_H)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 10, 10)
        layout.setSpacing(10)

        icon_lbl = QLabel(icon)
        icon_lbl.setFont(QFont("Segoe UI Emoji", 20))
        icon_lbl.setFixedWidth(36)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setStyleSheet("background:transparent;")
        layout.addWidget(icon_lbl)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title_lbl = QLabel(title)
        title_lbl.setFont(QFont("DejaVu Sans", 10, QFont.Weight.Bold))
        title_lbl.setStyleSheet(f"color:{'#58a6ff' if level=='info' else '#f85149' if level=='error' else '#3fb950'}; background:transparent;")
        body_lbl = QLabel(text)
        body_lbl.setFont(QFont("DejaVu Sans", 9))
        body_lbl.setStyleSheet("color:#c9d1d9; background:transparent;")
        body_lbl.setWordWrap(True)
        text_col.addWidget(title_lbl)
        text_col.addWidget(body_lbl)
        layout.addLayout(text_col, 1)

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(20, 20)
        close_btn.setFlat(True)
        close_btn.setStyleSheet("color:#8b949e; background:transparent; border:none; font-size:12px;")
        close_btn.clicked.connect(self._dismiss)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignTop)

        self._level = level
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._dismiss)
        self._timer.start(NOTIF_DURATION)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self._opacity)
        color = {"info":"#161b22","error":"#1f1318","success":"#0f1f14"}.get(self._level,"#161b22")
        border = {"info":"#30363d","error":"#f85149","success":"#3fb950"}.get(self._level,"#30363d")
        p.setBrush(QColor(color))
        pen = p.pen(); pen.setColor(QColor(border)); pen.setWidth(1); p.setPen(pen)
        p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1), 10, 10)

    @pyqtProperty(float)
    def opacity(self): return self._opacity

    @opacity.setter
    def opacity(self, v):
        self._opacity = v
        self.update()

    def show_animated(self, target_pos: QPoint):
        self.move(target_pos.x(), target_pos.y() + 30)
        self.show()
        anim_pos = QPropertyAnimation(self, b"pos", self)
        anim_pos.setDuration(250)
        anim_pos.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim_pos.setEndValue(target_pos)
        anim_pos.start()
        anim_op = QPropertyAnimation(self, b"opacity", self)
        anim_op.setDuration(250)
        anim_op.setStartValue(0.0)
        anim_op.setEndValue(1.0)
        anim_op.start()
        self._anims = [anim_pos, anim_op]

    def _dismiss(self):
        self._timer.stop()
        anim = QPropertyAnimation(self, b"opacity", self)
        anim.setDuration(200)
        anim.setEndValue(0.0)
        anim.finished.connect(self._finish)
        anim.start()
        self._fade_anim = anim

    def _finish(self):
        self.hide()
        if self._on_close:
            self._on_close(self)


class NotificationCenter:
    """Singleton quản lý queue thông báo, hiện góc phải dưới"""
    _instance = None

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._queue = []
        self._active = []

    def notify(self, title, text="", icon="🔔", level="info"):
        popup = NotificationPopup(
            title, text, icon, level,
            on_close=self._on_close
        )
        pos = self._next_pos()
        popup.show_animated(pos)
        self._active.append(popup)

    def _next_pos(self):
        screen = QApplication.primaryScreen().geometry()
        x = screen.right() - NOTIF_W - NOTIF_MARGIN
        y = screen.bottom() - NOTIF_H - NOTIF_MARGIN
        for p in self._active:
            if p.isVisible():
                y -= (NOTIF_H + NOTIF_MARGIN)
        return QPoint(x, y)

    def _on_close(self, popup):
        if popup in self._active:
            self._active.remove(popup)
        popup.deleteLater()
