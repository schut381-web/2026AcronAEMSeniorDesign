# USER INPUT FILE FOR JOYSTICK + THRUST LEVER + MCP (Arduino Mega 2560 mode control panel).
# If trying to use this one, name this file user_input and rename the other one something else.
#
# Joystick:     roll, pitch and yaw (twist).          Thrust lever: heave.
# MCP (USB):    SPD / HDG / ALT knobs set the bugs (1 kt / 1 deg / 100 ft per click, clockwise = up),
#               pushing a knob syncs its bug to the present value, the F/D button toggles the
#               flight director. The bug values are sent back to the MCP displays.
# Joystick A button: autopilot engage/disengage.  Throttle mode switch M2: synthetic vision on.
# Keyboard:     Q = autopilot engage/disengage, T = synthetic vision on/off,
#               Y = F/D, E / H / R = sync SPD / HDG / ALT (backups for the MCP buttons).
# While the autopilot is engaged it flies all four axes, so the joystick and lever are ignored;
# when it disengages, the joystick and lever take over from wherever they are.
# Needs pygame and pyserial:  pip install pygame pyserial


import math
import time
from threading import Lock, Thread
import pygame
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
    YAW_RATE_MAX = 0.24
    HEAVE_MIN = 0.0
    HEAVE_MAX = 1.0

    # Joystick / thrust lever setup (same layout as the team's controller file)
    # Devices are picked by name first (Saitek X-56: "...Rhino Throttle" / "...Rhino Stick"),
    # so the USB plug order doesn't matter. The numbers are only used if no name matches.
    THROTTLE_NAME = "throttle"  # part of the thrust lever's name (case ignored)
    STICK_NAME = "stick"        # part of the joystick's name
    THROTTLE_INDEX = 1      # fallback: pygame device number of the thrust lever
    STICK_INDEX = 0         # fallback: pygame device number of the joystick
    ROLL_AXIS = 0
    PITCH_AXIS = 1
    YAW_AXIS = 4            # stick twist
    INVERT_ROLL = False     # set True if an axis moves the wrong way
    INVERT_PITCH = False
    INVERT_YAW = False
    THROTTLE_AXIS = None    # thrust lever axis number; None = axis 1 (or 0 if it only has one axis)
    INVERT_THROTTLE = False # set True if pushing the lever forward gives LESS heave
    DEADZONE = 0.05         # ignore stick movement smaller than this (stops drift around centre)

    # Buttons (pygame numbers = Windows button number - 1; check them with joy_test.py)
    AP_BUTTON = 1           # joystick "A" button (Windows button 2): autopilot engage/disengage
    SVT_BUTTON = 34         # throttle mode switch M2 (Windows button 35): synthetic vision on while in M2

    AIRSPEED_BUG_MIN = 0        # kt
    AIRSPEED_BUG_MAX = 999      # kt   (3-digit SPD display)

    ALTITUDE_BUG_MIN = 0        # ft
    ALTITUDE_BUG_MAX = 5000     # ft   (top of the PFD altitude tape; the display can show 5 digits)

    MCP_PORT = None             # e.g. "COM5". None = find the MCP automatically
    # USB vendor IDs the MCP can show up as: Arduino (0x2341, 0x2A03), the CH340 chip on
    # Elegoo boards (0x1A86), FTDI (0x0403) and Raspberry Pi Pico (0x2E8A).
    # If another board with one of these chips is plugged in, set MCP_PORT instead.
    MCP_USB_VIDS = (0x2341, 0x2A03, 0x1A86, 0x0403, 0x2E8A)
    MCP_SPD_STEP = 1            # kt per knob click
    MCP_HDG_STEP = 1            # deg per knob click
    MCP_ALT_STEP = 100          # ft per knob click
    MCP_RETRY_S = 2.0           # how often to look for the MCP when it isn't connected
    MCP_RESEND_S = 1.0          # resend the display values at least this often (keeps the MCP "linked")

    def start_listener(self):
        # Keyboard: only the extra keys (Q, Y, E, H, R); the flight controls are on the joystick
        self.listener = keyboard.Listener(on_press=self.on_press)
        self.listener.start()

        # Joystick + thrust lever polling in its own background thread
        self.thread = Thread(target=self.controller_loop, daemon=True)
        self.thread.start()

        # MCP in its own background thread
        self.mcp_thread = Thread(target=self.mcp_loop, daemon=True)
        self.mcp_thread.start()

    # =========================
    # KEYBOARD (extra keys only)
    # =========================
    def on_press(self, key):
        try:
            self.apply_user_input(key.char)
        except AttributeError:
            pass

    def apply_user_input(self, key: str):

        with controls_lock:
            if key in ('q', 'Q'):
                # Engage / disengage the autopilot. Engaged, it flies the speed, altitude
                # and heading bugs; disengaged, the bugs are just reference marks.
                controls["ap_on"] = not controls.get("ap_on", False)
            elif key in ('y', 'Y'):
                # Toggle the flight director (F/D) cue on the PFD.
                controls["fd_on"] = not controls.get("fd_on", False)
            elif key in ('e', 'E'):
                self.sync_bug("SPD")
            elif key in ('h', 'H'):
                self.sync_bug("HDG")
            elif key in ('r', 'R'):
                self.sync_bug("ALT")

    # =========================
    # BUGS (shared by the MCP and the keyboard; call with controls_lock held)
    # =========================
    def sync_bug(self, knob):
        """Set a bug to the craft's present value. "actual_*" is published by CockpitWindow.handleUpdate()."""
        if knob == "SPD":
            actual = controls.get("actual_airspeed_kt")
            if actual is not None and math.isfinite(actual):
                controls["airspeed_bug"] = max(self.AIRSPEED_BUG_MIN,
                                               min(self.AIRSPEED_BUG_MAX, int(round(actual))))
        elif knob == "HDG":
            actual = controls.get("actual_heading_deg")
            if actual is not None and math.isfinite(actual):
                controls["heading_bug"] = int(round(actual)) % 360
        elif knob == "ALT":
            actual = controls.get("actual_altitude_ft")
            if actual is not None and math.isfinite(actual):
                controls["altitude_bug"] = max(self.ALTITUDE_BUG_MIN,
                                               min(self.ALTITUDE_BUG_MAX, int(round(actual))))

    def step_bug(self, knob, clicks):
        """Knob turned `clicks` clicks (clockwise = positive)."""
        key, actual_key = {"SPD": ("airspeed_bug", "actual_airspeed_kt"),
                           "HDG": ("heading_bug", "actual_heading_deg"),
                           "ALT": ("altitude_bug", "actual_altitude_ft")}[knob]
        current = controls.get(key)
        if current is None or not math.isfinite(current):
            # Bug not set yet (sim just started): start from the present value
            actual = controls.get(actual_key)
            current = int(round(actual)) if actual is not None and math.isfinite(actual) else 0
        current = int(current)

        if knob == "SPD":
            controls[key] = max(self.AIRSPEED_BUG_MIN,
                                min(self.AIRSPEED_BUG_MAX, current + clicks * self.MCP_SPD_STEP))
        elif knob == "HDG":
            controls[key] = (current + clicks * self.MCP_HDG_STEP) % 360      # 359 -> 000 and back
        elif knob == "ALT":
            controls[key] = max(self.ALTITUDE_BUG_MIN,
                                min(self.ALTITUDE_BUG_MAX, current + clicks * self.MCP_ALT_STEP))

    # =========================
    # JOYSTICK + THRUST LEVER (pygame)
    # =========================
    def _axis(self, device, axis, invert):
        if device is None or axis >= device.get_numaxes():
            return 0.0
        v = device.get_axis(axis)
        if abs(v) < self.DEADZONE:
            v = 0.0
        return -v if invert else v

    def _button(self, device, button):
        if device is None or button >= device.get_numbuttons():
            return False
        return bool(device.get_button(button))

    def controller_loop(self):
        """Continuous polling loop for the joystick and thrust lever."""
        pygame.init()
        pygame.joystick.init()
        clock = pygame.time.Clock()

        self.throttle = self.stick = None
        self._last_ap_btn = False
        self._last_svt_btn = None       # unknown until the first read
        status = None
        while True:
            # (Re)connect: keeps looking if the devices aren't plugged in yet
            if self.throttle is None and self.stick is None:
                pygame.joystick.quit()
                pygame.joystick.init()
                count = pygame.joystick.get_count()
                if count == 0:
                    if status != "missing":
                        print("[JOY] No joystick or thrust lever found. Still looking...")
                        status = "missing"
                    time.sleep(2.0)
                    continue
                devices = [pygame.joystick.Joystick(i) for i in range(count)]
                for d in devices:
                    d.init()
                    print(f"[JOY] Found #{d.get_instance_id()}: {d.get_name()} ({d.get_numaxes()} axes)")
                def by_name(part, index):
                    for d in devices:
                        if part.lower() in d.get_name().lower():
                            return d
                    return devices[index] if count > index else None
                self.throttle = by_name(self.THROTTLE_NAME, self.THROTTLE_INDEX)
                self.stick = by_name(self.STICK_NAME, self.STICK_INDEX)
                if self.throttle is self.stick:
                    self.throttle = None
                print(f"[JOY] Stick: {self.stick.get_name() if self.stick else 'none'}   "
                      f"Thrust lever: {self.throttle.get_name() if self.throttle else 'none'}")
                status = "connected"

            pygame.event.pump()

            # Buttons: act when they change, not while they are held
            ap_btn = self._button(self.stick, self.AP_BUTTON)
            svt_btn = self._button(self.throttle, self.SVT_BUTTON)
            with controls_lock:
                if ap_btn and not self._last_ap_btn:
                    # A button: engage / disengage the autopilot (same as Q)
                    controls["ap_on"] = not controls.get("ap_on", False)
                if svt_btn != self._last_svt_btn and self.throttle is not None:
                    # Mode switch: synthetic vision on in M2, off in M1 / S1 (also sets it at start-up).
                    # T still toggles it in between.
                    controls["svt_on"] = svt_btn
            self._last_ap_btn = ap_btn
            self._last_svt_btn = svt_btn

            with controls_lock:
                # While the autopilot is engaged it owns every axis: don't fight it.
                if not controls.get("ap_on", False):

                    # =========================
                    # ROLL & PITCH
                    # =========================
                    if self.stick:
                        roll = self._axis(self.stick, self.ROLL_AXIS, self.INVERT_ROLL)
                        pitch = self._axis(self.stick, self.PITCH_AXIS, self.INVERT_PITCH)

                        controls["roll_cmd"] = max(min(roll * self.ROLL_MAX, self.ROLL_MAX), self.ROLL_MIN)
                        controls["pitch_cmd"] = max(min(pitch * self.PITCH_MAX, self.PITCH_MAX), self.PITCH_MIN)

                        # =========================
                        # YAW
                        # =========================
                        rudder = self._axis(self.stick, self.YAW_AXIS, self.INVERT_YAW)
                        controls["yaw_rate_cmd"] = max(min(rudder * self.YAW_RATE_MAX, self.YAW_RATE_MAX),
                                                       self.YAW_RATE_MIN)

                    # =========================
                    # THROTTLE -> HEAVE
                    # =========================
                    if self.throttle:
                        if self.THROTTLE_AXIS is not None:
                            axis = self.THROTTLE_AXIS
                        else:
                            axis = 1 if self.throttle.get_numaxes() > 1 else 0
                        throttle = self.throttle.get_axis(axis) if axis < self.throttle.get_numaxes() else 1.0

                        throttle_norm = (throttle + 1) / 2
                        throttle_norm = 1 - throttle_norm         # lever forward (-1) = full heave
                        if self.INVERT_THROTTLE:
                            throttle_norm = 1 - throttle_norm

                        controls["heave_cmd"] = max(min(throttle_norm, self.HEAVE_MAX), self.HEAVE_MIN)
                    elif self.stick:
                        throttle = self._axis(self.stick, 5, False) 
                        controls["heave_cmd"] = max(min(throttle*self.HEAVE_MAX, self.HEAVE_MAX), self.HEAVE_MIN)

            clock.tick(60)  # 60 Hz update

    # =========================
    # MCP (Arduino Mega over USB serial)
    # =========================
    def apply_mcp_input(self, line: str):
        """One message from the MCP, e.g. 'ENC ALT -2', 'BTN HDG', 'BTN FD'."""
        parts = line.split()
        if not parts:
            return

        with controls_lock:
            if parts[0] == "ENC" and len(parts) == 3 and parts[1] in ("SPD", "HDG", "ALT"):
                try:
                    clicks = int(parts[2])
                except ValueError:
                    return
                self.step_bug(parts[1], clicks)
            elif parts[0] == "BTN" and len(parts) == 2 and parts[1] in ("SPD", "HDG", "ALT"):
                self.sync_bug(parts[1])
            elif parts == ["BTN", "FD"]:
                # F/D button: toggle the flight director cue on the PFD.
                controls["fd_on"] = not controls.get("fd_on", False)

    def mcp_display_text(self):
        """What the three displays should show: {knob: text}. Dashes when a bug isn't set."""
        with controls_lock:
            bugs = {"SPD": controls.get("airspeed_bug"),
                    "HDG": controls.get("heading_bug"),
                    "ALT": controls.get("altitude_bug")}
        out = {}
        for knob, bug in bugs.items():
            if bug is None or not math.isfinite(bug):
                out[knob] = "-----" if knob == "ALT" else "---"
            else:
                out[knob] = str(int(round(bug)))
        return out

    def find_mcp_port(self):
        if self.MCP_PORT:
            return self.MCP_PORT
        for port in list_ports.comports():
            if port.vid in self.MCP_USB_VIDS:
                return port.device
        return None

    def mcp_loop(self):
        """Keeps looking for the MCP; while connected, reads its messages and updates its displays."""
        if serial is None:
            print("[MCP] pyserial is not installed (pip install pyserial): no MCP.")
            return

        status = None
        while True:
            port = self.find_mcp_port()
            if port is None:
                if status != "missing":
                    print("[MCP] MCP board not found. Still looking...")
                    status = "missing"
                time.sleep(self.MCP_RETRY_S)
                continue

            try:
                with serial.Serial(port, 115200, timeout=0.05) as ser:
                    print(f"[MCP] Connected on {port}")
                    status = "connected"
                    ser.write(b"PING\n")
                    buffer = b""
                    last_text, last_sent = {}, 0.0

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

                        # Display values back to the MCP: on change, and all of them at least once a second
                        text = self.mcp_display_text()
                        now = time.monotonic()
                        resend = now - last_sent >= self.MCP_RESEND_S
                        for knob in ("SPD", "HDG", "ALT"):
                            if resend or text[knob] != last_text.get(knob):
                                ser.write(f"DSP {knob} {text[knob]}\n".encode("ascii"))
                        if resend:
                            last_sent = now
                        last_text = text

            except (serial.SerialException, OSError) as e:
                if status != "lost":
                    print(f"[MCP] Lost connection on {port} ({e}). Is Thonny or another program using it? Retrying...")
                    status = "lost"
                time.sleep(self.MCP_RETRY_S)
