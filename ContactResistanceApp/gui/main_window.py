"""
Contact Resistance Analyzer v28
- Light/Dark mode full fix
- Larger live display
- Bigger result cards
- Smaller graphs
- No auto Excel open
- Continuous sample append to same Excel
- View Results button
"""

import os
from datetime import datetime
import numpy as np

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QGroupBox, QComboBox,
    QDoubleSpinBox, QSpinBox, QTextEdit, QTabWidget,
    QProgressBar, QSplitter, QMessageBox, QScrollArea,
    QLineEdit, QAction, QSizePolicy
)
from PyQt5.QtCore import Qt, QTimer, pyqtSlot
from PyQt5.QtGui import QFont

import matplotlib
matplotlib.use("Qt5Agg")
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.gridspec import GridSpec

from core.instrument  import DMM6500_USB
from core.sweep       import SweepWorker
from core.live_reader import LiveReaderWorker
from core.exporter    import append_result, add_result_sheet, add_graph_sheet, export_pdf, open_excel

# ── Themes ────────────────────────────────────────────────────────────────────
DARK = {
    "bg":       "#0b0f1a",
    "panel":    "#111827",
    "card":     "#1a2236",
    "border":   "#1e2d45",
    "text":     "#e0e8f8",
    "dim":      "#7a9ab8",
    "dimmer":   "#3a5a7a",
    "cyan":     "#00c8ff",
    "green":    "#00e676",
    "red":      "#ff4a4a",
    "yellow":   "#ffc107",
    "orange":   "#ff8f00",
    "live":     "#00ffcc",
    "input_bg": "#0d1525",
    "log_bg":   "#070d18",
    "log_text": "#00e676",
    "mode":     "dark",
}
LIGHT = {
    "bg":       "#f0f4f8",
    "panel":    "#dce4ee",
    "card":     "#ffffff",
    "border":   "#aab8cc",
    "text":     "#1a2535",
    "dim":      "#2a4060",
    "dimmer":   "#4a6080",
    "cyan":     "#005599",
    "green":    "#006622",
    "red":      "#aa1100",
    "yellow":   "#886600",
    "orange":   "#aa4400",
    "live":     "#005544",
    "input_bg": "#ffffff",
    "log_bg":   "#f8fafc",
    "log_text": "#006622",
    "mode":     "light",
}


def make_style(T):
    return f"""
    QMainWindow,QWidget{{
        background:{T['bg']};color:{T['text']};
        font-family:'Segoe UI',Arial,sans-serif;font-size:14px;
    }}
    QGroupBox{{
        color:{T['cyan']};border:2px solid {T['border']};border-radius:10px;
        margin-top:16px;font-size:12px;font-weight:bold;padding:8px;
    }}
    QGroupBox::title{{
        subcontrol-origin:margin;left:14px;padding:0 6px;background:{T['bg']};
    }}
    QLabel{{color:{T['text']};}}
    QLineEdit,QDoubleSpinBox,QSpinBox,QComboBox{{
        background:{T['input_bg']};border:2px solid {T['border']};border-radius:6px;
        padding:6px 10px;color:{T['text']};font-size:14px;min-height:34px;
    }}
    QLineEdit:focus,QDoubleSpinBox:focus,QSpinBox:focus,QComboBox:focus{{
        border-color:{T['cyan']};
    }}
    QTextEdit{{
        background:{T['log_bg']};color:{T['log_text']};
        border:2px solid {T['border']};border-radius:8px;
        font-family:'Consolas',monospace;font-size:13px;padding:8px;
    }}
    QProgressBar{{
        background:{T['input_bg']};border:2px solid {T['border']};
        border-radius:5px;height:12px;
    }}
    QProgressBar::chunk{{background:{T['cyan']};border-radius:5px;}}
    QTabWidget::pane{{
        border:2px solid {T['border']};border-radius:8px;
        background:{T['panel']};top:-2px;
    }}
    QTabBar::tab{{
        background:{T['bg']};color:{T['dim']};
        padding:10px 22px;font-size:13px;
        border-radius:6px 6px 0 0;margin-right:2px;
    }}
    QTabBar::tab:selected{{
        background:{T['panel']};color:{T['cyan']};
        font-weight:bold;border-bottom:3px solid {T['cyan']};
    }}
    QScrollBar:vertical{{background:{T['bg']};width:8px;border-radius:4px;}}
    QScrollBar::handle:vertical{{background:{T['border']};border-radius:4px;min-height:20px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0;}}
    QMenuBar{{background:{T['panel']};color:{T['text']};border-bottom:1px solid {T['border']};font-size:13px;}}
    QMenuBar::item:selected{{background:{T['border']};border-radius:4px;color:{T['text']};}}
    QMenu{{background:{T['card']};color:{T['text']};border:1px solid {T['border']};font-size:13px;}}
    QMenu::item:selected{{background:{T['cyan']};color:#fff;}}
    QSplitter::handle{{background:{T['border']};}}
    """


def mkbtn(T, bg_key, h=40, fs=14, r=8):
    bg = T[bg_key]
    dark_keys = ("cyan","green","yellow","live")
    tc = "#000" if bg_key in dark_keys else "#fff"
    if T['mode'] == 'light' and bg_key in dark_keys:
        tc = "#fff"
    return f"""
    QPushButton{{
        background:{bg};color:{tc};border:none;border-radius:{r}px;
        font-size:{fs}px;font-weight:bold;padding:0 18px;min-height:{h}px;
    }}
    QPushButton:hover{{background:{bg}cc;}}
    QPushButton:pressed{{background:{bg}99;}}
    QPushButton:disabled{{background:{T['border']};color:{T['dimmer']};}}
    """


