#!/usr/bin/env python3
"""Calculator thật – scientific, history, keyboard support"""
import math
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QListWidget, QListWidgetItem,
    QSplitter, QFrame
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QKeyEvent

class MixtralrCalculator(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🧮  Calculator")
        self.setFixedSize(400, 580)
        self._expr = ""
        self._result = ""
        self._history = []
        self._sci_mode = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)

        # Mode toggle
        mode_row = QHBoxLayout()
        mode_row.setContentsMargins(8,6,8,2)
        self.btn_std = QPushButton("Standard")
        self.btn_sci = QPushButton("Scientific")
        for b in (self.btn_std, self.btn_sci):
            b.setFixedHeight(26); b.setCheckable(True)
            mode_row.addWidget(b)
        self.btn_std.setChecked(True)
        self.btn_std.clicked.connect(lambda: self._set_mode(False))
        self.btn_sci.clicked.connect(lambda: self._set_mode(True))
        layout.addLayout(mode_row)

        # Display
        display = QWidget()
        display.setFixedHeight(110)
        display.setObjectName("CalcDisplay")
        disp_l = QVBoxLayout(display)
        disp_l.setContentsMargins(12,8,12,8)
        disp_l.setSpacing(2)

        self.expr_lbl = QLabel("")
        self.expr_lbl.setFont(QFont("DejaVu Sans",11))
        self.expr_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.expr_lbl.setStyleSheet("color:#8b949e; background:transparent;")
        self.expr_lbl.setWordWrap(True)

        self.result_lbl = QLabel("0")
        self.result_lbl.setFont(QFont("DejaVu Sans", 30, QFont.Weight.Light))
        self.result_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.result_lbl.setStyleSheet("color:#e6edf3; background:transparent;")

        disp_l.addWidget(self.expr_lbl)
        disp_l.addStretch()
        disp_l.addWidget(self.result_lbl)
        layout.addWidget(display)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(sep)

        # Buttons
        self.btn_area = QWidget()
        self.btn_grid = QGridLayout(self.btn_area)
        self.btn_grid.setSpacing(2)
        self.btn_grid.setContentsMargins(4,4,4,4)
        layout.addWidget(self.btn_area, 1)

        self._build_standard()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _clear_grid(self):
        while self.btn_grid.count():
            item = self.btn_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _set_mode(self, sci: bool):
        self._sci_mode = sci
        self.btn_std.setChecked(not sci)
        self.btn_sci.setChecked(sci)
        self._clear_grid()
        if sci:
            self.setFixedSize(520, 580)
            self._build_scientific()
        else:
            self.setFixedSize(400, 580)
            self._build_standard()

    def _mk_btn(self, text, row, col, colspan=1, style="normal"):
        b = QPushButton(text)
        b.setFixedHeight(56)
        b.setFont(QFont("DejaVu Sans", 13))
        colors = {
            "normal": ("background:#21262d;color:#e6edf3;",
                       "background:#30363d;"),
            "op":     ("background:#1a3a6e;color:#79c0ff;",
                       "background:#1f4a8a;"),
            "eq":     ("background:#1a4a9f;color:#ffffff;",
                       "background:#2060cf;"),
            "fn":     ("background:#161b22;color:#bc8cff;",
                       "background:#21262d;"),
            "clear":  ("background:#3a1a1a;color:#f85149;",
                       "background:#4a2a2a;"),
        }
        base, hover = colors.get(style, colors["normal"])
        b.setStyleSheet(f"QPushButton{{{base}border:1px solid #30363d;border-radius:6px;}}"
                        f"QPushButton:hover{{{hover}}}"
                        f"QPushButton:pressed{{background:#58a6ff;color:#0d1117;}}")
        b.clicked.connect(lambda _, t=text: self._press(t))
        self.btn_grid.addWidget(b, row, col, 1, colspan)
        return b

    def _build_standard(self):
        layout = [
            [("AC","clear"),("±","fn"),("%","fn"),("÷","op")],
            [("7",),("8",),("9",),("×","op")],
            [("4",),("5",),("6",),("−","op")],
            [("1",),("2",),("3",(1,1)),("+","op")],
            [("0","normal",1,2),(".","normal"),("=","eq")],
        ]
        for r, row in enumerate(layout):
            c = 0
            for item in row:
                text = item[0]
                style = item[1] if len(item)>1 and isinstance(item[1],str) else "normal"
                span = item[2] if len(item)>2 else 1
                self._mk_btn(text,r,c,span,style)
                c += span

    def _build_scientific(self):
        rows = [
            [("AC","clear"),("±","fn"),("%","fn"),("(",),(")",),("÷","op")],
            [("sin","fn"),("cos","fn"),("tan","fn"),("7",),("8",),("9",),("×","op")],
            [("ln","fn"),("log","fn"),("√","fn"),("4",),("5",),("6",),("−","op")],
            [("xʸ","fn"),("π","fn"),("e","fn"),("1",),("2",),("3",),("+" ,"op")],
            [("1/x","fn"),("n!","fn"),("EXP","fn"),("0","normal",1,2),(".","normal"),("=","eq")],
        ]
        for r, row in enumerate(rows):
            c=0
            for item in row:
                text=item[0];style=item[1] if len(item)>1 and isinstance(item[1],str) else "normal"
                span=item[3] if len(item)>3 else (item[2] if len(item)>2 and isinstance(item[2],int) else 1)
                self._mk_btn(text,r,c,span,style);c+=span

    def _press(self, key):
        REPLACE = {"÷":"/","×":"*","−":"-","xʸ":"**"}
        if key == "=":
            self._calculate()
        elif key == "AC":
            self._expr = ""; self._result = ""; self._update()
        elif key == "±":
            try:
                v = float(self._result or "0")
                self._result = str(-v)
                self._update()
            except Exception: pass
        elif key == "%":
            try:
                v = float(self._result or "0")
                self._result = str(v/100)
                self._update()
            except Exception: pass
        elif key == "π":
            self._expr += str(math.pi); self._update()
        elif key == "e":
            self._expr += str(math.e); self._update()
        elif key == "√":
            self._expr += "math.sqrt("; self._update()
        elif key == "sin":
            self._expr += "math.sin(math.radians("; self._update()
        elif key == "cos":
            self._expr += "math.cos(math.radians("; self._update()
        elif key == "tan":
            self._expr += "math.tan(math.radians("; self._update()
        elif key == "ln":
            self._expr += "math.log("; self._update()
        elif key == "log":
            self._expr += "math.log10("; self._update()
        elif key == "1/x":
            try:
                v = float(self._result or "0")
                self._result = str(1/v); self._update()
            except Exception: pass
        elif key == "n!":
            try:
                v = int(float(self._result or "0"))
                self._result = str(math.factorial(v)); self._update()
            except Exception: pass
        elif key == "EXP":
            self._expr += "e"; self._update()
        else:
            self._expr += REPLACE.get(key, key)
            self._update()

    def _calculate(self):
        if not self._expr: return
        try:
            expr = self._expr.replace("^","**")
            # Close unclosed parens
            open_p = expr.count("(") - expr.count(")")
            expr += ")"*open_p
            result = eval(expr, {"__builtins__":{},"math":math})
            if isinstance(result, float):
                if result == int(result) and abs(result) < 1e15:
                    result = int(result)
                else:
                    result = round(result, 10)
            self._history.append(f"{self._expr} = {result}")
            self._result = str(result)
            self._expr = ""
            self._update()
        except ZeroDivisionError:
            self.result_lbl.setText("÷0 Error")
        except Exception:
            self.result_lbl.setText("Error")

    def _update(self):
        self.expr_lbl.setText(self._expr[-40:] if len(self._expr)>40 else self._expr)
        if self._result:
            disp = self._result
            if len(disp)>16: disp=f"{float(disp):.6e}"
            self.result_lbl.setText(disp)
        else:
            self.result_lbl.setText("0" if not self._expr else "")

    def keyPressEvent(self, e: QKeyEvent):
        key_map = {
            Qt.Key.Key_0:"0",Qt.Key.Key_1:"1",Qt.Key.Key_2:"2",
            Qt.Key.Key_3:"3",Qt.Key.Key_4:"4",Qt.Key.Key_5:"5",
            Qt.Key.Key_6:"6",Qt.Key.Key_7:"7",Qt.Key.Key_8:"8",
            Qt.Key.Key_9:"9",Qt.Key.Key_Period:".",
            Qt.Key.Key_Plus:"+",Qt.Key.Key_Minus:"−",
            Qt.Key.Key_Asterisk:"×",Qt.Key.Key_Slash:"÷",
            Qt.Key.Key_Return:"=",Qt.Key.Key_Enter:"=",
            Qt.Key.Key_Percent:"%",
            Qt.Key.Key_ParenLeft:"(",Qt.Key.Key_ParenRight:")",
        }
        if e.key() == Qt.Key.Key_Backspace:
            self._expr = self._expr[:-1]; self._update()
        elif e.key() == Qt.Key.Key_Escape:
            self._press("AC")
        elif e.key() in key_map:
            self._press(key_map[e.key()])
        else:
            super().keyPressEvent(e)
