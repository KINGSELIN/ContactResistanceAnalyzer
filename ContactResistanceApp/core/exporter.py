"""
Exporter v5 — PERSISTENT APPEND MODE
- Never deletes existing Excel file
- Every test appends new row
- 1000+ tests supported
- Uses explicit row counter to avoid row-skip bug
"""

import os
import shutil
import threading
from datetime import datetime

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    XL_OK = True
except ImportError:
    XL_OK = False

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                    Table, TableStyle, Image as RLImage)
    from reportlab.lib.enums import TA_CENTER
    PDF_OK = True
except ImportError:
    PDF_OK = False

# ONE persistent file — never deleted, always appended
EXCEL_FILE  = "exports/ContactResistance_Results.xlsx"
_lock       = threading.Lock()


def _backup_existing_workbook():
    """Keep one recoverable copy before a save changes the results workbook."""
    if not os.path.exists(EXCEL_FILE):
        return None
    os.makedirs("exports/backups", exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = os.path.join("exports", "backups",
                          f"ContactResistance_Results_{stamp}.xlsx")
    shutil.copy2(EXCEL_FILE, backup)
    return backup


# ── Style helpers ─────────────────────────────────────────────────────────────
def _bdr():
    s = Side(border_style="thin", color="1a3a55")
    return Border(left=s, right=s, top=s, bottom=s)

def _hdr(ws, row, col, val, bg="0d2137", fg="00ccff", bold=True, size=12):
    c = ws.cell(row=row, column=col, value=val)
    c.fill      = PatternFill("solid", fgColor=bg)
    c.font      = Font(bold=bold, color=fg, size=size, name="Arial")
    c.alignment = Alignment(horizontal="center", vertical="center")
    c.border    = _bdr()
    return c

def _dat(ws, row, col, val, bg="060d15", fg="c8dff0",
         bold=False, size=11, align="center"):
    c = ws.cell(row=row, column=col, value=val)
    c.fill      = PatternFill("solid", fgColor=bg)
    c.font      = Font(bold=bold, color=fg, size=size, name="Arial")
    c.alignment = Alignment(horizontal=align, vertical="center")
    c.border    = _bdr()
    return c


# ── Counter — avoids max_row image bug ───────────────────────────────────────
def _get_next_row(wb):
    if "_counter" not in wb.sheetnames:
        ws_c = wb.create_sheet("_counter")
        ws_c.sheet_state = "hidden"
        ws_c["A1"] = 3
        return 3
    ws_c = wb["_counter"]
    val  = ws_c["A1"].value
    return int(val) if val else 3

def _set_next_row(wb, row):
    if "_counter" not in wb.sheetnames:
        ws_c = wb.create_sheet("_counter")
    else:
        ws_c = wb["_counter"]
    ws_c["A1"] = row
    ws_c.sheet_state = "hidden"


# ── Get or Create Workbook — NEVER deletes existing ──────────────────────────
def _get_workbook():
    """
    Load existing Excel file if it exists.
    Create new only if file doesn't exist yet.
    NEVER overwrites or deletes existing data.
    """
    os.makedirs("exports", exist_ok=True)

    # File exists → load and return (all existing data preserved)
    if os.path.exists(EXCEL_FILE):
        try:
            return openpyxl.load_workbook(EXCEL_FILE)
        except Exception as e:
            raise RuntimeError(
                "Existing results workbook cannot be opened. It was not changed; "
                f"repair or restore it before continuing. Details: {e}"
            ) from e

    # File doesn't exist → create fresh workbook
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Summary"

    # Title
    ws.merge_cells("A1:I1")
    t           = ws["A1"]
    t.value     = "CONTACT RESISTANCE ANALYZER — ALL MEASUREMENT RESULTS"
    t.font      = Font(bold=True, color="ffcc00", size=16, name="Arial")
    t.fill      = PatternFill("solid", fgColor="0a1020")
    t.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 34

    # Column headers
    headers = [
        ("#", 5), ("Timestamp", 22), ("Experiment ID", 14),
        ("Sample Name", 22), ("Vf (mV)", 14), ("|Vr| (mV)", 14),
        ("Avg V (mV)", 14), ("I (A)", 12), ("Rc (mΩ)", 14),
    ]
    for ci, (h, w) in enumerate(headers, 1):
        _hdr(ws, 2, ci, h)
        ws.column_dimensions[get_column_letter(ci)].width = w
    ws.row_dimensions[2].height = 28
    ws.freeze_panes = "A3"

    # Init row counter at 3
    _set_next_row(wb, 3)
    wb.save(EXCEL_FILE)
    return wb


# ── Main: Append one result ───────────────────────────────────────────────────
def append_result(summary, exp_id):
    """
    Append ONE sample result to existing Excel file.
    Never deletes previous results.
    Supports unlimited samples (1000+).
    """
    if not XL_OK:
        return None, "openpyxl not installed"

    with _lock:
        try:
            _backup_existing_workbook()
            wb       = _get_workbook()          # load existing
            ws       = wb["Summary"]
            next_row = _get_next_row(wb)        # explicit counter
            num      = next_row - 2             # sample number

            vf   = summary.get("Vf_mv",   0.0)
            vr   = summary.get("Vr_mv",   0.0)
            avg  = summary.get("avg_mv",  0.0)
            i_a  = summary.get("I_A",     1.0)
            rc   = summary.get("Rc_mohm", 0.0)
            ts   = summary.get("timestamp",
                               datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            name = summary.get("sample", "Unnamed")

            bg = "0d1e2d" if num % 2 == 0 else "060d15"

            _dat(ws, next_row, 1, num,                  bg=bg)
            _dat(ws, next_row, 2, ts,                   bg=bg)
            _dat(ws, next_row, 3, f"EXP-{exp_id:03d}", bg=bg)
            _dat(ws, next_row, 4, name,                 bg=bg, align="left")
            _dat(ws, next_row, 5, round(vf,  6),        bg=bg, fg="00ccff")
            _dat(ws, next_row, 6, round(vr,  6),        bg=bg, fg="ff8f00")
            avg_cell = _dat(ws, next_row, 7, avg,        bg=bg, fg="00e676")
            # Preserve the numeric value for calculations while Excel always shows 4 decimals.
            avg_cell.number_format = "0.0000"
            _dat(ws, next_row, 8, round(i_a, 6),        bg=bg)

            # Rc — gold highlight
            c           = ws.cell(row=next_row, column=9, value=round(rc, 6))
            c.fill      = PatternFill("solid", fgColor="1a1a00")
            c.font      = Font(bold=True, color="ffcc00", size=13, name="Arial")
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border    = _bdr()
            ws.row_dimensions[next_row].height = 22

            # Advance counter for next sample
            _set_next_row(wb, next_row + 1)

            wb.save(EXCEL_FILE)
            return EXCEL_FILE, "ok"

        except Exception as e:
            return None, str(e)


# ── Per-sample Result Sheet ───────────────────────────────────────────────────
def add_result_sheet(summary, exp_id):
    if not XL_OK:
        return
    with _lock:
        try:
            _backup_existing_workbook()
            wb   = _get_workbook()
            name = summary.get("sample", "Unnamed")
            vf   = summary.get("Vf_mv",   0.0)
            vr   = summary.get("Vr_mv",   0.0)
            avg  = summary.get("avg_mv",  0.0)
            i_a  = summary.get("I_A",     1.0)
            rc   = summary.get("Rc_mohm", 0.0)
            ts   = summary.get("timestamp",
                               datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

            sname = f"Result_{name}"[:31]
            if sname in wb.sheetnames:
                sname = f"Res_{exp_id:03d}_{name}"[:31]

            ws = wb.create_sheet(title=sname)
            ws.sheet_properties.tabColor = "ffcc00"

            ws.merge_cells("A1:C1")
            t           = ws["A1"]
            t.value     = f"CONTACT RESISTANCE RESULT — {name}"
            t.font      = Font(bold=True, color="ffcc00", size=16, name="Arial")
            t.fill      = PatternFill("solid", fgColor="0d1e2d")
            t.alignment = Alignment(horizontal="center", vertical="center")
            ws.row_dimensions[1].height = 34

            rows = [
                ("Parameter",               "Value",                   "Unit"),
                ("Experiment ID",           f"EXP-{exp_id:03d}",       ""),
                ("Sample Name",             name,                       ""),
                ("Test Date & Time",        ts,                         ""),
                ("Forward Voltage  Vf",     round(vf,  6),              "mV"),
                ("|Reverse Voltage| |Vr|",  round(vr,  6),              "mV"),
                ("Vf + |Vr|",               round(vf+vr, 6),            "mV"),
                ("Average Voltage",         round(avg, 4),              "mV"),
                ("Test Current  I",         round(i_a, 6),              "A"),
                ("Formula",                 "Rc=(Vf+|Vr|)/(2×I)",      ""),
                ("CONTACT RESISTANCE  Rc",  round(rc,  6),              "mΩ"),
            ]
            ws.column_dimensions["A"].width = 30
            ws.column_dimensions["B"].width = 24
            ws.column_dimensions["C"].width = 10

            for ri, (p, v, u) in enumerate(rows, 2):
                is_hdr    = ri == 2
                is_result = "CONTACT RESISTANCE" in str(p)
                bg2       = "0d1e2d" if ri % 2 == 0 else "060d15"
                if is_hdr:
                    _hdr(ws, ri, 1, p)
                    _hdr(ws, ri, 2, v)
                    _hdr(ws, ri, 3, u)
                elif is_result:
                    for ci, val in enumerate([p, v, u], 1):
                        c           = ws.cell(row=ri, column=ci, value=val)
                        c.fill      = PatternFill("solid", fgColor="1a1a00")
                        c.font      = Font(bold=True, color="ffcc00",
                                          size=14, name="Arial")
                        c.alignment = Alignment(horizontal="center",
                                                vertical="center")
                        c.border    = _bdr()
                else:
                    _dat(ws, ri, 1, p, bg=bg2, fg="4a8ab0", align="left")
                    _dat(ws, ri, 2, v, bg=bg2, fg="c8dff0")
                    _dat(ws, ri, 3, u, bg=bg2, fg="4a8ab0")
                    if p == "Average Voltage":
                        # Exact four-decimal presentation in the detailed worksheet.
                        ws.cell(row=ri, column=2).number_format = "0.0000"
                ws.row_dimensions[ri].height = 24

            wb.save(EXCEL_FILE)
            return True, "ok"
        except Exception as e:
            return False, str(e)


# ── Per-sample Graph Sheet ────────────────────────────────────────────────────
def add_graph_sheet(graph_path, summary, exp_id):
    if not XL_OK or not graph_path or not os.path.exists(graph_path):
        return
    with _lock:
        try:
            _backup_existing_workbook()
            from openpyxl.drawing.image import Image as XLImg
            wb   = _get_workbook()
            name = summary.get("sample", "Unnamed")
            vf   = summary.get("Vf_mv",   0.0)
            vr   = summary.get("Vr_mv",   0.0)
            rc   = summary.get("Rc_mohm", 0.0)
            ts   = summary.get("timestamp", "")

            sname = f"Graph_{name}"[:31]
            if sname in wb.sheetnames:
                sname = f"Grph_{exp_id:03d}_{name}"[:31]

            ws = wb.create_sheet(title=sname)
            ws.sheet_properties.tabColor = "00ccff"

            ws.merge_cells("A1:D1")
            t           = ws["A1"]
            t.value     = f"VOLTAGE GRAPH — {name}"
            t.font      = Font(bold=True, color="00ccff", size=14, name="Arial")
            t.fill      = PatternFill("solid", fgColor="0d1e2d")
            t.alignment = Alignment(horizontal="center", vertical="center")
            ws.row_dimensions[1].height = 28

            info = [
                ("Sample Name",     name),
                ("Test Time",       ts),
                ("Forward Voltage", f"{vf:.6f} mV"),
                ("Reverse Voltage", f"{vr:.6f} mV"),
                ("Rc",              f"{rc:.6f} mΩ"),
            ]
            for ri, (lbl, val) in enumerate(info, 2):
                _hdr(ws, ri, 1, lbl, bg="0d2137", fg="4a8ab0",
                     bold=False, size=11)
                _dat(ws, ri, 2, val, bg="0d1e2d", fg="e0e8f8", size=11)
                ws.row_dimensions[ri].height = 20

            ws.column_dimensions["A"].width = 22
            ws.column_dimensions["B"].width = 24

            img        = XLImg(graph_path)
            img.width  = 520
            img.height = 300
            ws.add_image(img, "A8")
            wb.save(EXCEL_FILE)
            return True, "ok"
        except Exception as e:
            return False, str(e)


# ── Open Excel (manual only) ──────────────────────────────────────────────────
def open_excel():
    if not os.path.exists(EXCEL_FILE):
        return False, "No results file found. Run a test first."
    try:
        import subprocess, platform
        p = os.path.abspath(EXCEL_FILE)
        if platform.system() == "Windows":
            os.startfile(p)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
        return True, p
    except Exception as e:
        return False, str(e)


# ── PDF Export ────────────────────────────────────────────────────────────────
def export_pdf(summary, graph_path, exp_id):
    if not PDF_OK:
        return None, "reportlab not installed"
    try:
        os.makedirs("reports", exist_ok=True)
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"reports/ContactR_EXP{exp_id:03d}_{ts}.pdf"
        doc  = SimpleDocTemplate(path, pagesize=A4,
                                 rightMargin=15*mm, leftMargin=15*mm,
                                 topMargin=15*mm, bottomMargin=15*mm)
        story = []
        T_s = ParagraphStyle("t", fontSize=18,
                             textColor=colors.HexColor("#00ccff"),
                             fontName="Helvetica-Bold",
                             alignment=TA_CENTER, spaceAfter=4)
        S_s = ParagraphStyle("s", fontSize=11,
                             textColor=colors.HexColor("#4a8ab0"),
                             alignment=TA_CENTER, spaceAfter=12)
        H_s = ParagraphStyle("h", fontSize=13, fontName="Helvetica-Bold",
                             textColor=colors.HexColor("#00ccff"),
                             spaceBefore=10, spaceAfter=6)

        story.append(Paragraph("Contact Resistance Analyzer", T_s))
        story.append(Paragraph(f"Keithley DMM6500 — USB | EXP-{exp_id:03d}", S_s))

        vf   = summary.get("Vf_mv",   0.0)
        vr   = summary.get("Vr_mv",   0.0)
        avg  = summary.get("avg_mv",  0.0)
        i_a  = summary.get("I_A",     1.0)
        rc   = summary.get("Rc_mohm", 0.0)
        ts_m = summary.get("timestamp", "—")
        name = summary.get("sample",  "Unnamed")

        story.append(Paragraph("Measurement Result", H_s))
        data = [
            ["Parameter",               "Value",                  "Unit"],
            ["Experiment ID",           f"EXP-{exp_id:03d}",      ""],
            ["Sample Name",             name,                      ""],
            ["Measurement Time",        ts_m,                      ""],
            ["Forward Voltage  Vf",     f"{vf:.6f}",              "mV"],
            ["|Reverse Voltage| |Vr|",  f"{vr:.6f}",              "mV"],
            ["Average Voltage",         f"{avg:.4f}",             "mV"],
            ["Test Current  I",         f"{i_a:.6f}",             "A"],
            ["Formula",                 "Rc=(Vf+|Vr|)/(2×I)",     ""],
            ["✅  Rc Contact Res.",      f"{rc:.6f}",              "mΩ"],
        ]
        t = Table(data, colWidths=[70*mm, 80*mm, 20*mm])
        t.setStyle(TableStyle([
            ("BACKGROUND",     (0,0),(-1,0),  colors.HexColor("#0d2137")),
            ("TEXTCOLOR",      (0,0),(-1,0),  colors.HexColor("#00ccff")),
            ("FONTNAME",       (0,0),(-1,0),  "Helvetica-Bold"),
            ("FONTSIZE",       (0,0),(-1,-1), 10),
            ("ALIGN",          (0,0),(-1,-1), "CENTER"),
            ("LEFTPADDING",    (0,0),(-1,-1), 8),
            ("GRID",           (0,0),(-1,-1), 0.4, colors.HexColor("#1a3a55")),
            ("ROWBACKGROUNDS", (0,1),(-1,-2),
             [colors.HexColor("#060d15"), colors.HexColor("#0d1a28")]),
            ("TEXTCOLOR",      (0,1),(-1,-2), colors.HexColor("#c0d8f0")),
            ("BACKGROUND",     (0,-1),(-1,-1), colors.HexColor("#1a1a00")),
            ("TEXTCOLOR",      (0,-1),(-1,-1), colors.HexColor("#ffcc00")),
            ("FONTNAME",       (0,-1),(-1,-1), "Helvetica-Bold"),
            ("FONTSIZE",       (0,-1),(-1,-1), 12),
        ]))
        story.append(t)

        if graph_path and os.path.exists(graph_path):
            story.append(Spacer(1, 8))
            story.append(Paragraph("Voltage Graph", H_s))
            story.append(RLImage(graph_path, width=155*mm, height=75*mm))

        story.append(Spacer(1, 12))
        story.append(Paragraph(
            f"Contact Resistance Analyzer v1.0  |  "
            f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            ParagraphStyle("ft", fontSize=8,
                           textColor=colors.HexColor("#1a3a55"),
                           alignment=TA_CENTER)
        ))
        doc.build(story)
        return path, "ok"
    except Exception as e:
        return None, str(e)
