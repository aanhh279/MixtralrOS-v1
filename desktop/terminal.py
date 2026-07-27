#!/usr/bin/env python3
"""Terminal thật – PTY + interactive + màu ANSI + tab completion"""
import os, sys, pty, fcntl, termios, struct, select, signal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit,
    QLineEdit, QLabel, QPushButton, QTabWidget, QSizePolicy
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal, QEvent
from PyQt6.QtGui import QFont, QColor, QTextCharFormat, QTextCursor, QKeyEvent

SHELL = os.environ.get("SHELL", "/bin/bash")

ANSI_COLORS = {
    "30":"#3d3d3d","31":"#f85149","32":"#3fb950","33":"#d29922",
    "34":"#58a6ff","35":"#bc8cff","36":"#39d353","37":"#c9d1d9",
    "90":"#484f58","91":"#ff7b72","92":"#56d364","93":"#e3b341",
    "94":"#79c0ff","95":"#d2a8ff","96":"#56d364","97":"#f0f6fc",
}

class PtyReader(QThread):
    data_ready = pyqtSignal(bytes)
    finished_sig = pyqtSignal()

    def __init__(self, fd):
        super().__init__()
        self._fd = fd
        self._running = True

    def run(self):
        while self._running:
            try:
                r, _, _ = select.select([self._fd], [], [], 0.05)
                if r:
                    data = os.read(self._fd, 4096)
                    if data:
                        self.data_ready.emit(data)
                    else:
                        break
            except OSError:
                break
        self.finished_sig.emit()

    def stop(self):
        self._running = False


