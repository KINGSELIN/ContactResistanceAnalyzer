"""
Live Reader — VOLTAGE ONLY using FETCH?
Never switches DMM function
"""

import time, random
import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal


class LiveReaderWorker(QThread):
    # Voltage is emitted in millivolts.  The GUI must not convert it again.
    live_reading = pyqtSignal(float, float, float, float)
    status_msg   = pyqtSignal(str)

    def __init__(self, instrument):
        super().__init__()
        self.instrument = instrument
        self._running   = False
        self._sim_v     = 0.0
        self._sim_dir   = 1

    def stop(self):
        self._running = False

    def run(self):
        self._running = True
        while self._running:
            try:
                if self.instrument.simulated:
                    self._sim_v += self._sim_dir * random.uniform(0.001, 0.003)
                    if self._sim_v > 0.85: self._sim_dir = -1
                    elif self._sim_v < 0.0: self._sim_dir = 1
                    v_mv = self._sim_v * 1000 + random.gauss(0, 0.1)
                    self.live_reading.emit(v_mv, 0.0, 0.0, 0.0)
                else:
                    try:
                        with self.instrument._lock:
                            raw = self.instrument.inst.query("FETCH?").strip()
                        val = float(raw)
                        if abs(val) > 9.9e37:
                            v_mv = float('inf')
                        else:
                            v_mv = val * 1000.0
                        self.live_reading.emit(v_mv, 0.0, 0.0, 0.0)
                    except Exception:
                        pass
            except Exception as e:
                self.status_msg.emit(f"Live: {e}")
            time.sleep(0.4)
