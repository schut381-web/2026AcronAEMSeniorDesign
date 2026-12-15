import math
import jsbsim as jsb
from pathlib import Path
from .state_json import state_json
from .autopilot import Autopilot, FPS_TO_KT
from simcore.shared_state import controls, controls_lock

JSBSIM_AIRCRAFT = "AAM_Vehicle"

# JSBSim needs the directory containing its aircraft/ and engine/ data.
JSBDIRECTORY = str(Path(__file__).resolve().parent.parent)


class PhysicsEngine:
    # Fastest each command may change (per second). Fast enough to feel instant on the stick,
    # slow enough that the flight model never sees a sudden jump.
    CMD_RATE = {
        "roll_cmd": 0.5,        # rad/s  (~30 deg/s: full roll in under a second)
        "pitch_cmd": 0.5,       # rad/s
        "yaw_rate_cmd": 1.0,    # per s  (full twist in a quarter second)
        "heave_cmd": 0.5,       # per s  (idle to full lever in 2 s)
    }
    # For this long after start-up every command is held at zero while the craft settles on its
    # landing gear. Any stick input during the first ~0.2 s makes the JSBSim model blow up (NaN).
    STARTUP_HOLD_S = 1.0
    N_GEAR = 3              # landing gear contacts in Gear.xml

    def __init__(self):
        self.dt = 1/120
        self.create_fdm()
        self.autopilot = Autopilot(self.dt)     # flies the axes that have a bug set
        # Commands actually sent to JSBSim. They follow the requested commands at a limited
        # rate: a joystick or thrust lever can jump instantly, and a sudden jump while the craft
        # sits on its landing gear can make the ground model blow up (NaN).
        self.sent = {"roll_cmd": 0.0, "pitch_cmd": 0.0, "yaw_rate_cmd": 0.0, "heave_cmd": 0.0}


    def apply_controls(self):
        # Craft's current state, used by the autopilot
        meas = {
            "fwd_kt": self.fdm['velocities/u-fps'] * FPS_TO_KT,    # signed forward speed (kt)
            "side_kt": self.fdm['velocities/v-fps'] * FPS_TO_KT,   # sideways drift, right = positive (kt)
            "alt_ft": self.fdm['position/h-agl-ft'],                # same altitude the ALT tape shows
            "vz_fps": -self.fdm['velocities/v-down-fps'],           # climb rate, up = positive
            "hdg_deg": self.fdm['attitude/psi-deg'],
            "theta_rad": self.fdm['attitude/theta-rad'],
            "phi_rad": self.fdm['attitude/phi-rad'],
        }

        if not all(math.isfinite(v) for v in meas.values()):
            # The flight model blew up: start again from the initial conditions instead of crashing
            print("[SIM] Flight model became unstable (NaN). Resetting to the start position.")
            self.reset()
            return

        with controls_lock:
            # Bugs are always set: any bug that isn't set yet starts at the craft's present value.
            present = {
                "airspeed_bug": int(round(self.fdm['velocities/vtrue-fps'] * FPS_TO_KT)),
                "altitude_bug": int(round(meas["alt_ft"])),
                "heading_bug": int(round(meas["hdg_deg"])) % 360,
            }
            for k, v in present.items():
                b = controls.get(k)
                if b is None or not math.isfinite(b):
                    controls[k] = v

            cmds = {k: controls[k] for k in ("roll_cmd", "pitch_cmd", "yaw_rate_cmd", "heave_cmd")}

            # The autopilot flies the bugs only while it is engaged (Q key). Disengaged, it is
            # given no targets, so it hands every axis back to the keys.
            if controls.get("ap_on", False):
                bugs = {k: controls.get(k) for k in ("airspeed_bug", "altitude_bug", "heading_bug")}
            else:
                bugs = {"airspeed_bug": None, "altitude_bug": None, "heading_bug": None}

            # Writing the result back into controls means the keys pick up from where the
            # autopilot left off when it disengages (no jump).
            cmds.update(self.autopilot.update(cmds, bugs, meas))
            controls.update(cmds)

        # Rate-limit what reaches JSBSim (see self.sent above), after the start-up hold.
        # While sitting on the landing gear, roll/pitch/yaw are held at zero (like a real drone's
        # "landed" mode): uneven motor commands on the ground make the JSBSim model blow up.
        settling = self.fdm['simulation/sim-time-sec'] < self.STARTUP_HOLD_S
        landed = self.on_ground()
        for k, rate in self.CMD_RATE.items():
            target = cmds[k] if math.isfinite(cmds[k]) else self.sent[k]
            if settling or (landed and k != "heave_cmd"):
                target = 0.0
            step = rate * self.dt
            self.sent[k] += max(-step, min(step, target - self.sent[k]))

        roll_cmd = self.sent["roll_cmd"]
        pitch_cmd = self.sent["pitch_cmd"]
        yaw_cmd = self.sent["yaw_rate_cmd"]
        heave_cmd = self.sent["heave_cmd"]

        self.fdm['fcs/refPhi_rad'] = roll_cmd
        self.fdm['fcs/refTheta_rad'] = pitch_cmd
        self.fdm['fcs/rudder-cmd-norm'] = yaw_cmd
        self.fdm['fcs/cmdHeave_nd'] = heave_cmd

    def step(self):
        self.fdm.run()

    def on_ground(self):
        """True while any landing gear contact is touching the ground."""
        return any(self.fdm[f'gear/unit[{i}]/WOW'] > 0.5 for i in range(self.N_GEAR))

    def create_fdm(self):
        """Load the aircraft and put it at the start position."""
        self.fdm = jsb.FGFDMExec('.')
        self.fdm.set_debug_level(0)
        self.fdm.load_model(JSBSIM_AIRCRAFT)
        self.fdm.set_dt(self.dt)
        self.set_initial_conditions()
        initialized = self.fdm.run_ic()

        if not initialized:
            raise RuntimeError("JSBSim failed to initialize initial conditions")

    def reset(self):
        # Rebuild the model: JSBSim's own reset keeps the NaN inside its controllers and propellers
        self.create_fdm()
        self.autopilot = Autopilot(self.dt)
        self.sent = {k: 0.0 for k in self.sent}
        with controls_lock:
            controls["ap_on"] = False
            for k in ("airspeed_bug", "altitude_bug", "heading_bug"):
                controls[k] = float("nan")          # re-set from the start position next step

    def set_initial_conditions(self):
        # Set initial conditions
        self.fdm['ic/velocities-vt-cmd-mps'] = 0.0      #True airspeed (m/s)
        self.fdm['ic/lat-gc-deg'] = 0.0                # Local simulation origin; mapped to KLVN
        self.fdm['ic/long-gc-deg'] = 0.0               # Local simulation origin; mapped to KLVN
        self.fdm['ic/altitude-ft'] = 3.5               # Height above local terrain (ft)
        self.fdm['ic/terrain-elevation-ft'] = 0.0      # Local terrain reference (ft)
        self.fdm['ic/psi-deg'] = 90.0                   #Aircraft heading (deg)

        self.fdm['ic/u-fps'] = 0.0            #Forward velocity (body frame) (ft/s)
        self.fdm['ic/v-fps'] = 0.0            #Horizontal velocty (body frame) (ft/s)
        self.fdm['ic/w-fps'] = 0.0            #Vertical velocity (body frame) (ft/s)
        self.fdm['ic/p-rad_sec'] = 0.0        #Roll rate (rad/s)
        self.fdm['ic/q-rad_sec'] = 0.0        #Pitch rate (rad/s)
        self.fdm['ic/r-rad_sec'] = 0.0        #Yaw rate (rad/s)

        self.fdm['fcs/ScasEngage'] = 1.0      #Activates flight controller

        self.fdm['fcs/refPhi_rad'] = 0.0           #Reference roll angle (rad)
        self.fdm['fcs/refTheta_rad'] = 0.0         #Reference pitch angle (rad)
        self.fdm['fcs/rudder-cmd-norm'] = 0.0      #Rudder command setting
        self.fdm['fcs/cmdHeave_nd'] = 0.0          #Heave command setting


    # TO-DO-STATEJSON
    # Finish the state json class
    def get_state_json(self):
        """
        Returns a dictionary representation of the current simulation state.
        """
        # Create a state_json object and immediately convert to dict
        return state_json(self.fdm).to_dict()
