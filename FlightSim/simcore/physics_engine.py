import jsbsim as jsb
from pathlib import Path
from .state_json import state_json
from simcore.shared_state import controls, controls_lock

JSBSIM_AIRCRAFT = "AAM_Vehicle"

# JSBSim needs the directory containing its aircraft/ and engine/ data.
# Resolve it from this file so launcher's working directory does not matter.
JSBDIRECTORY = str(Path(__file__).resolve().parent.parent)


class PhysicsEngine:
    def __init__(self):
        self.fdm = jsb.FGFDMExec(JSBDIRECTORY)
        self.fdm.set_debug_level(0)
        self.fdm
        self.fdm.load_model(JSBSIM_AIRCRAFT)
        self.fdm.set_dt(1/120)
        self.dt = 1/120

        self.set_initial_conditions()
        initialized = self.fdm.run_ic()

        if not initialized:
            raise RuntimeError("JSBSim failed to initialize initial conditions")


    def apply_controls(self):
        with controls_lock:
            roll_cmd = controls["roll_cmd"]
            pitch_cmd = controls["pitch_cmd"]
            yaw_cmd = controls["yaw_rate_cmd"]
            heave_cmd = controls["heave_cmd"]

        self.fdm['fcs/refPhi_rad'] = roll_cmd
        self.fdm['fcs/refTheta_rad'] = pitch_cmd
        self.fdm['fcs/rudder-cmd-norm'] = yaw_cmd
        self.fdm['fcs/cmdHeave_nd'] = heave_cmd

    def step(self):
        self.fdm.run()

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

