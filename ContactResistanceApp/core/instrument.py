"""
DMM6500 USB Driver — SCPI Mode
Voltage ONLY measurement (no current switching)
"""

import time, random, threading
import numpy as np

try:
    import pyvisa
    VISA_OK = True
except ImportError:
    VISA_OK = False


class DMM6500_USB:
    def __init__(self):
        self.rm = None
        self.inst = None
        self.connected = False
        self.simulated = False
        self.device_info = {}
        self._lock = threading.Lock()

    def scan_usb(self):
        if not VISA_OK:
            return [], "pyvisa_missing"
        try:
            self.rm = pyvisa.ResourceManager()
            found = []
            for res in self.rm.list_resources():
                if "USB" in res.upper():
                    try:
                        inst = self.rm.open_resource(res)
                        inst.timeout = 5000
                        inst.write_termination = "\n"
                        inst.read_termination  = "\n"
                        inst.write("login admin")
                        time.sleep(1.5)
                        inst.write("*CLS")
                        time.sleep(0.3)
                        idn = inst.query("*IDN?").strip()
                        inst.close()
                        if "KEITHLEY" in idn.upper():
                            found.append((res, idn))
                    except Exception:
                        pass
            return found, "ok"
        except Exception as e:
            return [], str(e)

    def connect(self, resource_string=None, simulate=False):
        self.simulated = simulate
        if simulate or not VISA_OK:
            self.simulated = True
            self.connected = True
            self.device_info = {
                "model": "DMM6500 [SIMULATED]",
                "serial": "SIM-001", "firmware": "v1.7.5f",
                "resource": resource_string or "SIMULATION"
            }
            return True, "Simulation mode active"
        try:
            if self.rm is None:
                self.rm = pyvisa.ResourceManager()
            self.inst = self.rm.open_resource(resource_string)
            self.inst.timeout = 10000
            self.inst.write_termination = "\n"
            self.inst.read_termination  = "\n"

            # LOGIN — write only, no read
            self.inst.write("login admin")
            time.sleep(1.5)

            # Clear only
            self.inst.write("*CLS")
            time.sleep(0.5)

            # Get IDN
            idn = self.inst.query("*IDN?").strip()
            parts = idn.split(",")
            self.device_info = {
                "model":    parts[1].strip() if len(parts)>1 else "DMM6500",
                "serial":   parts[2].strip() if len(parts)>2 else "?",
                "firmware": parts[3].strip() if len(parts)>3 else "?",
                "resource": resource_string,
            }

            # Set VOLTAGE DC mode — stay here, never switch!
            self.inst.write("SENS:FUNC 'VOLT:DC'")
            time.sleep(0.3)
            self.inst.write("SENS:VOLT:DC:RANG:AUTO ON")
            time.sleep(0.3)
            self.inst.write("SENS:VOLT:DC:NPLC 5")
            time.sleep(0.3)

            self.connected = True
            return True, f"Connected: {idn}"
        except Exception as e:
            return False, str(e)

    def disconnect(self):
        try:
            if self.inst:
                self.inst.close()
        except Exception:
            pass
        self.inst = None
        self.connected = False
        self.simulated = False

    def read_voltage_mv(self):
        """Read voltage in millivolts — ONLY function used."""
        if self.simulated:
            return None
        try:
            with self._lock:
                raw = self.inst.query("READ?").strip()
            val = float(raw)
            if abs(val) > 9.9e37:
                return float('inf')   # Overflow
            return val * 1000.0       # V → mV
        except Exception:
            return None

    def fetch_mv(self):
        """FETCH last reading without triggering new — faster."""
        if self.simulated:
            return None
        try:
            with self._lock:
                raw = self.inst.query("FETCH?").strip()
            val = float(raw)
            if abs(val) > 9.9e37:
                return float('inf')
            return val * 1000.0
        except Exception:
            return None

    def simulate_fwd(self):
        return 650.0 + random.gauss(0, 0.3)

    def simulate_rev(self):
        return -645.0 + random.gauss(0, 0.3)