class VoltageGraph(FigureCanvas):
    def __init__(self, T):
        self.T   = T
        self.fig = Figure(figsize=(8, 2.8), facecolor=T['bg'], tight_layout=True)
        super().__init__(self.fig)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._fwd, self._rev = [], []
        self._init_axes()

    def _init_axes(self):
        T = self.T
        gs = GridSpec(1, 2, figure=self.fig, wspace=0.4)
        self.ax1 = self.fig.add_subplot(gs[0, 0])
        self.ax2 = self.fig.add_subplot(gs[0, 1])
        for ax, title in [(self.ax1, "Forward Vf (mV)"), (self.ax2, "|Reverse Vr| (mV)")]:
            ax.set_facecolor(T['panel'])
            ax.set_title(title, color=T['text'], fontsize=10, fontweight='bold', pad=6)
            ax.set_xlabel("Sample #", color=T['dim'], fontsize=8)
            ax.set_ylabel("mV", color=T['dim'], fontsize=8)
            ax.tick_params(colors=T['dim'], labelsize=7)
            ax.grid(True, color=T['border'], linewidth=0.5, linestyle='--', alpha=0.7)
            for s in ax.spines.values():
                s.set_color(T['border'])

    def add_fwd(self, v):
        self._fwd.append(abs(v))
        self._redraw()

    def add_rev(self, v):
        self._rev.append(abs(v))
        self._redraw()

    def _redraw(self):
        T = self.T
        self.ax1.cla(); self.ax2.cla()
        for ax, title in [(self.ax1, "Forward Vf (mV)"), (self.ax2, "|Reverse Vr| (mV)")]:
            ax.set_facecolor(T['panel'])
            ax.set_title(title, color=T['text'], fontsize=10, fontweight='bold', pad=6)
            ax.set_xlabel("Sample #", color=T['dim'], fontsize=8)
            ax.set_ylabel("mV", color=T['dim'], fontsize=8)
            ax.tick_params(colors=T['dim'], labelsize=7)
            ax.grid(True, color=T['border'], linewidth=0.5, linestyle='--', alpha=0.7)
            for s in ax.spines.values():
                s.set_color(T['border'])
        for ax, data, color in [
            (self.ax1, self._fwd, T['cyan']),
            (self.ax2, self._rev, T['red'])
        ]:
            if data:
                x = list(range(1, len(data)+1))
                ax.plot(x, data, color=color, linewidth=2, marker='o',
                        markersize=5, markerfacecolor=T['green'])
                avg = np.mean(data)
                ax.axhline(avg, color=T['yellow'], linewidth=1.5, linestyle='--',
                           label=f'Avg={avg:.4f}')
                ax.legend(fontsize=8, facecolor=T['card'],
                          edgecolor=T['border'], labelcolor=T['text'])
        self.draw_idle()

    def reset(self):
        self._fwd.clear(); self._rev.clear()
        self.ax1.cla(); self.ax2.cla()
        self._init_axes()
        self.draw_idle()

    def save(self, exp_id):
        os.makedirs("graphs", exist_ok=True)
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"graphs/ContactR_EXP{exp_id:03d}_{ts}.png"
        self.fig.savefig(path, dpi=150, facecolor=self.T['bg'], bbox_inches='tight')
        return path


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.T           = DARK
        self._dark       = True
        self.instrument  = DMM6500_USB()
        self.worker      = None
        self.live_worker = None
        self.fwd_data    = []
        self.rev_data    = []
        self.summary     = {}
        self.graph_path  = None
        self.exp_id      = self._load_counter()
        self._active_exp_id = None
        self._last_completed_exp_id = None
        self._mode       = "both"
        self._timer_s    = 0
        self._qtimer     = QTimer()
        self._qtimer.timeout.connect(self._tick)

        self.setWindowTitle(f"Contact Resistance Analyzer — EXP-{self.exp_id:03d}")
        self.setMinimumSize(1400, 900)
        self.setStyleSheet(make_style(self.T))
        self._build_menu()
        self._build_ui()
        self._log("✔ Contact Resistance Analyzer ready.")
        self._log("Formula: Rc(mΩ) = (Vf + |Vr|) / (2 × I)")
        self._log("All results saved to: exports/ContactResistance_Results.xlsx")

    # ── Menu ──────────────────────────────────────────────────────────────

    def _build_menu(self):
        mb = self.menuBar()
        view = mb.addMenu("🎨 View")
        self.theme_act = QAction("☀  Switch to Light Mode", self)
        self.theme_act.triggered.connect(self._toggle_theme)
        view.addAction(self.theme_act)
        fm = mb.addMenu("📁 File")
        fm.addAction("📊 View Results Excel", self._view_excel)
        fm.addAction("📄 Export PDF",         self._export_pdf)
        fm.addSeparator()
        fm.addAction("Exit", self.close)

    def _toggle_theme(self):
        self._dark = not self._dark
        self.T = DARK if self._dark else LIGHT
        self.theme_act.setText(
            "☀  Switch to Light Mode" if self._dark else "🌙  Switch to Dark Mode"
        )
        # Full UI rebuild — safe because we preserve log_edit content
        saved_log = ""
        try:
            saved_log = self.log_edit.toHtml()
        except Exception:
            pass

        self.setStyleSheet(make_style(self.T))
        self._build_ui()

        # Restore log content
        try:
            self.log_edit.setHtml(saved_log)
        except Exception:
            pass

        self._log(f"🎨 {'Dark' if self._dark else 'Light'} Mode activated.")

    # ── UI Build ──────────────────────────────────────────────────────────

    def _build_ui(self):
        T = self.T
        root = QWidget()
        root.setStyleSheet(f"background:{T['bg']};")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setSpacing(0)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._build_header())
        sp = QSplitter(Qt.Horizontal)
        sp.setHandleWidth(2)
        sp.addWidget(self._build_left())
        sp.addWidget(self._build_center())
        sp.setSizes([360, 1040])
        lay.addWidget(sp)
        lay.addWidget(self._build_statusbar())

    # ── Header ────────────────────────────────────────────────────────────

    def _build_header(self):
        T = self.T
        hdr = QFrame()
        hdr.setFixedHeight(64)
        hdr.setStyleSheet(
            f"QFrame{{background:{T['panel']};border-bottom:2px solid {T['border']};}}"
        )
        lay = QHBoxLayout(hdr)
        lay.setContentsMargins(22, 0, 22, 0)
        lay.setSpacing(10)

        icon = QLabel("⚡")
        icon.setFont(QFont("Segoe UI", 22))
        icon.setStyleSheet(f"color:{T['cyan']};")
        icon.setFixedWidth(34)
        lay.addWidget(icon)

        self.title_lbl = QLabel("Contact Resistance Analyzer")
        self.title_lbl.setFont(QFont("Segoe UI", 18, QFont.Bold))
        self.title_lbl.setStyleSheet(f"color:{T['cyan']};")
        lay.addWidget(self.title_lbl)

        sub = QLabel("  Keithley DMM6500 · USB")
        sub.setStyleSheet(f"color:{T['dimmer']};font-size:13px;")
        lay.addWidget(sub)
        lay.addStretch()

        self.live_dot = QLabel("⬤  OFFLINE")
        self.live_dot.setStyleSheet(
            f"color:{T['dimmer']};font-size:14px;font-weight:bold;"
        )
        lay.addWidget(self.live_dot)

        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setStyleSheet(f"color:{T['border']};")
        sep.setFixedHeight(30)
        lay.addWidget(sep)

        self.exp_badge = QLabel(f"EXP-{self.exp_id:03d}")
        self.exp_badge.setStyleSheet(
            f"color:{T['yellow']};background:{T['card']};"
            f"border:2px solid {T['yellow']};border-radius:6px;"
            f"padding:4px 14px;font-size:15px;font-weight:bold;"
        )
        lay.addWidget(self.exp_badge)

        self.timer_lbl = QLabel("⏱  00:00:00")
        self.timer_lbl.setStyleSheet(
            f"color:{T['dim']};font-size:14px;min-width:110px;"
        )
        lay.addWidget(self.timer_lbl)
        return hdr

    # ── Left Panel ────────────────────────────────────────────────────────

    def _build_left(self):
        T = self.T
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(360)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea{border:none;}")
        container = QWidget()
        container.setStyleSheet(f"background:{T['panel']};")
        lay = QVBoxLayout(container)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(14)
        lay.addWidget(self._usb_section())
        lay.addWidget(self._config_section())
        lay.addWidget(self._action_section())
        lay.addStretch()
        scroll.setWidget(container)
        return scroll

    def _usb_section(self):
        T = self.T
        grp = QGroupBox("  USB CONNECTION")
        lay = QVBoxLayout(grp)
        lay.setSpacing(10)

        sr = QHBoxLayout()
        self.led = QLabel("⬤")
        self.led.setFont(QFont("Segoe UI", 18))
        self.led.setStyleSheet(f"color:{T['dimmer']};min-width:28px;")
        sr.addWidget(self.led)
        self.conn_lbl = QLabel("Disconnected")
        self.conn_lbl.setStyleSheet(f"color:{T['dim']};font-size:16px;")
        sr.addWidget(self.conn_lbl)
        sr.addStretch()
        lay.addLayout(sr)

        self.dev_info = QLabel("No device connected")
        self.dev_info.setStyleSheet(f"color:{T['dimmer']};font-size:13px;")
        self.dev_info.setWordWrap(True)
        lay.addWidget(self.dev_info)

        lbl_res = QLabel("VISA Resource:")
        lbl_res.setStyleSheet(f"color:{T['dim']};")
        lay.addWidget(lbl_res)
        self.res_combo = QComboBox()
        self.res_combo.setEditable(True)
        self.res_combo.addItem("USB0::0x05E6::0x6500::04664812::INSTR")
        lay.addWidget(self.res_combo)

        btn_row = QHBoxLayout()
        self.scan_btn = QPushButton("🔍  Scan USB")
        self.scan_btn.setStyleSheet(mkbtn(T, "dim", h=40))
        self.scan_btn.clicked.connect(self._scan)
        self.conn_btn = QPushButton("  Connect")
        self.conn_btn.setStyleSheet(mkbtn(T, "green", h=40))
        self.conn_btn.clicked.connect(self._toggle_connect)
        btn_row.addWidget(self.scan_btn)
        btn_row.addWidget(self.conn_btn)
        lay.addLayout(btn_row)

        sim_btn = QPushButton("▷  Use Simulation Mode")
        sim_btn.setStyleSheet(
            f"QPushButton{{background:transparent;color:{T['yellow']};"
            f"border:2px solid {T['yellow']};border-radius:6px;"
            f"font-size:13px;padding:8px;min-height:36px;}}"
            f"QPushButton:hover{{background:{T['card']};}}"
        )
        sim_btn.clicked.connect(lambda: self._connect(simulate=True))
        lay.addWidget(sim_btn)
        return grp

    def _config_section(self):
        T = self.T
        grp = QGroupBox("  MEASUREMENT CONFIG")
        lay = QVBoxLayout(grp)
        lay.setSpacing(10)

        lbl_s = QLabel("Test Sample Name:")
        lbl_s.setStyleSheet(f"color:{T['text']};font-size:14px;")
        lay.addWidget(lbl_s)
        self.sample_name = QLineEdit()
        self.sample_name.setPlaceholderText("e.g. Sample-001, Connector-A")
        self.sample_name.setFixedHeight(40)
        lay.addWidget(self.sample_name)

        lbl_i = QLabel("Test Current  I (mA):")
        lbl_i.setStyleSheet(f"color:{T['text']};font-size:14px;")
        lay.addWidget(lbl_i)
        self.i_set_ma = QDoubleSpinBox()
        self.i_set_ma.setRange(0.1, 10000.0)
        self.i_set_ma.setValue(1000.0)
        self.i_set_ma.setSingleStep(100.0)
        self.i_set_ma.setDecimals(2)
        self.i_set_ma.setFixedHeight(46)
        self.i_set_ma.setStyleSheet(
            f"QDoubleSpinBox{{background:{T['card']};border:3px solid {T['green']};"
            f"border-radius:8px;padding:6px 12px;color:{T['green']};"
            f"font-size:22px;font-weight:bold;}}"
        )
        lay.addWidget(self.i_set_ma)

        self.i_label_a = QLabel("= 1.0000 A")
        self.i_label_a.setStyleSheet(
            f"color:{T['orange']};font-size:14px;font-weight:bold;"
        )
        self.i_label_a.setAlignment(Qt.AlignRight)
        lay.addWidget(self.i_label_a)
        self.i_set_ma.valueChanged.connect(
            lambda v: self.i_label_a.setText(f"= {v/1000:.4f} A")
        )

        note = QLabel("⚠  DMM measures Voltage only.\n    Current is externally applied.")
        note.setStyleSheet(f"color:{T['red']};font-size:12px;")
        note.setWordWrap(True)
        lay.addWidget(note)

        sr = QHBoxLayout()
        lbl_sp = QLabel("Samples per sweep:")
        lbl_sp.setStyleSheet(f"color:{T['text']};")
        sr.addWidget(lbl_sp)
        self.samples = QSpinBox()
        self.samples.setRange(1, 100)
        self.samples.setValue(5)
        self.samples.setFixedWidth(90)
        self.samples.setFixedHeight(38)
        sr.addWidget(self.samples)
        lay.addLayout(sr)

        dr = QHBoxLayout()
        lbl_d = QLabel("Delay per sample (ms):")
        lbl_d.setStyleSheet(f"color:{T['text']};")
        dr.addWidget(lbl_d)
        self.delay_ms = QSpinBox()
        self.delay_ms.setRange(50, 5000)
        self.delay_ms.setValue(200)
        self.delay_ms.setFixedWidth(90)
        self.delay_ms.setFixedHeight(38)
        dr.addWidget(self.delay_ms)
        lay.addLayout(dr)
        return grp

    def _action_section(self):
        T = self.T
        grp = QGroupBox("  MEASUREMENT CONTROL")
        lay = QVBoxLayout(grp)
        lay.setSpacing(10)

        # Mode buttons
        mr = QHBoxLayout()
        mr.setSpacing(8)
        self.mode_btns = {}
        ms = (
            f"QPushButton{{background:{T['card']};color:{T['dim']};"
            f"border:2px solid {T['border']};border-radius:8px;"
            f"font-size:14px;font-weight:bold;min-height:42px;}}"
            f"QPushButton:checked{{background:{T['cyan']};color:#fff;"
            f"border-color:{T['cyan']};}}"
        )
        for label, mode in [("▶ Fwd","forward"),("◀ Rev","reverse"),("↔ Both","both")]:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(mode == "both")
            b.setStyleSheet(ms)
            b.clicked.connect(lambda _, m=mode: self._set_mode(m))
            mr.addWidget(b)
            self.mode_btns[mode] = b
        lay.addLayout(mr)

        # Formula box
        fb = QFrame()
        fb.setStyleSheet(
            f"QFrame{{background:{T['card']};border:2px solid {T['cyan']}44;border-radius:10px;}}"
        )
        fl = QVBoxLayout(fb)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(4)
        for line, color in [
            ("Avg V = (Vf + |Vr|) / 2", T['cyan']),
            ("Rc (mΩ)  =  Avg V / I (A)", T['yellow']),
        ]:
            lb = QLabel(line)
            lb.setStyleSheet(
                f"color:{color};font-size:14px;font-weight:bold;"
            )
            lb.setAlignment(Qt.AlignCenter)
            fl.addWidget(lb)
        lay.addWidget(fb)

        # Countdown
        self.countdown_lbl = QLabel("")
        self.countdown_lbl.setFixedHeight(46)
        self.countdown_lbl.setAlignment(Qt.AlignCenter)
        self.countdown_lbl.setStyleSheet(
            f"color:{T['yellow']};font-size:18px;font-weight:bold;"
            f"background:{T['card']};border:2px solid {T['yellow']}55;border-radius:8px;"
        )
        lay.addWidget(self.countdown_lbl)

        # Start
        self.start_btn = QPushButton("▶   START MEASUREMENT")
        self.start_btn.setFixedHeight(54)
        self.start_btn.setStyleSheet(
            f"QPushButton{{background:{T['green']};color:#fff;border:none;"
            f"border-radius:10px;font-size:18px;font-weight:bold;}}"
            f"QPushButton:hover{{background:{T['green']}cc;}}"
            f"QPushButton:disabled{{background:{T['border']};color:{T['dimmer']};}}"
        )
        self.start_btn.clicked.connect(self._start)
        lay.addWidget(self.start_btn)

        # Stop + Reset
        r2 = QHBoxLayout()
        r2.setSpacing(8)
        self.stop_btn = QPushButton("⏹  STOP")
        self.stop_btn.setFixedHeight(44)
        self.stop_btn.setStyleSheet(mkbtn(T, "red", h=44, fs=16))
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        self.reset_btn = QPushButton("↺  RESET")
        self.reset_btn.setFixedHeight(44)
        self.reset_btn.setStyleSheet(mkbtn(T, "dim", h=44, fs=16))
        self.reset_btn.clicked.connect(self._reset)
        r2.addWidget(self.stop_btn)
        r2.addWidget(self.reset_btn)
        lay.addLayout(r2)

        # View Excel + PDF
        r3 = QHBoxLayout()
        r3.setSpacing(8)
        view_xl = QPushButton("📊  View Results")
        view_xl.setFixedHeight(40)
        view_xl.setStyleSheet(mkbtn(T, "cyan", h=40))
        view_xl.clicked.connect(self._view_excel)
        pdf_btn = QPushButton("📄  Export PDF")
        pdf_btn.setFixedHeight(40)
        pdf_btn.setStyleSheet(mkbtn(T, "orange", h=40))
        pdf_btn.clicked.connect(self._export_pdf)
        r3.addWidget(view_xl)
        r3.addWidget(pdf_btn)
        lay.addLayout(r3)

        # Progress
        self.pbar = QProgressBar()
        self.pbar.setValue(0)
        self.pbar.setFixedHeight(12)
        self.pbar.setTextVisible(False)
        lay.addWidget(self.pbar)
        return grp

    # ── Center Panel ──────────────────────────────────────────────────────

    def _build_center(self):
        T = self.T
        widget = QWidget()
        widget.setStyleSheet(f"background:{T['bg']};")
        lay = QVBoxLayout(widget)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)
        lay.addWidget(self._build_live_panel())
        lay.addWidget(self._build_result_panel())
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_graph_tab(),   "📈  Voltage Graph")
        self.tabs.addTab(self._build_log_tab(),     "📋  Live Log")
        self.tabs.addTab(self._build_summary_tab(), "📊  Result Summary")
        lay.addWidget(self.tabs)
        return widget

    def _build_live_panel(self):
        T = self.T
        frame = QFrame()
        frame.setFixedHeight(165)
        frame.setStyleSheet(
            f"QFrame{{background:{T['panel']};border:2px solid {T['cyan']};border-radius:12px;}}"
        )
        outer = QVBoxLayout(frame)
        outer.setContentsMargins(16, 10, 16, 10)
        outer.setSpacing(8)

        # Title row
        tr = QHBoxLayout()
        tl = QLabel("⚡   DMM6500 LIVE DISPLAY  —  Equipment Screen Value")
        tl.setStyleSheet(
            f"color:{T['cyan']};font-size:14px;font-weight:bold;"
        )
        tr.addWidget(tl)
        tr.addStretch()
        self.live_status = QLabel("⬤  OFFLINE")
        self.live_status.setStyleSheet(
            f"color:{T['dimmer']};font-size:13px;font-weight:bold;"
        )
        tr.addWidget(self.live_status)
        outer.addLayout(tr)

        # 3 big cards
        cr = QHBoxLayout()
        cr.setSpacing(10)

        def card(label, init, color):
            f = QFrame()
            f.setStyleSheet(
                f"QFrame{{background:{T['bg']};border:2px solid {color}55;border-radius:10px;}}"
            )
            cl = QVBoxLayout(f)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(4)
            lb = QLabel(label)
            lb.setStyleSheet(
                f"color:{T['dim']};font-size:12px;font-weight:bold;letter-spacing:1px;"
            )
            lb.setAlignment(Qt.AlignCenter)
            vl = QLabel(init)
            vl.setStyleSheet(
                f"color:{color};font-size:36px;font-weight:bold;"
                f"font-family:'Consolas','Courier New';"
            )
            vl.setAlignment(Qt.AlignCenter)
            cl.addWidget(lb)
            cl.addWidget(vl)
            return f, vl

        def vdiv():
            d = QFrame()
            d.setFrameShape(QFrame.VLine)
            d.setStyleSheet(f"color:{T['border']};")
            return d

        c1, self.live_V  = card("LIVE VOLTAGE (mV)", "---", T['cyan'])
        c2, self.live_Vf = card("Vf AVG (mV)",       "---", T['green'])
        c3, self.live_Vr = card("|Vr| AVG (mV)",     "---", T['red'])

        for w, sep in [(c1,True), (c2,True), (c3,False)]:
            cr.addWidget(w, stretch=1)
            if sep:
                cr.addWidget(vdiv())
        outer.addLayout(cr)
        return frame

    def _build_result_panel(self):
        """
        3 large dashboard cards — exactly like reference image:
        FORWARD VOLTAGE (blue) | REVERSE VOLTAGE (orange) | CONTACT RESISTANCE (green)
        Large bold value + unit label below
        """
        T = self.T
        frame = QFrame()
        frame.setFixedHeight(180)
        frame.setStyleSheet(f"QFrame{{background:{T['bg']};border:none;}}")
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(0, 6, 0, 6)
        lay.setSpacing(10)

        def big_card(title, unit, init_val, border_color, value_color):
            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background: #0d1525;
                    border: 2px solid {border_color};
                    border-radius: 12px;
                }}
            """)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(6)

            # Title label — top
            title_lbl = QLabel(title)
            title_lbl.setStyleSheet(
                f"color:{border_color};"
                f"font-size:15px;font-weight:bold;"
                f"letter-spacing:2px;border:none;background:transparent;"
            )
            title_lbl.setAlignment(Qt.AlignCenter)

            # Value row — value + unit side by side
            val_row = QHBoxLayout()
            val_row.setSpacing(6)
            val_row.setAlignment(Qt.AlignCenter)

            val_lbl = QLabel(init_val)
            val_lbl.setStyleSheet(
                f"color:{value_color};"
                f"font-size:52px;font-weight:bold;"
                f"font-family:'Consolas','Courier New',monospace;"
                f"border:none;background:transparent;"
            )
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

            unit_lbl = QLabel(unit)
            unit_lbl.setStyleSheet(
                f"color:{border_color};"
                f"font-size:22px;font-weight:bold;"
                f"font-family:'Segoe UI',Arial;"
                f"border:none;background:transparent;"
            )
            unit_lbl.setAlignment(Qt.AlignLeft | Qt.AlignBottom)

            val_row.addStretch()
            val_row.addWidget(val_lbl)
            val_row.addWidget(unit_lbl)
            val_row.addStretch()

            cl.addWidget(title_lbl)
            cl.addLayout(val_row)

            return card, val_lbl

        # FORWARD VOLTAGE — blue (matches reference)
        c1, self.res_Vf = big_card(
            "FORWARD  VOLTAGE", "mV", "---",
            T['cyan'], T['cyan']
        )
        # REVERSE VOLTAGE — orange (matches reference)
        c2, self.res_Vr = big_card(
            "REVERSE  VOLTAGE", "mV", "---",
            T['orange'], T['orange']
        )
        # CONTACT RESISTANCE — green (matches reference)
        c3, self.res_Rc = big_card(
            "CONTACT  RESISTANCE", "mΩ", "---",
            T['green'], T['green']
        )

        lay.addWidget(c1, stretch=1)
        lay.addWidget(c2, stretch=1)
        lay.addWidget(c3, stretch=1)

        # Keep res_N for internal tracking (hidden)
        self.res_N = QLabel("0")
        self.res_N.hide()

        return frame

    def _build_graph_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        self.canvas = VoltageGraph(self.T)
        self.canvas.setMaximumHeight(260)
        lay.addWidget(self.canvas)
        sb = QPushButton("💾  Save Graph Image")
        sb.setFixedHeight(32)
        sb.setStyleSheet(mkbtn(self.T, "dim", h=32))
        sb.clicked.connect(self._save_graph)
        lay.addWidget(sb, alignment=Qt.AlignRight)
        return tab

    def _build_log_tab(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        self.log_edit = QTextEdit()
        self.log_edit.setReadOnly(True)
        lay.addWidget(self.log_edit)
        clr = QPushButton("Clear Log")
        clr.setFixedHeight(32)
        clr.setStyleSheet(mkbtn(self.T, "dim", h=32))
        clr.clicked.connect(self.log_edit.clear)
        lay.addWidget(clr, alignment=Qt.AlignRight)
        return tab

    def _build_summary_tab(self):
        T = self.T
        tab = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none;}")
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(8)
        self._slabels = {}
        fields = [
            ("exp_id",    "Experiment ID",               False),
            ("sample",    "Test Sample Name",            False),
            ("timestamp", "Measurement Time",            False),
            ("Vf_mv",     "Forward Voltage  Vf",         False),
            ("Vr_mv",     "Reverse Voltage  |Vr|",       False),
            ("Rc_mohm",   "✅  Contact Resistance  Rc",  True),
            ("I_A",       "Test Current  I",             False),
            ("fwd_pts",   "Forward Samples",             False),
            ("rev_pts",   "Reverse Samples",             False),
            ("duration",  "Duration",                    False),
            ("excel",     "Excel Results File",          False),
            ("pdf",       "PDF Report",                  False),
        ]
        for key, label, is_result in fields:
            row = QFrame()
            row.setStyleSheet(
                f"QFrame{{background:{'#1a1a00' if is_result else T['card']};"
                f"border:1px solid {T['yellow'] if is_result else T['border']};"
                f"border-radius:8px;padding:2px;}}"
            )
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 10, 14, 10)
            fc  = T['yellow'] if is_result else T['dim']
            lfs = "16px" if is_result else "14px"
            fw  = "bold" if is_result else "normal"
            lb  = QLabel(label)
            lb.setStyleSheet(
                f"color:{fc};font-size:{lfs};font-weight:{fw};"
            )
            lb.setFixedWidth(260)
            val = QLabel("—")
            vc  = T['yellow'] if is_result else T['text']
            vfs = "18px" if is_result else "14px"
            val.setStyleSheet(
                f"color:{vc};font-size:{vfs};font-weight:{fw};"
            )
            val.setWordWrap(True)
            self._slabels[key] = val
            rl.addWidget(lb)
            rl.addWidget(val)
            rl.addStretch()
            lay.addWidget(row)
        lay.addStretch()
        scroll.setWidget(inner)
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        return tab

    def _build_statusbar(self):
        T = self.T
        bar = QFrame()
        bar.setFixedHeight(32)
        bar.setStyleSheet(
            f"QFrame{{background:{T['panel']};border-top:1px solid {T['border']};}}"
        )
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(16, 0, 16, 0)
        self.status_lbl = QLabel("Ready  —  Rc(mΩ) = (Vf + |Vr|) / (2 × I)")
        self.status_lbl.setStyleSheet(
            f"color:{T['dim']};font-size:12px;"
        )
        lay.addWidget(self.status_lbl)
        lay.addStretch()
        return bar

    def _set_status(self, msg):
        try:
            self.status_lbl.setText(msg)
        except Exception:
            pass

    # ── Connection ────────────────────────────────────────────────────────

    def _scan(self):
        self._log("🔍 Scanning USB...")
        found, _ = self.instrument.scan_usb()
        for res, idn in found:
            self._log(f"✔ {res}")
            self.res_combo.addItem(res)
        if found:
            self.res_combo.setCurrentText(found[0][0])
        else:
            self._log("No Keithley device found.")

    def _toggle_connect(self):
        if self.instrument.connected:
            self._stop_live()
            self.instrument.disconnect()
            T = self.T
            self.led.setStyleSheet(f"color:{T['dimmer']};")
            self.conn_lbl.setText("Disconnected")
            self.conn_btn.setText("  Connect")
            self.conn_btn.setStyleSheet(mkbtn(T, "green", h=40))
            self.live_dot.setText("⬤  OFFLINE")
            self.live_dot.setStyleSheet(
                f"color:{T['dimmer']};font-size:14px;font-weight:bold;"
            )
            self.live_status.setText("⬤  OFFLINE")
            self.live_status.setStyleSheet(
                f"color:{T['dimmer']};font-size:13px;font-weight:bold;"
            )
            self._log("Disconnected.")
        else:
            self._connect()

    def _connect(self, simulate=False):
        res = self.res_combo.currentText()
        ok, msg = self.instrument.connect(res, simulate=simulate)
        T = self.T
        if ok:
            color = T['orange'] if simulate else T['green']
            self.led.setStyleSheet(f"color:{color};font-size:18px;")
            self.conn_lbl.setText("Simulated ✔" if simulate else "Connected ✔")
            self.conn_btn.setText("  Disconnect")
            self.conn_btn.setStyleSheet(mkbtn(T, "red", h=40))
            self.dev_info.setText(
                self.instrument.device_info.get('model', 'DMM6500')
            )
            self._log(f"✔ {msg}")
            self._start_live()
        else:
            self.led.setStyleSheet(f"color:{T['red']};font-size:18px;")
            self._log(f"✗ {msg}")

    def _start_live(self):
        T = self.T
        self.live_worker = LiveReaderWorker(self.instrument)
        self.live_worker.live_reading.connect(self._on_live)
        self.live_worker.start()
        color = T['live']
        self.live_dot.setText("⬤  LIVE")
        self.live_dot.setStyleSheet(
            f"color:{color};font-size:14px;font-weight:bold;"
        )
        self.live_status.setText("⬤  LIVE")
        self.live_status.setStyleSheet(
            f"color:{color};font-size:13px;font-weight:bold;"
        )

    def _stop_live(self):
        if self.live_worker:
            self.live_worker.stop()
            self.live_worker.wait(1000)
            self.live_worker = None

    @pyqtSlot(float, float, float, float)
    def _on_live(self, v, _1, _2, _3):
        try:
            if v == float('inf') or abs(v) > 9e35:
                self.live_V.setText("OL")
            else:
                # LiveReaderWorker already emits millivolts.
                self.live_V.setText(f"{v:+.4f}")
        except Exception:
            pass

    # ── Sweep ─────────────────────────────────────────────────────────────

    def _set_mode(self, mode):
        self._mode = mode
        for k, b in self.mode_btns.items():
            b.setChecked(k == mode)

    def _start(self):
        if not self.instrument.connected:
            QMessageBox.warning(
                self, "Not Connected",
                "Please connect to DMM6500 or use Simulation Mode."
            )
            return

        if self.worker and self.worker.isRunning():
            self._log("⚠ A measurement is already in progress.")
            return

        if self._mode != "both":
            answer = QMessageBox.question(
                self, "Partial measurement",
                "Forward-only and reverse-only modes collect diagnostic voltage "
                "data only; they do not produce or save a contact-resistance result. "
                "Continue?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if answer != QMessageBox.Yes:
                return

        answer = QMessageBox.question(
            self, "Confirm test conditions",
            "Confirm that the external current source is set to the displayed "
            "current, probes are connected correctly, and it is safe to start.\n\n"
            "The DMM6500 measures voltage only; this application does not control "
            "or switch the current source.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if answer != QMessageBox.Yes:
            return

        self._timer_s = 0
        self._qtimer.start(1000)
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.pbar.setValue(0)
        self.fwd_data.clear()
        self.rev_data.clear()
        self.summary.clear()
        self._active_exp_id = self.exp_id

        # FETCH? polling can compete with a sweep on the same instrument.
        self._stop_live()

        i_ma  = self.i_set_ma.value()
        i_a   = i_ma / 1000.0
        name  = self.sample_name.text().strip() or "Unnamed"

        cfg = {
            "samples":  self.samples.value(),
            "delay":    self.delay_ms.value() / 1000.0,
            "i_set_a":  i_a,
        }

        self._sset("exp_id", f"EXP-{self.exp_id:03d}")
        self._sset("sample", name)
        self._sset("I_A",    f"{i_a:.4f} A  ({i_ma:.2f} mA)")

        self._log("══════════════════════════════════════")
        self._log(f"▶ EXP-{self.exp_id:03d}  |  Sample: {name}")
        self._log(f"   I = {i_ma:.2f} mA = {i_a:.4f} A")
        self._log("══════════════════════════════════════")

        self.worker = SweepWorker(self.instrument, cfg, self._mode)
        self.worker.data_point.connect(self._on_data)
        self.worker.status_msg.connect(self._set_status)
        self.worker.sweep_done.connect(self._on_done)
        self.worker.error_sig.connect(self._on_error)
        self.worker.progress_sig.connect(self.pbar.setValue)
        self.worker.countdown_sig.connect(self._on_countdown)
        self.worker.rcontact_result.connect(self._on_rcontact)
        self.worker.start()

    @pyqtSlot(float, float, float, float)
    def _on_data(self, t, v_mv, dir_code, _):
        direction = "forward" if dir_code == 0.0 else "reverse"
        abs_mv    = abs(v_mv)
        try:
            if direction == "forward":
                self.fwd_data.append((t, abs_mv, 0, 0))
                self.canvas.add_fwd(abs_mv)
                self.res_Vf.setText(f"{abs_mv:.4f}")
                self.live_Vf.setText(f"{abs_mv:.4f}")
            else:
                self.rev_data.append((t, abs_mv, 0, 0))
                self.canvas.add_rev(abs_mv)
                self.res_Vr.setText(f"{abs_mv:.4f}")
                self.live_Vr.setText(f"{abs_mv:.4f}")
            self.res_N.setText(str(len(self.fwd_data) + len(self.rev_data)))
        except Exception:
            pass

    @pyqtSlot(int)
    def _on_countdown(self, seconds):
        T = self.T
        try:
            if seconds > 0:
                self.countdown_lbl.setText(
                    f"⏳  Switch to Reverse Bias — {seconds}s"
                )
                self.countdown_lbl.setStyleSheet(
                    f"color:{T['yellow']};font-size:18px;font-weight:bold;"
                    f"background:{T['card']};border:2px solid {T['yellow']};"
                    f"border-radius:8px;"
                )
            else:
                self.countdown_lbl.setText("")
        except Exception:
            pass

    @pyqtSlot(list)
    def _on_done(self, data):
        try:
            self._qtimer.stop()
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.pbar.setValue(100)
            self.countdown_lbl.setText("")
            self._sset("fwd_pts", str(len(self.fwd_data)))
            self._sset("rev_pts", str(len(self.rev_data)))
            self._sset("duration", self._fmt(self._timer_s))
            if not self.summary:
                # Partial modes have no final-result callback to save their graph.
                self.graph_path = self.canvas.save(self._active_exp_id or self.exp_id)
                self._log("ℹ Partial sweep complete. No Rc result was calculated or exported.")
            if self.instrument.connected:
                self._start_live()
        except Exception:
            pass

    @pyqtSlot(float, float, float, float, float, str)
    def _on_rcontact(self, vf, vr, avg_mv, i_a, rc_mohm, timestamp):
        name = self.sample_name.text().strip() or "Unnamed"

        # 1. Save summary
        self.summary = {
            "sample":    name,
            "Vf_mv":     round(vf,     6),
            "Vr_mv":     round(vr,     6),
            # Keep the calculation value intact; presentation is formatted below.
            "avg_mv":    avg_mv,
            "I_A":       round(i_a,    6),
            "Rc_mohm":   round(rc_mohm,6),
            "timestamp": timestamp,
        }

        # 2. Update UI displays
        try:
            self.live_Vf.setText(f"{vf:.4f}")
            self.live_Vr.setText(f"{vr:.4f}")
            self.res_Vf.setText(f"{vf:.4f}")
            self.res_Vr.setText(f"{vr:.4f}")
            self.res_Rc.setText(f"{rc_mohm:.6f}")
            self._sset("timestamp", timestamp)
            self._sset("Vf_mv",   f"{vf:.6f} mV")
            self._sset("Vr_mv",   f"{vr:.6f} mV")
            self._sset("Rc_mohm", f"{rc_mohm:.6f} mΩ")
            self._sset("sample",  name)
        except Exception:
            pass

        # 3. Log
        self._log("══════════════════════════════════════")
        self._log(f"📐 RESULT — {name}")
        self._log(f"   Vf = {vf:.6f} mV  |  |Vr| = {vr:.6f} mV")
        self._log(f"   Avg V = {avg_mv:.4f} mV  |  I = {i_a:.6f} A")
        self._log(f"   ✅ Rc = {rc_mohm:.6f} mΩ")
        self._log("══════════════════════════════════════")

        # 4. Save graph for THIS sample
        completed_exp_id = self._active_exp_id or self.exp_id
        self.graph_path = self.canvas.save(completed_exp_id)

        # 5. APPEND to Summary sheet — NO auto open
        path, status = append_result(self.summary, completed_exp_id)
        if path:
            self._log(f"📊 Summary row saved ✅")
            self._sset("excel", os.path.abspath(path))
        else:
            self._log(f"⚠ Excel save failed: {status}")

        # 6. Add Result sheet for this sample
        try:
            ok, status = add_result_sheet(self.summary, completed_exp_id)
            self._log(f"📋 Result sheet added: Result_{name} ✅" if ok else
                      f"⚠ Result sheet failed: {status}")
        except Exception as e:
            self._log(f"⚠ Result sheet error: {e}")

        # 7. Add Graph sheet for this sample
        try:
            ok, status = add_graph_sheet(self.graph_path, self.summary, completed_exp_id)
            self._log(f"📈 Graph sheet added: Graph_{name} ✅" if ok else
                      f"⚠ Graph sheet failed: {status}")
        except Exception as e:
            self._log(f"⚠ Graph sheet error: {e}")

        # 5. PDF (silent)
        try:
            pdf_path, _ = export_pdf(self.summary, self.graph_path, completed_exp_id)
            if pdf_path:
                self._log(f"📄 PDF saved: {pdf_path}")
                self._sset("pdf", pdf_path)
        except Exception:
            pass

        # 6. Advance experiment counter
        self._save_counter()
        self._last_completed_exp_id = completed_exp_id
        self._active_exp_id = None
        self.exp_id += 1
        try:
            self.exp_badge.setText(f"EXP-{self.exp_id:03d}")
        except Exception:
            pass

        # 7. Show popup result
        QMessageBox.information(
            self, f"✅  Rc Result — EXP-{self.exp_id-1:03d}",
            f"Sample:  {name}\n"
            f"{'═' * 44}\n\n"
            f"  Forward Voltage   Vf    =  {vf:.6f} mV\n"
            f"  |Reverse Voltage| |Vr|  =  {vr:.6f} mV\n\n"
            f"  Vf + |Vr|               =  {vf+vr:.6f} mV\n"
            f"  Avg V = (Vf+|Vr|) / 2  =  {avg_mv:.4f} mV\n\n"
            f"  Test Current  I         =  {i_a:.6f} A  ({i_a*1000:.2f} mA)\n\n"
            f"{'═' * 44}\n"
            f"  Rc  =  {avg_mv:.4f} / {i_a:.6f}\n\n"
            f"  ✅  Rc  =  {rc_mohm:.6f} mΩ\n\n"
            f"  Time: {timestamp}\n"
            f"  ✅ Result saved to Excel automatically.\n"
            f"  Click '📊 View Results' to open Excel."
        )

    @pyqtSlot(str)
    def _on_error(self, msg):
        self._log(f"❌  ERROR: {msg}")
        try:
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.countdown_lbl.setText("")
        except Exception:
            pass

    def _stop(self):
        try:
            if self.worker:
                self.worker.stop()
            self._qtimer.stop()
            self.countdown_lbl.setText("")
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
        except Exception:
            pass
        self._log("⏹  Measurement stopped.")
        if self.instrument.connected and not (self.worker and self.worker.isRunning()):
            self._start_live()

    def _reset(self):
        try:
            if self.worker and self.worker.isRunning():
                self.worker.stop()
                self.worker.wait(300)
        except Exception:
            pass
        try:
            self._qtimer.stop()
        except Exception:
            pass

        self.fwd_data.clear()
        self.rev_data.clear()
        self.summary.clear()
        self.graph_path = None
        self._timer_s   = 0

        for attr, val in [
            ('live_V','---'),('live_Vf','---'),('live_Vr','---'),
            ('res_Vf','---'),('res_Vr','---'),('res_Rc','---'),('res_N','---'),
        ]:
            try:
                getattr(self, attr).setText(val)
            except Exception:
                pass

        try: self.canvas.reset()
        except Exception: pass
        try: self.pbar.setValue(0)
        except Exception: pass
        try: self.timer_lbl.setText("⏱  00:00:00")
        except Exception: pass
        try: self.countdown_lbl.setText("")
        except Exception: pass
        try: self.sample_name.clear()
        except Exception: pass
        try:
            for lbl in self._slabels.values():
                lbl.setText("—")
        except Exception: pass
        try:
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
        except Exception: pass

        self._log("↺  Reset complete. Ready for new measurement.")

    # ── Export ────────────────────────────────────────────────────────────

    def _view_excel(self):
        """Open Excel ONLY when user clicks — no auto open."""
        ok, msg = open_excel()
        if ok:
            self._log(f"📊 Excel opened: {msg}")
        else:
            QMessageBox.information(
                self, "No Results Yet",
                f"{msg}\n\nRun a measurement first."
            )

    def _export_pdf(self):
        if not self.summary:
            self._log("⚠  No results yet — run a measurement first.")
            return
        try:
            exp_id = self._last_completed_exp_id or self.exp_id
            path, _ = export_pdf(self.summary, self.graph_path, exp_id)
            if path:
                self._log(f"📄  PDF saved: {path}")
                self._sset("pdf", path)
        except Exception as e:
            self._log(f"PDF error: {e}")

    def _save_graph(self):
        try:
            p = self.canvas.save(self._last_completed_exp_id or self.exp_id)
            self._log(f"💾  Graph saved: {p}")
        except Exception:
            pass

    # ── Utils ─────────────────────────────────────────────────────────────

    def _log(self, msg):
        try:
            ts     = datetime.now().strftime("%H:%M:%S")
            dimmer = self.T["dimmer"]
            green  = self.T["log_text"]
            self.log_edit.append(
                f"<span style='color:{dimmer}'>[{ts}]</span> "
                f"<span style='color:{green}'>{msg}</span>"
            )
            sb = self.log_edit.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass

    def _sset(self, key, val):
        try:
            if key in self._slabels:
                self._slabels[key].setText(val)
        except Exception:
            pass

    def _tick(self):
        try:
            self._timer_s += 1
            self.timer_lbl.setText(f"⏱  {self._fmt(self._timer_s)}")
        except Exception:
            pass

    @staticmethod
    def _fmt(s):
        return f"{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}"

    def _load_counter(self):
        try:
            with open("experiment_counter.txt") as f:
                return int(f.read().strip())
        except Exception:
            return 1

    def _save_counter(self):
        try:
            with open("experiment_counter.txt", "w") as f:
                f.write(str(self.exp_id + 1))
        except Exception:
            pass

    def closeEvent(self, event):
        self._stop_live()
        if self.instrument.connected:
            self.instrument.disconnect()
        event.accept()
