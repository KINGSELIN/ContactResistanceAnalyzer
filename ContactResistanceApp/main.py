"""
Contact Resistance Analyzer
Keithley DMM6500 — USB
R_contact = (Vf + Vr) / (2 * I_set)  →  Result in mΩ
"""

import sys, os
from PyQt5.QtWidgets import QApplication

def main():
    for d in ["exports","graphs","reports"]:
        os.makedirs(d, exist_ok=True)
    app = QApplication(sys.argv)
    app.setApplicationName("Contact Resistance Analyzer")
    app.setStyle("Fusion")
    from gui.main_window import MainWindow
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
