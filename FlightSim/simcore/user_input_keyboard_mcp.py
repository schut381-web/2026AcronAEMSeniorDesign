# USER INPUT FILE FOR KEYBOARD + MCP (Pico mode control panel).
# If trying to use this one, name this file user_input and rename the other one something else.
#
# Keyboard: same keys as the keyboard-only file (W/A/S/D, I/J/K/L, E/R/H sync, Y = F/D, Q = AP).
# MCP (USB): SPD knob steps the speed bug 1 kt per click, pushing it syncs the bug to the
#            present speed, and the F/D button toggles the flight director.
#            The speed bug value is sent back to the MCP display.
# Needs pyserial:  pip install pyserial


import math
import time
from threading import Lock, Thread
from pynput import keyboard
from simcore.shared_state import controls, controls_lock

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None

class UserInput:


    ROLL_MIN  = -20.0 / 57.2958     #Radians
    ROLL_MAX  =  20.0 / 57.2958     #Radians
    PITCH_MIN = -20.0 / 57.2958     #Radians
    PITCH_MAX =  20.0 / 57.2958     #Radians
    YAW_RATE_MIN = -0.24    # about 10 deg/s. Faster yaw costs this craft a lot of altitude
    YAW_RATE_MAX = 0.24     # (each J/L press is about 0.9 deg/s)
    HEAVE_MIN = 0.0
    HEAVE_MAX = 1.0

    ANGLE_STEP = 1 / 57.2958    #Radians
    RATE_STEP  = 0.02

    AIRSPEED_BUG_MIN = 0        # kt
    AIRSPEED_BUG_MAX = 999      # kt

    ALTITUDE_BUG_MIN = 0        # ft
    ALTITUDE_BUG_MAX = 5000     # ft

    MCP_PORT = None             # e.g. "COM5". None = find the Pico automatically
    MCP_USB_VID = 0x2E8A        # Raspberry Pi (Pico) USB vendor ID
    MCP_SPD_STEP = 1            # kt per knob click
    MCP_RETRY_S = 2.0           # how often to look for the MCP when it isn't connected
    MCP_RESEND_S = 1.0          # resend the display value at least this often (keeps the MCP "linked")

    def start_listener(self):
        self.listener = keyboard.Listener(on_press=self.on_press)
        self.listener.start()

        # MCP runs in its own background thread, like the keyboard listener
        self.mcp_thread = Thread(target=self.mcp_loop, daemon=True)
        self.mcp_thread.start()

    def on_press(self, key):
        try:
            self.apply_user_input(key.char)
        except AttributeError:
            pass

    def apply_user_input(self, key: str):

        with controls_lock:
            if key == 'd':
                controls["roll_cmd"] = max(controls["roll_cmd"] - self.ANGLE_STEP, self.ROLL_MIN)
            elif key == 'a':
                controls["roll_cmd"] = min(controls["roll_cmd"] + self.ANGLE_STEP, self.ROLL_MAX)
            elif key == 's':
                controls["pitch_cmd"] = min(controls["pitch_cmd"] + self.ANGLE_STEP, self.PITCH_MAX)
            elif key == 'w':
                controls["pitch_cmd"] = max(controls["pitch_cmd"] - self.ANGLE_STEP, self.PITCH_MIN)
            elif key == 'l':
                controls["yaw_rate_cmd"] = max(controls["yaw_rate_cmd"] - self.RATE_STEP, self.YAW_RATE_MIN)
            elif key == 'j':
                controls["yaw_rate_cmd"] = min(controls["yaw_rate_cmd"] + self.RATE_STEP, self.YAW_RATE_MAX)
            elif key == 'i':
                controls["heave_cmd"] = min(controls["heave_cmd"] + self.RATE_STEP, self.HEAVE_MAX)
            elif key == 'k':
                controls["heave_cmd"] = max(controls["heave_cmd"] - self.RATE_STEP, self.HEAVE_MIN)
            elif key in ('e', 'E'):
                # Sync the airspeed bug to the craft's actual airspeed (kt).
                # "actual_airspeed_kt" is published by CockpitWindow.handleUpdate().
                actual = controls.get("actual_airspeed_kt")
                if actual is not None and math.isfinite(actual):
                    controls["airspeed_bug"] = max(self.AIRSPEED_BUG_MIN,
                                                   min(self.AIRSPEED_BUG_MAX, int(round(actual))))
            elif key in ('r', 'R'):
                # Sync the altitude bug to the craft's actual altitude (ft).
                # "actual_altitude_ft" is published by CockpitWindow.handleUpdate().
                actual = controls.get("actual_altitude_ft")
                if actual is not None and math.isfinite(actual):
                    controls["altitude_bug"] = max(self.ALTITUDE_BUG_MIN,
                                                   min(self.ALTITUDE_BUG_MAX, int(round(actual))))
            elif key in ('q', 'Q'):
                # Engage / disengage the autopilot. Engaged, it flies the speed, altitude
                # and heading bugs; disengaged, the bugs are just reference marks.
                controls["ap_on"] = not controls.get("ap_on", False)
            elif key in ('y', 'Y'):
                # Toggle the flight director (F/D) cue on the PFD.
                controls["fd_on"] = not controls.get("fd_on", False)
            elif key in ('h', 'H'):
                # Sync the heading bug to the craft's actual heading (deg).
                # "actual_heading_deg" is published by CockpitWindow.handleUpdate().
                actual = controls.get("actual_heading_deg")
                if actual is not None and math.isfinite(actual):
                    controls["heading_bug"] = int(round(actual)) % 360

    # =========================
    # MCP (Pico over USB serial)
    # =========================
    def apply_mcp_input(self, line: str):
        """One message from the MCP, e.g. 'ENC SPD +2', 'BTN SPD', 'BTN FD'."""
        parts = line.split()
        if not parts:
            return

        with controls_lock:
            if parts[0] == "ENC" and len(parts) == 3 and parts[1] == "SPD":
                # Knob turned: one click = MCP_SPD_STEP kt, clockwise = faster.
                # If no speed bug is set yet, start from the present speed.
                try:
                    clicks = int(parts[2])
                except ValueError:
                    return
                current_bug = controls.get("airspeed_bug")
                if current_bug is None or not math.isfinite(current_bug):
                    actual = controls.get("actual_airspeed_kt")
                    current_bug = int(round(actual)) if actual is not None and math.isfinite(actual) else 0
                controls["airspeed_bug"] = max(self.AIRSPEED_BUG_MIN,
                                               min(self.AIRSPEED_BUG_MAX, int(current_bug) + clicks * self.MCP_SPD_STEP))
            elif parts == ["BTN", "SPD"]:
                # Knob pushed: sync the speed bug to the present speed (kt).
                actual = controls.get("actual_airspeed_kt")
                if actual is not None and math.isfinite(actual):
                    controls["airspeed_bug"] = max(self.AIRSPEED_BUG_MIN,
                                                   min(self.AIRSPEED_BUG_MAX, int(round(actual))))
            elif parts == ["BTN", "FD"]:
                # F/D button: toggle the flight director cue on the PFD.
                controls["fd_on"] = not controls.get("fd_on", False)

    def mcp_display_text(self):
        """What the SPD display should show: the bug in kt, or --- when there is no bug."""
        with controls_lock:
            bug = controls.get("airspeed_bug")
        if bug is None or not math.isfinite(bug):
            return "---"
        return str(int(round(bug)))

    def find_mcp_port(self):
        if self.MCP_PORT:
            return self.MCP_PORT
        for port in list_ports.comports():
            if port.vid == self.MCP_USB_VID:
                return port.device
        return None

    def mcp_loop(self):
        """Keeps looking for the MCP; while connected, reads its messages and updates its display."""
        if serial is None:
            print("[MCP] pyserial is not installed (pip install pyserial): keyboard only.")
            return

        status = None
        while True:
            port = self.find_mcp_port()
            if port is None:
                if status != "missing":
                    print("[MCP] Pico not found, keyboard only. Still looking...")
                    status = "missing"
                time.sleep(self.MCP_RETRY_S)
                continue

            try:
                with serial.Serial(port, 115200, timeout=0.05) as ser:
                    print(f"[MCP] Connected on {port}")
                    status = "connected"
                    ser.write(b"PING\n")
                    buffer = b""
                    last_text, last_sent = None, 0.0

                    while True:
                        # Messages from the MCP
                        buffer += ser.read(64)
                        while b"\n" in buffer:
                            raw, buffer = buffer.split(b"\n", 1)
                            line = raw.decode("ascii", "ignore").strip()
                            if line.startswith("MCP "):
                                print(f"[MCP] {line}")
                            elif line:
                                self.apply_mcp_input(line)
                        if len(buffer) > 256:       # junk with no newline (e.g. a REPL banner)
                            buffer = b""

                        # Display value back to the MCP: on change, and at least once a second
                        text = self.mcp_display_text()
                        now = time.monotonic()
                        if text != last_text or now - last_sent >= self.MCP_RESEND_S:
                            ser.write(f"DSP SPD {text}\n".encode("ascii"))
                            last_text, last_sent = text, now

            except (serial.SerialException, OSError) as e:
                if status != "lost":
                    print(f"[MCP] Lost connection on {port} ({e}). Is Thonny or another program using it? Retrying...")
                    status = "lost"
                time.sleep(self.MCP_RETRY_S)
