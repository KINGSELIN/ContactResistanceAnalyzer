"""
Sweep Worker - Contact Resistance Measurement
Formula: Rc (mΩ) = (Vf + |Vr|) / (2 × I)
- Voltage in mV
- Current in A (user set)
- Result in mΩ
- 5 second wait between Forward and Reverse
"""

import time
import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal


class SweepWorker(QThread):

    data_point      = pyqtSignal(float, float, float, float)  # t, v_mv, direction(0=fwd,1=rev), rc
    status_msg      = pyqtSignal(str)
    sweep_done      = pyqtSignal(list)
    error_sig       = pyqtSignal(str)
    progress_sig    = pyqtSignal(int)
    countdown_sig   = pyqtSignal(int)        # countdown seconds
    # Vf_mv, |Vr|_mv, avg_mv, I_A, Rc_mohm, timestamp
    rcontact_result = pyqtSignal(float, float, float, float, float, str)

    def __init__(self, instrument, config, mode="both"):
        super().__init__()
        self.instrument         = instrument
        self.config             = config
        self.mode               = mode
        self._running           = False
        self._data              = []
        self.fwd_voltages       = []
        self.rev_voltages       = []
        self._current_direction = "forward"

    def stop(self):
        self._running = False

    def run(self):
        self._running = True
        self._data    = []
        t0 = time.time()
        try:
            if self.mode == "forward":
                self._measure(t0, "forward")
            elif self.mode == "reverse":
                self._measure(t0, "reverse")
            elif self.mode == "both":
                # Step 1: Forward
                self._measure(t0, "forward")

                if self._running:
                    # Step 2: 5 second countdown
                    self.status_msg.emit("⏳ Switch to Reverse Bias — 5 seconds...")
                    for i in range(5, 0, -1):
                        if not self._running:
                            break
                        self.countdown_sig.emit(i)
                        self.status_msg.emit(f"⏳ Switching to Reverse Bias in {i}s...")
                        time.sleep(1.0)
                    self.countdown_sig.emit(0)

                # Step 3: Reverse
                if self._running:
                    self._measure(t0, "reverse")

                # Step 4: Calculate
                if self.fwd_voltages and self.rev_voltages:
                    self._calculate()

        except Exception as e:
            self.error_sig.emit(str(e))
        self.sweep_done.emit(self._data)

    def _measure(self, t0, direction):
        samples  = self.config.get("samples",  10)
        delay    = self.config.get("delay",    0.2)
        i_a      = self.config.get("i_set_a",  1.0)

        self._current_direction = direction
        label = "Forward" if direction == "forward" else "Reverse"

        self.status_msg.emit(f"📏 {label} Voltage measuring — {samples} samples")

        # Set DMM: VOLTAGE ONLY — never switch to current!
        if not self.instrument.simulated:
            try:
                with self.instrument._lock:
                    self.instrument.inst.write("SENS:FUNC 'VOLT:DC'")
                    time.sleep(0.2)
                    self.instrument.inst.write("SENS:VOLT:DC:RANG:AUTO ON")
                    time.sleep(0.2)
                    self.instrument.inst.write("SENS:VOLT:DC:NPLC 5")
                    time.sleep(0.3)
            except Exception as e:
                self.error_sig.emit(f"DMM setup: {e}")
                return

        collected = 0
        for idx in range(samples):
            if not self._running:
                break

            if self.instrument.simulated:
                # Simulate mV values
                v_mv = (1.345 if direction == "forward" else -1.367) + np.random.gauss(0, 0.005)
            else:
                try:
                    with self.instrument._lock:
                        raw = self.instrument.inst.query("READ?").strip()
                    v_raw = float(raw)
                    if abs(v_raw) > 9.9e37:
                        self.status_msg.emit(f"⚠ Overflow {idx+1} — check probe!")
                        time.sleep(delay)
                        continue
                    # Convert V → mV
                    v_mv = v_raw * 1000.0
                except Exception as e:
                    self.status_msg.emit(f"Read error: {e}")
                    time.sleep(delay)
                    continue

            # Always use absolute value — ignore negative sign
            abs_v_mv = abs(v_mv)

            if direction == "forward":
                self.fwd_voltages.append(abs_v_mv)
                dir_code = 0.0
            else:
                self.rev_voltages.append(abs_v_mv)
                dir_code = 1.0

            collected += 1
            elapsed = time.time() - t0
            self._data.append((elapsed, v_mv, dir_code, 0.0))
            self.data_point.emit(elapsed, v_mv, dir_code, 0.0)

            offset = 0 if direction == "forward" else 50
            pct    = offset + int(collected / samples * 50)
            self.progress_sig.emit(pct)
            self.status_msg.emit(
                f"{label} {collected}/{samples}  "
                f"V = {v_mv:.4f} mV  |V| = {abs_v_mv:.4f} mV"
            )
            time.sleep(delay)

    def _calculate(self):
        """
        Vf_avg  = mean of forward readings (mV)
        Vr_avg  = mean of |reverse readings| (mV)
        Avg_V   = (Vf + |Vr|) / 2
        Rc (mΩ) = Avg_V / I(A)

        Example:
          Vf = 1.345 mV,  |Vr| = 1.367 mV
          Avg = (1.345 + 1.367) / 2 = 1.356 mV
          I  = 1A  →  Rc = 1.356 / 1 = 1.356 mΩ
          I  = 10A →  Rc = 1.356 / 10 = 0.1356 mΩ
        """
        i_a = self.config.get("i_set_a", 1.0)

        Vf_avg  = float(np.mean(self.fwd_voltages))   # mV, positive
        Vr_avg  = float(np.mean(self.rev_voltages))   # mV, |Vr|, positive

        # Average voltage
        avg_mv = (Vf_avg + Vr_avg) / 2.0

        # Contact Resistance in mΩ
        Rc_mohm = avg_mv / i_a if i_a > 0 else 0.0

        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        self.status_msg.emit(
            f"✅ Vf={Vf_avg:.4f}mV  |Vr|={Vr_avg:.4f}mV  "
            f"Avg={avg_mv:.4f}mV  I={i_a}A  Rc={Rc_mohm:.4f}mΩ"
        )
        self.rcontact_result.emit(Vf_avg, Vr_avg, avg_mv, i_a, Rc_mohm, timestamp)