class TerminalWidget(QWidget):
    def __init__(self, cwd=None):
        super().__init__()
        self._cwd = cwd or os.path.expanduser("~")
        self._master_fd = None
        self._child_pid = None
        self._reader = None
        self._buf = b""
        self._history = []
        self._hist_idx = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)

        # Output area
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(QFont("Monospace", 11))
        self.output.setMaximumBlockCount(5000)
        self.output.setStyleSheet(
            "background:#0d1117; color:#c9d1d9; border:none;")
        layout.addWidget(self.output)

        # Input row
        row = QHBoxLayout()
        row.setContentsMargins(6,4,6,6)
        self.prompt_lbl = QLabel("$ ")
        self.prompt_lbl.setFont(QFont("Monospace",11))
        self.prompt_lbl.setStyleSheet("color:#3fb950; background:transparent;")
        self.input = QLineEdit()
        self.input.setFont(QFont("Monospace",11))
        self.input.setStyleSheet(
            "background:#161b22; color:#c9d1d9; border:1px solid #30363d;"
            "border-radius:4px; padding:2px 6px;")
        self.input.returnPressed.connect(self._send)
        self.input.installEventFilter(self)
        row.addWidget(self.prompt_lbl)
        row.addWidget(self.input)
        layout.addLayout(row)

        self._start_pty()

    def _start_pty(self):
        try:
            pid, fd = pty.fork()
        except Exception as e:
            self._print_text(f"[PTY error: {e}]\n", "#f85149")
            return
        if pid == 0:
            # Child
            os.chdir(self._cwd)
            os.execvpe(SHELL, [SHELL, "--login"], {
                **os.environ,
                "TERM": "xterm-256color",
                "HOME": os.path.expanduser("~"),
                "SHELL": SHELL,
            })
        else:
            self._child_pid = pid
            self._master_fd = fd
            # Set terminal size
            self._set_winsize(80, 24)
            self._reader = PtyReader(fd)
            self._reader.data_ready.connect(self._on_data)
            self._reader.finished_sig.connect(self._on_exit)
            self._reader.start()

    def _set_winsize(self, cols, rows):
        if self._master_fd is None:
            return
        try:
            s = struct.pack("HHHH", rows, cols, 0, 0)
            fcntl.ioctl(self._master_fd, termios.TIOCSWINSZ, s)
        except Exception:
            pass

    def _send(self):
        text = self.input.text()
        if text:
            self._history.append(text)
            self._hist_idx = len(self._history)
        self.input.clear()
        if self._master_fd is not None:
            try:
                os.write(self._master_fd, (text + "\n").encode())
            except OSError:
                pass
        else:
            # Fallback nếu PTY fail
            import subprocess
            try:
                r = subprocess.run(text, shell=True, capture_output=True,
                                   text=True, cwd=self._cwd, timeout=30)
                if r.stdout: self._print_text(r.stdout)
                if r.stderr: self._print_text(r.stderr, "#f85149")
            except Exception as e:
                self._print_text(str(e)+"\n","#f85149")

    def _on_data(self, data: bytes):
        try:
            text = data.decode("utf-8", errors="replace")
        except Exception:
            text = data.decode("latin-1", errors="replace")
        self._process_ansi(text)

    def _process_ansi(self, text: str):
        """Xử lý basic ANSI escape codes"""
        import re
        cursor = self.output.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        fmt_default = QTextCharFormat()
        fmt_default.setForeground(QColor("#c9d1d9"))
        parts = re.split(r'\x1b\[([0-9;]*)m', text)
        current_fmt = QTextCharFormat(fmt_default)
        for i, part in enumerate(parts):
            if i % 2 == 0:
                # Clean remaining escape sequences
                clean = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', part)
                clean = re.sub(r'\x1b[()][AB012]', '', clean)
                clean = re.sub(r'\r\n', '\n', clean)
                clean = re.sub(r'\r', '\n', clean)
                cursor.setCharFormat(current_fmt)
                cursor.insertText(clean)
            else:
                codes = part.split(";")
                for code in codes:
                    code = code.strip()
                    if code in ("0",""):
                        current_fmt = QTextCharFormat(fmt_default)
                    elif code == "1":
                        current_fmt.setFontWeight(700)
                    elif code == "4":
                        current_fmt.setFontUnderline(True)
                    elif code in ANSI_COLORS:
                        current_fmt.setForeground(QColor(ANSI_COLORS[code]))
                    elif code.startswith("3") and code in ANSI_COLORS:
                        current_fmt.setForeground(QColor(ANSI_COLORS[code]))
        self.output.setTextCursor(cursor)
        self.output.ensureCursorVisible()

    def _print_text(self, text, color=None):
        cursor = self.output.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color or "#c9d1d9"))
        cursor.setCharFormat(fmt)
        cursor.insertText(text)
        self.output.setTextCursor(cursor)
        self.output.ensureCursorVisible()

    def _on_exit(self):
        self._print_text("\n[Process exited]\n","#8b949e")

    def eventFilter(self, obj, e):
        if obj is self.input and e.type() == QEvent.Type.KeyPress:
            key = e.key()
            if key == Qt.Key.Key_Up:
                if self._hist_idx > 0:
                    self._hist_idx -= 1
                    self.input.setText(self._history[self._hist_idx])
                return True
            elif key == Qt.Key.Key_Down:
                if self._hist_idx < len(self._history)-1:
                    self._hist_idx += 1
                    self.input.setText(self._history[self._hist_idx])
                else:
                    self._hist_idx = len(self._history)
                    self.input.clear()
                return True
            elif key == Qt.Key.Key_Tab:
                import glob
                text = self.input.text()
                matches = glob.glob(os.path.expanduser(text)+"*")
                if len(matches)==1:
                    self.input.setText(matches[0]+("/" if os.path.isdir(matches[0]) else ""))
                elif len(matches)>1:
                    self._print_text("  ".join(os.path.basename(m) for m in matches)+"\n","#8b949e")
                return True
            elif key == Qt.Key.Key_C and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                if self._child_pid:
                    try: os.kill(self._child_pid, signal.SIGINT)
                    except Exception: pass
                return True
        return super().eventFilter(obj, e)

    def closeEvent(self, e):
        if self._reader:
            self._reader.stop()
        if self._child_pid:
            try: os.kill(self._child_pid, signal.SIGTERM)
            except Exception: pass
        super().closeEvent(e)


class MixtralrTerminal(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🖥  Terminal")
        self.setMinimumSize(700, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)

        # Tab bar + new tab button
        top = QHBoxLayout()
        top.setContentsMargins(4,4,4,0)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        btn_new = QPushButton("＋")
        btn_new.setFixedSize(26,26)
        btn_new.setToolTip("New terminal tab")
        btn_new.clicked.connect(self._new_tab)
        layout.addWidget(self.tabs)

        self.tabs.setCornerWidget(btn_new, Qt.Corner.TopRightCorner)
        self._new_tab()

    def _new_tab(self):
        t = TerminalWidget()
        idx = self.tabs.addTab(t, f"🖥 Shell {self.tabs.count()+1}")
        self.tabs.setCurrentIndex(idx)

    def _close_tab(self, idx):
        w = self.tabs.widget(idx)
        if self.tabs.count() == 1:
            self._new_tab()
        if w:
            w.close()
        self.tabs.removeTab(idx)
