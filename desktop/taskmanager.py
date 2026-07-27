#!/usr/bin/env python3
"""Task Manager – 3 tab: Applications, Controls, Startup"""
import os, sys, time, json, subprocess
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QProgressBar,
    QTabWidget, QFrame, QLineEdit, QMessageBox, QCheckBox,
    QScrollArea, QSizePolicy, QSpacerItem, QAbstractItemView
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal, QSize
from PyQt6.QtGui import QFont, QColor, QIcon, QPixmap, QPainter

try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False

STARTUP_FILE = os.path.expanduser("~/.config/mixtralr/startup_apps.json")

# ─────────────────────────────────────────────────────────────────
# Worker thread – đọc dữ liệu hệ thống nền
# ─────────────────────────────────────────────────────────────────
class DataWorker(QThread):
    data_ready = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self._running = True
        self._last_net = None
        self._last_cpu_times = None

    def run(self):
        while self._running:
            if not _HAS_PSUTIL:
                self.data_ready.emit({"no_psutil": True})
                time.sleep(2)
                continue
            try:
                cpu      = psutil.cpu_percent(interval=0.8)
                cpu_freq = psutil.cpu_freq()
                cpu_each = psutil.cpu_percent(percpu=True)
                mem      = psutil.virtual_memory()
                swap     = psutil.swap_memory()
                disk     = psutil.disk_usage("/")
                net_now  = psutil.net_io_counters()

                if self._last_net:
                    sent = max(0, (net_now.bytes_sent - self._last_net.bytes_sent) // 1024)
                    recv = max(0, (net_now.bytes_recv - self._last_net.bytes_recv) // 1024)
                else:
                    sent = recv = 0
                self._last_net = net_now

                procs = []
                for p in psutil.process_iter(
                        ["pid","name","cpu_percent","memory_info",
                         "status","username","cmdline","create_time"]):
                    try:
                        info = p.info
                        procs.append({
                            "pid":    info["pid"],
                            "name":   (info["name"] or "").strip(),
                            "cpu":    round(info["cpu_percent"] or 0.0, 1),
                            "mem":    (info["memory_info"].rss // 1024 // 1024
                                       if info["memory_info"] else 0),
                            "status": info["status"] or "",
                            "user":   (info["username"] or "").split("\\")[-1],
                            "cmd":    " ".join(info["cmdline"] or [])[:80],
                        })
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                procs.sort(key=lambda x: x["cpu"], reverse=True)

                # Window apps (các process có GUI đang chạy)
                gui_keywords = ["python3","python","electron","firefox",
                                "chromium","gedit","nautilus","xterm","xfce4",
                                "openbox","mixtralos","desktop","splash"]
                apps = [p for p in procs
                        if any(k in p["name"].lower() for k in gui_keywords)
                        or (p["cmd"] and "splash.py" in p["cmd"])
                        or (p["cmd"] and "desktop.py" in p["cmd"])]

                self.data_ready.emit({
                    "cpu": cpu, "cpu_each": cpu_each,
                    "cpu_freq": cpu_freq.current if cpu_freq else 0,
                    "mem_used":  mem.used   // 1024 // 1024,
                    "mem_total": mem.total  // 1024 // 1024,
                    "mem_pct":   mem.percent,
                    "swap_used":  swap.used  // 1024 // 1024,
                    "swap_total": swap.total // 1024 // 1024,
                    "swap_pct":   swap.percent,
                    "disk_used":  disk.used  // 1024 // 1024 // 1024,
                    "disk_total": disk.total // 1024 // 1024 // 1024,
                    "disk_pct":   disk.percent,
                    "net_sent": sent, "net_recv": recv,
                    "net_total_sent": net_now.bytes_sent // 1024 // 1024,
                    "net_total_recv": net_now.bytes_recv // 1024 // 1024,
                    "procs": procs,
                    "apps":  apps,
                })
            except Exception as ex:
                pass

    def stop(self):
        self._running = False


# ─────────────────────────────────────────────────────────────────
# Helper
# ─────────────────────────────────────────────────────────────────
def _bar(pct):
    if pct < 60:   c = "#3fb950"
    elif pct < 80: c = "#d29922"
    else:          c = "#f85149"
    return (f"QProgressBar{{background:#21262d;border:none;border-radius:4px;}}"
            f"QProgressBar::chunk{{background:{c};border-radius:4px;}}")

def _cell(val, align=Qt.AlignmentFlag.AlignCenter):
    it = QTableWidgetItem(str(val))
    it.setTextAlignment(align | Qt.AlignmentFlag.AlignVCenter)
    return it

STYLE_TABLE = """
QTableWidget{background:#0d1117;border:none;color:#e6edf3;
    gridline-color:#21262d;font-size:11px;}
QHeaderView::section{background:#161b22;color:#8b949e;border:none;
    padding:5px;border-right:1px solid #30363d;
    font-size:11px;font-weight:bold;}
QTableWidget::item:selected{background:#1e3a5f;color:#58a6ff;}
QTableWidget::item:hover{background:#1c2535;}
"""

# ─────────────────────────────────────────────────────────────────
# TAB 1 – Applications
# ─────────────────────────────────────────────────────────────────
class TabApplications(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8,8,8,8)
        lay.setSpacing(6)

        # Header
        hdr = QHBoxLayout()
        title = QLabel("🪟  Running Applications & Windows")
        title.setFont(QFont("DejaVu Sans",11,QFont.Weight.Bold))
        title.setStyleSheet("color:#58a6ff;")
        self._count_lbl = QLabel("0 apps")
        self._count_lbl.setStyleSheet("color:#8b949e;font-size:10px;")
        hdr.addWidget(title)
        hdr.addStretch()
        hdr.addWidget(self._count_lbl)
        lay.addLayout(hdr)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background:#30363d;"); lay.addWidget(sep)

        # Search
        self._search = QLineEdit()
        self._search.setPlaceholderText("🔍  Filter applications...")
        self._search.setFixedHeight(30)
        self._search.setStyleSheet(
            "background:#21262d;border:1px solid #30363d;border-radius:5px;"
            "padding:2px 8px;color:#e6edf3;")
        self._search.textChanged.connect(self._filter)
        lay.addWidget(self._search)

        # Table: ứng dụng nền + cửa sổ
        cols = ["PID","Name","Type","CPU %","RAM MB","Status","Command"]
        self._table = QTableWidget(0, len(cols))
        self._table.setHorizontalHeaderLabels(cols)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self._table.setColumnWidth(0, 60)
        self._table.setColumnWidth(2, 80)
        self._table.setColumnWidth(3, 65)
        self._table.setColumnWidth(4, 80)
        self._table.setColumnWidth(5, 90)
        self._table.setSortingEnabled(True)
        self._table.setStyleSheet(STYLE_TABLE)
        self._table.setAlternatingRowColors(True)
        lay.addWidget(self._table)

        # Buttons
        btn_row = QHBoxLayout()
        self._btn_end = QPushButton("🛑  End Task")
        self._btn_end.setFixedHeight(30)
        self._btn_end.setStyleSheet(
            "background:#4a0f0f;color:#f85149;border:1px solid #6a1f1f;"
            "border-radius:5px;padding:2px 12px;font-weight:bold;")
        self._btn_end.clicked.connect(self._end_task)

        self._btn_restart = QPushButton("🔄  Restart")
        self._btn_restart.setFixedHeight(30)
        self._btn_restart.setStyleSheet(
            "background:#1a3a1a;color:#3fb950;border:1px solid #2a5a2a;"
            "border-radius:5px;padding:2px 12px;")
        self._btn_restart.clicked.connect(self._restart_task)

        btn_row.addWidget(self._btn_end)
        btn_row.addWidget(self._btn_restart)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        self._all_data = []

    def update_data(self, procs, apps):
        self._all_data = []
        # Ứng dụng GUI trước
        for p in apps:
            p["_type"] = "GUI"
            self._all_data.append(p)
        # Tất cả process còn lại
        gui_pids = {p["pid"] for p in apps}
        for p in procs:
            if p["pid"] not in gui_pids:
                p["_type"] = "Background"
                self._all_data.append(p)
        self._filter(self._search.text())

    def _filter(self, text=""):
        flt = text.lower()
        shown = [p for p in self._all_data
                 if flt in p["name"].lower()
                 or flt in str(p["pid"])
                 or flt in p["cmd"].lower()] if flt else self._all_data
        self._populate(shown)

    def _populate(self, data):
        self._table.setSortingEnabled(False)
        self._table.setRowCount(len(data))
        for r, p in enumerate(data):
            cpu = p["cpu"]
            mem = p["mem"]

            cpu_it = _cell(f"{cpu:.1f}")
            if cpu > 50:   cpu_it.setForeground(QColor("#f85149"))
            elif cpu > 20: cpu_it.setForeground(QColor("#d29922"))
            else:          cpu_it.setForeground(QColor("#3fb950"))

            mem_it = _cell(str(mem))
            if mem > 500: mem_it.setForeground(QColor("#f85149"))

            type_it = _cell(p.get("_type",""))
            if p.get("_type") == "GUI":
                type_it.setForeground(QColor("#58a6ff"))
            else:
                type_it.setForeground(QColor("#8b949e"))

            self._table.setItem(r, 0, _cell(str(p["pid"])))
            self._table.setItem(r, 1, _cell(p["name"], Qt.AlignmentFlag.AlignLeft))
            self._table.setItem(r, 2, type_it)
            self._table.setItem(r, 3, cpu_it)
            self._table.setItem(r, 4, mem_it)
            self._table.setItem(r, 5, _cell(p["status"]))
            self._table.setItem(r, 6, _cell(p["cmd"], Qt.AlignmentFlag.AlignLeft))
            self._table.setRowHeight(r, 24)

        self._table.setSortingEnabled(True)
        self._count_lbl.setText(f"{len(data)} entries")

    def _selected_pid(self):
        row = self._table.currentRow()
        if row < 0: return None, None
        pid_it  = self._table.item(row, 0)
        name_it = self._table.item(row, 1)
        if not pid_it: return None, None
        return int(pid_it.text()), (name_it.text() if name_it else "?")

    def _end_task(self):
        pid, name = self._selected_pid()
        if pid is None:
            QMessageBox.information(self,"No Selection","Select an application first.")
            return
        r = QMessageBox.question(self,"End Task",
            f"Terminate '{name}' (PID {pid})?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r != QMessageBox.StandardButton.Yes: return
        try:
            import psutil
            psutil.Process(pid).terminate()
        except Exception as e:
            QMessageBox.critical(self,"Error",str(e))

    def _restart_task(self):
        pid, name = self._selected_pid()
        if pid is None: return
        row = self._table.currentRow()
        cmd_it = self._table.item(row, 6)
        cmd = cmd_it.text() if cmd_it else ""
        if not cmd:
            QMessageBox.warning(self,"Restart","No command found to restart.")
            return
        try:
            import psutil
            psutil.Process(pid).terminate()
            import time; time.sleep(0.5)
            subprocess.Popen(cmd.split(), start_new_session=True)
        except Exception as e:
            QMessageBox.critical(self,"Error",str(e))


# ─────────────────────────────────────────────────────────────────
# TAB 2 – Controls (Performance)
# ─────────────────────────────────────────────────────────────────
class TabControls(QWidget):
    def __init__(self):
        super().__init__()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;background:#0d1117;}")

        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(16,16,16,16)
        lay.setSpacing(14)

        # ── CPU ──────────────────────────────────────────────────
        lay.addWidget(self._section("🖥  CPU"))
        cpu_grid = QHBoxLayout()
        self._cpu_bar = self._mkbar()
        self._cpu_lbl = self._mklbl("—")
        self._cpu_freq_lbl = self._mklbl("—")
        cpu_grid.addWidget(QLabel("Usage"))
        cpu_grid.addWidget(self._cpu_bar,1)
        cpu_grid.addWidget(self._cpu_lbl)
        lay.addLayout(cpu_grid)

        freq_row = QHBoxLayout()
        freq_row.addWidget(QLabel("Frequency"))
        freq_row.addStretch()
        freq_row.addWidget(self._cpu_freq_lbl)
        lay.addLayout(freq_row)

        # Per-core bars
        self._core_bars = []
        self._core_row_widget = QWidget()
        core_lay = QHBoxLayout(self._core_row_widget)
        core_lay.setSpacing(4)
        for i in range(min(psutil.cpu_count() if _HAS_PSUTIL else 4, 16)):
            col = QVBoxLayout()
            bar = QProgressBar()
            bar.setRange(0,100); bar.setTextVisible(False)
            bar.setOrientation(Qt.Orientation.Vertical)
            bar.setFixedSize(22,60)
            bar.setStyleSheet(_bar(0))
            lbl = QLabel(f"C{i}"); lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setFont(QFont("DejaVu Sans",7))
            lbl.setStyleSheet("color:#8b949e;")
            col.addWidget(bar); col.addWidget(lbl)
            core_lay.addLayout(col)
            self._core_bars.append(bar)
        core_lay.addStretch()
        lay.addWidget(self._core_row_widget)

        lay.addWidget(self._sep())

        # ── Memory ───────────────────────────────────────────────
        lay.addWidget(self._section("🧠  Memory (RAM)"))
        mem_grid = QHBoxLayout()
        self._mem_bar  = self._mkbar()
        self._mem_lbl  = self._mklbl("—")
        mem_grid.addWidget(QLabel("Usage"))
        mem_grid.addWidget(self._mem_bar,1)
        mem_grid.addWidget(self._mem_lbl)
        lay.addLayout(mem_grid)

        swap_grid = QHBoxLayout()
        self._swap_bar = self._mkbar()
        self._swap_lbl = self._mklbl("—")
        swap_grid.addWidget(QLabel("Swap"))
        swap_grid.addWidget(self._swap_bar,1)
        swap_grid.addWidget(self._swap_lbl)
        lay.addLayout(swap_grid)

        lay.addWidget(self._sep())

        # ── Disk ─────────────────────────────────────────────────
        lay.addWidget(self._section("💾  Disk"))
        disk_grid = QHBoxLayout()
        self._disk_bar = self._mkbar()
        self._disk_lbl = self._mklbl("—")
        disk_grid.addWidget(QLabel("Usage"))
        disk_grid.addWidget(self._disk_bar,1)
        disk_grid.addWidget(self._disk_lbl)
        lay.addLayout(disk_grid)

        lay.addWidget(self._sep())

        # ── Network ──────────────────────────────────────────────
        lay.addWidget(self._section("🌐  Network"))
        self._net_up   = self._mklbl("—")
        self._net_down = self._mklbl("—")
        self._net_tot  = self._mklbl("—")
        for label, attr in [("↑ Upload/s", self._net_up),
                            ("↓ Download/s", self._net_down),
                            ("Total sent/recv", self._net_tot)]:
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            row.addStretch()
            row.addWidget(attr)
            lay.addLayout(row)

        lay.addWidget(self._sep())

        # ── System Info ──────────────────────────────────────────
        lay.addWidget(self._section("ℹ  System Info"))
        self._sys_lbl = QLabel("Loading...")
        self._sys_lbl.setFont(QFont("Monospace",9))
        self._sys_lbl.setStyleSheet("color:#8b949e;")
        self._sys_lbl.setWordWrap(True)
        lay.addWidget(self._sys_lbl)
        self._load_sysinfo()

        lay.addStretch()

        # Style labels
        for lbl in self.findChildren(QLabel):
            if lbl.objectName() != "section":
                lbl.setStyleSheet(lbl.styleSheet() or
                                  "color:#c9d1d9;font-size:11px;")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def _section(self, text):
        lbl = QLabel(text)
        lbl.setObjectName("section")
        lbl.setFont(QFont("DejaVu Sans",10,QFont.Weight.Bold))
        lbl.setStyleSheet("color:#58a6ff;margin-top:4px;")
        return lbl

    def _sep(self):
        f = QFrame(); f.setFrameShape(QFrame.Shape.HLine)
        f.setStyleSheet("background:#30363d;"); return f

    def _mkbar(self):
        bar = QProgressBar()
        bar.setRange(0,100); bar.setTextVisible(False)
        bar.setFixedHeight(14); bar.setStyleSheet(_bar(0))
        return bar

    def _mklbl(self, text):
        lbl = QLabel(text)
        lbl.setFixedWidth(130)
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
        lbl.setFont(QFont("Monospace",10))
        lbl.setStyleSheet("color:#e6edf3;")
        return lbl

    def _load_sysinfo(self):
        if not _HAS_PSUTIL: return
        try:
            boot = time.strftime("%Y-%m-%d %H:%M",
                                 time.localtime(psutil.boot_time()))
            cpus = psutil.cpu_count(logical=True)
            phys = psutil.cpu_count(logical=False)
            freq = psutil.cpu_freq()
            freq_str = f"{freq.max:.0f} MHz max" if freq else "—"
            uname = os.uname()
            self._sys_lbl.setText(
                f"OS: {uname.sysname} {uname.release}  |  "
                f"Host: {uname.nodename}\n"
                f"CPU: {phys} physical / {cpus} logical  |  {freq_str}\n"
                f"Boot: {boot}  |  "
                f"PID: {os.getpid()}"
            )
        except Exception:
            pass

    def update_data(self, d):
        if d.get("no_psutil"): return

        cpu = d["cpu"]
        self._cpu_bar.setValue(int(cpu))
        self._cpu_bar.setStyleSheet(_bar(cpu))
        self._cpu_lbl.setText(f"{cpu:.1f}%")
        self._cpu_freq_lbl.setText(f"{d['cpu_freq']:.0f} MHz")

        for i, bar in enumerate(self._core_bars):
            pct = d["cpu_each"][i] if i < len(d["cpu_each"]) else 0
            bar.setValue(int(pct))
            bar.setStyleSheet(_bar(pct))

        mp = d["mem_pct"]
        self._mem_bar.setValue(int(mp))
        self._mem_bar.setStyleSheet(_bar(mp))
        self._mem_lbl.setText(f"{d['mem_used']:,} / {d['mem_total']:,} MB")

        sp = d["swap_pct"]
        self._swap_bar.setValue(int(sp))
        self._swap_bar.setStyleSheet(_bar(sp))
        self._swap_lbl.setText(f"{d['swap_used']:,} / {d['swap_total']:,} MB")

        dp = d["disk_pct"]
        self._disk_bar.setValue(int(dp))
        self._disk_bar.setStyleSheet(_bar(dp))
        self._disk_lbl.setText(f"{d['disk_used']} / {d['disk_total']} GB")

        self._net_up.setText(f"{d['net_sent']:,} KB/s")
        self._net_down.setText(f"{d['net_recv']:,} KB/s")
        self._net_tot.setText(
            f"↑{d['net_total_sent']:,} MB  ↓{d['net_total_recv']:,} MB")


# ─────────────────────────────────────────────────────────────────
# TAB 3 – Startup / Tuning
# ─────────────────────────────────────────────────────────────────
class TabStartup(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12,12,12,12)
        lay.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        title = QLabel("🚀  Startup Applications & Tuning")
        title.setFont(QFont("DejaVu Sans",11,QFont.Weight.Bold))
        title.setStyleSheet("color:#58a6ff;")
        hdr.addWidget(title); hdr.addStretch()
        lay.addLayout(hdr)

        info = QLabel("Apps checked here will auto-start when MixtralOS boots.")
        info.setStyleSheet("color:#8b949e;font-size:10px;")
        lay.addWidget(info)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background:#30363d;"); lay.addWidget(sep)

        # Built-in app list
        self._apps = [
            {"name":"🌐  Browser",      "cmd":"python3 /usr/share/mixtralr/desktop/browser.py",    "key":"browser"},
            {"name":"🖥  Terminal",      "cmd":"python3 /usr/share/mixtralr/desktop/terminal.py",   "key":"terminal"},
            {"name":"📁  File Explorer", "cmd":"python3 /usr/share/mixtralr/desktop/explorer.py",   "key":"explorer"},
            {"name":"📝  Text Editor",   "cmd":"python3 /usr/share/mixtralr/desktop/texteditor.py", "key":"texteditor"},
            {"name":"🧮  Calculator",    "cmd":"python3 /usr/share/mixtralr/desktop/calculator.py", "key":"calculator"},
            {"name":"🖼  Image Viewer",  "cmd":"python3 /usr/share/mixtralr/desktop/imageviewer.py","key":"imageviewer"},
            {"name":"⚙  Settings",      "cmd":"python3 /usr/share/mixtralr/desktop/settings.py",   "key":"settings"},
            {"name":"📊  Task Manager",  "cmd":"python3 /usr/share/mixtralr/desktop/taskmanager.py","key":"taskmanager"},
        ]

        self._startup_cfg = self._load_cfg()
        self._checks = {}

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;background:transparent;}")
        inner = QWidget()
        inner_lay = QVBoxLayout(inner)
        inner_lay.setSpacing(4)

        for app in self._apps:
            row = QWidget()
            row.setFixedHeight(46)
            row.setStyleSheet(
                "background:#161b22;border:1px solid #30363d;border-radius:6px;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12,0,12,0)

            name_lbl = QLabel(app["name"])
            name_lbl.setFont(QFont("DejaVu Sans",10,QFont.Weight.Bold))
            name_lbl.setStyleSheet("color:#e6edf3;background:transparent;border:none;")

            cmd_lbl = QLabel(app["cmd"])
            cmd_lbl.setFont(QFont("Monospace",8))
            cmd_lbl.setStyleSheet("color:#8b949e;background:transparent;border:none;")

            chk = QCheckBox("Start with OS")
            chk.setStyleSheet("color:#c9d1d9;background:transparent;border:none;")
            chk.setChecked(self._startup_cfg.get(app["key"], False))
            chk.stateChanged.connect(
                lambda state, k=app["key"]: self._toggle(k, bool(state)))

            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(name_lbl)
            col.addWidget(cmd_lbl)

            rl.addLayout(col, 1)
            rl.addWidget(chk)
            inner_lay.addWidget(row)
            self._checks[app["key"]] = chk

        inner_lay.addStretch()
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        # Custom command add
        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet("background:#30363d;"); lay.addWidget(sep2)

        add_title = QLabel("➕  Add Custom Startup Command")
        add_title.setFont(QFont("DejaVu Sans",10,QFont.Weight.Bold))
        add_title.setStyleSheet("color:#58a6ff;")
        lay.addWidget(add_title)

        cmd_row = QHBoxLayout()
        self._custom_input = QLineEdit()
        self._custom_input.setPlaceholderText("e.g.  /usr/bin/nm-applet")
        self._custom_input.setFixedHeight(32)
        self._custom_input.setStyleSheet(
            "background:#21262d;border:1px solid #30363d;border-radius:5px;"
            "padding:2px 8px;color:#e6edf3;")
        btn_add = QPushButton("Add")
        btn_add.setFixedHeight(32)
        btn_add.setStyleSheet(
            "background:#1a4a9f;color:#fff;border:none;"
            "border-radius:5px;padding:2px 14px;font-weight:bold;")
        btn_add.clicked.connect(self._add_custom)
        cmd_row.addWidget(self._custom_input,1)
        cmd_row.addWidget(btn_add)
        lay.addLayout(cmd_row)

        # Reset / apply buttons
        btn_row = QHBoxLayout()
        btn_reset = QPushButton("🔄  Reset All")
        btn_reset.setFixedHeight(30)
        btn_reset.setStyleSheet(
            "background:#3a1a1a;color:#f85149;border:1px solid #6a1f1f;"
            "border-radius:5px;padding:2px 12px;")
        btn_reset.clicked.connect(self._reset_all)

        btn_apply = QPushButton("✅  Apply & Save")
        btn_apply.setFixedHeight(30)
        btn_apply.setStyleSheet(
            "background:#1a4a1f;color:#3fb950;border:1px solid #2a6a2f;"
            "border-radius:5px;padding:2px 12px;font-weight:bold;")
        btn_apply.clicked.connect(self._save_cfg)

        btn_row.addWidget(btn_reset)
        btn_row.addStretch()
        btn_row.addWidget(btn_apply)
        lay.addLayout(btn_row)

    def _load_cfg(self):
        try:
            if os.path.exists(STARTUP_FILE):
                with open(STARTUP_FILE) as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _save_cfg(self):
        try:
            os.makedirs(os.path.dirname(STARTUP_FILE), exist_ok=True)
            with open(STARTUP_FILE,"w") as f:
                json.dump(self._startup_cfg, f, indent=2)
            QMessageBox.information(self,"Saved",
                "Startup configuration saved.\nChanges take effect on next boot.")
        except Exception as e:
            QMessageBox.critical(self,"Error",str(e))

    def _toggle(self, key, enabled):
        self._startup_cfg[key] = enabled

    def _reset_all(self):
        for key, chk in self._checks.items():
            chk.setChecked(False)
            self._startup_cfg[key] = False

    def _add_custom(self):
        cmd = self._custom_input.text().strip()
        if not cmd: return
        key = f"custom_{len(self._startup_cfg)}"
        self._startup_cfg[key] = cmd
        self._custom_input.clear()
        QMessageBox.information(self,"Added",
            f"Added: {cmd}\nClick 'Apply & Save' to confirm.")


# ─────────────────────────────────────────────────────────────────
# Main Task Manager Window
# ─────────────────────────────────────────────────────────────────
class MixtralrTaskManager(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("📊  Task Manager")
        self.setMinimumSize(820, 580)

        root = QVBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(0)

        # Quick stats bar top
        stats = QWidget(); stats.setFixedHeight(36)
        stats.setStyleSheet("background:#161b22;border-bottom:1px solid #30363d;")
        sl = QHBoxLayout(stats)
        sl.setContentsMargins(14,0,14,0); sl.setSpacing(20)
        self._qs_cpu  = self._stat_lbl("CPU  —")
        self._qs_mem  = self._stat_lbl("RAM  —")
        self._qs_disk = self._stat_lbl("Disk  —")
        self._qs_net  = self._stat_lbl("Net  —")
        for w in [self._qs_cpu,self._qs_mem,self._qs_disk,self._qs_net]:
            sl.addWidget(w)
        sl.addStretch()
        root.addWidget(stats)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane{border:none;}
            QTabBar::tab{background:#161b22;color:#8b949e;
                padding:8px 20px;border:1px solid #30363d;
                border-bottom:none;border-radius:4px 4px 0 0;}
            QTabBar::tab:selected{background:#21262d;color:#58a6ff;
                border-bottom:2px solid #58a6ff;}
            QTabBar::tab:hover{color:#e6edf3;}
        """)

        self.tab_apps    = TabApplications()
        self.tab_ctrl    = TabControls()
        self.tab_startup = TabStartup()

        self.tabs.addTab(self.tab_apps,    "🪟  Applications")
        self.tabs.addTab(self.tab_ctrl,    "📈  Controls")
        self.tabs.addTab(self.tab_startup, "🚀  Startup")

        root.addWidget(self.tabs)

        # Worker
        self._worker = DataWorker()
        self._worker.data_ready.connect(self._on_data)
        self._worker.start()

    def _stat_lbl(self, text):
        lbl = QLabel(text)
        lbl.setFont(QFont("Monospace",9))
        lbl.setStyleSheet("color:#8b949e;background:transparent;")
        return lbl

    def _on_data(self, d):
        if d.get("no_psutil"): return
        # Quick stats
        self._qs_cpu.setText(f"CPU  {d['cpu']:.1f}%")
        self._qs_mem.setText(f"RAM  {d['mem_pct']:.1f}%")
        self._qs_disk.setText(f"Disk  {d['disk_pct']:.1f}%")
        self._qs_net.setText(f"↑{d['net_sent']} ↓{d['net_recv']} KB/s")

        # Tab updates
        self.tab_apps.update_data(d["procs"], d["apps"])
        self.tab_ctrl.update_data(d)

    def closeEvent(self, e):
        self._worker.stop()
        self._worker.wait(1000)
        super().closeEvent(e)
