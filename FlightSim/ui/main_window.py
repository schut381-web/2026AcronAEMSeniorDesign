from __future__ import annotations
from simcore.shared_state import (
    mcp_targets, mcp_targets_lock, adjust_mcp_target, set_mcp_target, toggle_mcp_fd
)
import sys
import math
import json
import os
from PyQt6.QtCore import Qt, QPointF, QRectF, QObject, pyqtSignal, QUrl
from PyQt6.QtGui import QPainter, QColor, QPen, QFont
from PyQt6.QtWidgets import (QApplication, QWidget, QMainWindow, QLabel, QGridLayout, QHBoxLayout, QVBoxLayout, QStackedLayout)
from PyQt6.QtQuickWidgets import QQuickWidget

from .widgets import *
from .Map_rework.map import Map, MapContainer
from .ui_update_loop import UIUpdateLoop
from .SyntheticVision.terrainbuild import Navigator
from .route_panel import RoutePanel

from simcore.shared_state import controls, controls_lock

import threading
import socketserver

# ==================== Flight director guidance ====================
# The F/D cue sits on the FPV when the craft is doing what the bugs ask, and is pushed the way
# to fly when it isn't. Same idea as the autopilot: it asks for a climb rate toward the
# altitude bug and a turn rate toward the heading bug, and shows the difference from what the
# craft is actually doing. So it centres at the selected altitude/heading, and also once you
# are climbing or turning toward them at the right rate (it eases off as you get close).
FD_ALT_GAIN = 0.5       # ft/s of climb asked for per ft of altitude error
FD_CLIMB_MAX = 8.0      # ft/s up   (same limits as the autopilot)
FD_DESCENT_MAX = 5.0    # ft/s down
FD_VS_TO_DEG = 1.0      # cue moves 1 deg up/down per ft/s of climb-rate error
FD_TURN_GAIN = 1.0      # deg/s of turn asked for per deg of heading error
FD_TURN_MAX = 10.0      # deg/s (same as the J/L key limit)
FD_RATE_TO_DEG = 1.0    # cue moves 1 deg left/right per deg/s of turn-rate error
FD_MAX_DEG = 10.0       # furthest the cue sits from the FPV (deg)

def _finite(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None

def _clip(x, lo, hi):
    return max(lo, min(hi, x))

def flight_director(d, alt_bug, hdg_bug):
    """Returns (visible, dx_deg, dy_deg): where the F/D cue sits relative to the FPV.
    dy > 0 = fly up (below the altitude bug), dx > 0 = fly right (left of the heading bug)."""
    alt_bug, hdg_bug = _finite(alt_bug), _finite(hdg_bug)
    dx = dy = 0.0
    alt, climb = _finite(d.get("alt_ft")), _finite(d.get("vrate_fps"))
    if alt_bug is not None and alt is not None and climb is not None:
        climb_cmd = _clip(FD_ALT_GAIN * (alt_bug - alt), -FD_DESCENT_MAX, FD_CLIMB_MAX)
        dy = _clip(FD_VS_TO_DEG * (climb_cmd - climb), -FD_MAX_DEG, FD_MAX_DEG)
    hdg, rate = _finite(d.get("hdg_deg")), _finite(d.get("yaw_rate_dps"))
    if hdg_bug is not None and hdg is not None and rate is not None:
        err = (hdg_bug - hdg + 540.0) % 360.0 - 180.0       # short way round, + = bug is to the right
        rate_cmd = _clip(FD_TURN_GAIN * err, -FD_TURN_MAX, FD_TURN_MAX)
        dx = _clip(FD_RATE_TO_DEG * (rate_cmd - rate), -FD_MAX_DEG, FD_MAX_DEG)
    # Nothing to guide to without a bug: hide the cue rather than show a meaningless one.
    visible = alt_bug is not None or hdg_bug is not None
    return visible, dx, dy

if not QApplication.instance():
    app = QApplication(sys.argv if sys.argv else ["python"])

# ==================== Main Window ====================
class CockpitWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.last_flight_state = {}
        self.route_heading_bug = None
        self.resize(1280, 720)

        # --- WINDOW SETUP ---
        self.setWindowTitle("eVTOL Glass - PyQt6")
        self.setStyleSheet("background:#000; color:#fff;")


        # =========================================================
        # LEFT PANEL (Attitude + 3D Terrain + Overlays)
        # =========================================================
        self.nav_bridge = Navigator()

        runway_data = []
        try:
            with open("ui/runways.json", 'r') as f:
                runway_data = json.load(f)
        except: pass

        left = QWidget()
        left.setStyleSheet("background: black;")

        # Create the Terrain View
        self.terrain_view = QQuickWidget(left)
            # Now self.nav_bridge exists, so this won't crash:

        if context:= self.terrain_view.rootContext():
            context.setContextProperty("nav", self.nav_bridge)
            context.setContextProperty("runwayModel", runway_data)
        else: raise RuntimeError("TerrainView QQuickWidget does not exist")
        self.terrain_view.setSource(QUrl.fromLocalFile("ui/SyntheticVision/bigterrain.qml"))

        self.terrain_view.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)

        # Create the Instruments
        self.ai = AttitudeIndicator(left)
        self.tas = TapeWidget("TAS", "{:.0f}", QColor(180, 220, 255))
        self.alt = TapeWidget("ALT", "{:.0f}", QColor(255, 220, 220))
        self.compass = CompassWidget()
        self.vrate = RateWidget()

        # Set parents for the manual overlays
        for w in [self.tas, self.alt, self.compass, self.vrate]:
            w.setParent(left)

        # Widget Placement
        def reposition_overlays():
            w, h = left.width(), left.height()

            # Bottom Layer
            self.terrain_view.setGeometry(0, 0, w, h)

            # Middle Layer (Instruments)
            self.ai.setGeometry(0, 0, w, h)

            # Top Layer (Tapes & Gauges) (x,y,width,height)
            header = TapeWidget.HEADER_HEIGHT
            self.tas.setGeometry(20, int(h * 0.25) - header, 90, int(h * 0.5) + header)
            self.alt.setGeometry(int(w - 120), int(h * 0.25) - header, 90, int(h * 0.5) + header)
            self.vrate.setGeometry(int(w - 30-6), int(h * 0.25) + int(h * 0.15/2), 30+6, int(h * 0.35))
            compass_size = 150
            self.compass.setGeometry(
                int(w / 2 - compass_size / 2),
                max(0, h - compass_size - 5),
                compass_size,
                compass_size,
            )
            # FORCE Z-ORDER
            self.terrain_view.lower()
            self.ai.raise_()
            self.tas.raise_()
            self.alt.raise_()
            self.compass.raise_()
            self.vrate.raise_()

        left.resizeEvent = lambda a0: reposition_overlays()

        # Toggle terrain, press T to toggle terrain right now
        from PyQt6.QtGui import QShortcut, QKeySequence
        self.t_key = QShortcut(QKeySequence("T"), self)
        self.t_key.activated.connect(self.toggle_ai_bg)
        # F toggles the flight director
        self.fd_key = QShortcut(QKeySequence("F"), self)
        self.fd_key.setAutoRepeat(False)
        self.fd_key.activated.connect(self.toggle_flight_director)

        # =========================================================
        # RIGHT PANEL
        # =========================================================

        right = QWidget()
        right.setStyleSheet("background:black;")

        # Widgets
        self.map_container = MapContainer()
        self.map = self.map_container.map
        self.vsi = VMap()
        self.RPM1 = SemicircleIndicator(label="PROP1")
        self.RPM2 = SemicircleIndicator(label="PROP2")
        self.RPM3 = SemicircleIndicator(label="PROP3")
        self.RPM4 = SemicircleIndicator(label="PROP4")
        self.POWER = VerticalIndicator()
        self.battery = VerticalIndicator(label = "BATTERY", unit="%", valuerange = (0,100), greenrange = (30,98), yellowrange = (10,29), redrange = (2,9))
        self.range = BasicText()
        self.endurance = BasicText(label = "ENDURANCE MIN", unit="MIN")
        self.checklist = PreflightChecklist()
        self.route = RoutePanel()
        self.route.route_selected.connect(self.handle_route_selected)

        # Parent them all to right side
        self.map_container.setParent(right)
        self.RPM1.setParent(right)
        self.RPM2.setParent(right)
        self.RPM3.setParent(right)
        self.RPM4.setParent(right)
        self.POWER.setParent(right)
        self.battery.setParent(right)
        self.range.setParent(right)
        self.endurance.setParent(right)
        # Temporarily hide these readouts while the route panel occupies this area.
        self.range.hide()
        self.endurance.hide()
        self.checklist.setParent(right)
        self.route.setParent(right)
        self.route.hide()
        self.checklist.raise_()
        self.checklist.completed.connect(self.route.show)

        # Widget placement
        def resize_right_layers():
            W, H = right.width(), right.height()
            self.map_container.setGeometry(0, 0, int(W), int(H * 6/8) - 20)
            self.RPM1.setGeometry(0, int(H*3/4), int(W), int(H/5.5))
            self.RPM2.setGeometry(int(W*1/5)+5, int(H*3/4), int(W), int(H/5.5))
            self.RPM3.setGeometry(0, int(H*3/4) + int(H/8), int(W), int(H/5.5))
            self.RPM4.setGeometry(int(W*1/5)+5, int(H*3/4) + int(H/8), int(W), int(H/5.5))
            self.POWER.setGeometry(int(W*4/10)+5, int(H*3/4)-5, int(W/9), int(H/4)+15)
            self.battery.setGeometry(int(W*5/10), int(H*3/4)-5, int(W/9), int(H/4)+15)
            self.range.setGeometry(int(W*6.5/10), int(H*12/16), int(W/3), int(H/16))
            self.endurance.setGeometry(int(W*6.5/10), int(H*13/16)-2, int(W/3), int(H/16))
            self.route.setGeometry(int(W*6.5/10), int(H*12/16), W-int(W*6.5/10),H-int(H*12/16))
            self.checklist.setGeometry(int(W*6.5/10), int(H*12/16), W-int(W*6.5/10),H-int(H*12/16))

        right.resizeEvent = lambda a0: resize_right_layers()

        # # Put left panel on left and right panel on right
        central = QWidget()
        grid = QGridLayout(central)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setHorizontalSpacing(10)
        self.mcp = ModeControlPanel()
        self.mcp.target_step_requested.connect(self.change_selected_target)
        self.mcp.sync_requested.connect(self.sync_selected_target)
        self.mcp.fd_toggle_requested.connect(self.toggle_flight_director)
        grid.addWidget(self.mcp, 0, 0, 1, 2)
        grid.addWidget(left, 1, 0)
        grid.addWidget(right, 1, 1)
        grid.setRowStretch(1, 1)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 2)

        self.setCentralWidget(central)
        self.refresh_selected_targets()
        self.ui_loop = UIUpdateLoop(self)

    def closeEvent(self, event):
        # Avoid destroying a QThread while a local model request is in progress.
        map = self.map_container.map
        if map.page is not None:
            map.view.setPage(None)
        map.view.deleteLater()
        if self.route.is_busy():
            self.route.result.setText("Wait for the route request to finish before closing.")
            event.ignore()
            return
        
        super().closeEvent(event)

    # Get state from JSBsim and set value of widget variables
    def handleUpdate(self, d: dict):
        self.last_flight_state = d.copy()
        self.ai.set_state(d["roll_deg"], d["pitch_deg"])
        # ACRON: Pass live velocity to the FPV and live altitude and heading to the F/D.
        self.ai.set_velocity(d["u_fps"], d["v_fps"], d["w_fps"])
        self.ai.overlay.set_altitude(d["alt_ft"])
        self.ai.overlay.set_heading(d["hdg_deg"])
        self.refresh_selected_targets()
        self.tas.set_value(d["tas_kt"])
        self.alt.set_value(d["alt_ft"])
        self.compass.set_heading(d["hdg_deg"])
        self.vrate.set_value(d["vrate_fps"])

        # Bugs come from the Arduino panel (kt / ft, same units as the tapes).
        # Also publish the craft's actual values for the encoder sync buttons.
        with controls_lock:
            self.tas.set_bug(controls.get("airspeed_bug", float("nan")))
            self.alt.set_bug(controls.get("altitude_bug", float("nan")))
            heading_bug = controls.get("heading_bug", float("nan"))
            self.compass.set_bug(
                self.route_heading_bug if self.route_heading_bug is not None
                else heading_bug
            )
            controls["actual_airspeed_kt"] = d["tas_kt"]
            controls["actual_altitude_ft"] = d["alt_ft"]
            controls["actual_heading_deg"] = d["hdg_deg"]
            fd_on = controls.get("fd_on", False)
            ap_on = controls.get("ap_on", False)
            svt_on = controls.get("svt_on", False)
            alt_bug = controls.get("altitude_bug")
            hdg_bug = controls.get("heading_bug")

        self.map_container.set_heading_bug(
            self.route_heading_bug if self.route_heading_bug is not None
            else heading_bug
        )

        # Flight director cue (Y key toggles it)
        fd_visible, fd_dx, fd_dy = flight_director(d, alt_bug, hdg_bug)
        self.ai.set_fd(fd_on and fd_visible, fd_dx, fd_dy)
        self.ai.set_ap(ap_on)

        # Synthetic vision: hide the plain sky/ground so the 3D terrain behind it shows
        # (T key or the throttle mode switch set controls["svt_on"])
        if getattr(self, "_svt_shown", False) != svt_on:
            self._svt_shown = svt_on
            self.ai.bg.setVisible(not svt_on)
            print(f"SVT Mode: {svt_on}")

        # Update 3D Bridge
        self.nav_bridge.update_state(d["latitude_deg"], d["longitude_deg"], d["alt_ft"], d["pitch_deg"], d["hdg_deg"], d["roll_deg"])

        # self.map.set_state(d["latitude_deg"], d["longitude_deg"], d["hdg_deg"])
        self.map_container.set_state(d["latitude_deg"], d["longitude_deg"], d["hdg_deg"],d["alt_ft"])
        if self.map_container.has_waypoints():
            self.route_heading_bug = self.map_container.active_waypoint_heading()
            cyan_heading = (
                self.route_heading_bug if self.route_heading_bug is not None
                else heading_bug
            )
            self.compass.set_bug(cyan_heading)
            self.map_container.set_heading_bug(cyan_heading)
        self.vsi.set_state(d["pitch_deg"], d["alt_ft"])
        self.RPM1.set_value(d["rotor_rpm"][0])
        self.RPM2.set_value(d["rotor_rpm"][2])
        self.RPM3.set_value(d["rotor_rpm"][3])
        self.RPM4.set_value(d["rotor_rpm"][1])
        self.POWER.set_value(sum(d["rotor_powers_kw"][0:4]))
        self.battery.set_value(d["hdg_deg"] / 3.6)
        self.range.set_value(d["range_nm"])
        self.endurance.set_value(d["endurance_min"])

    def refresh_selected_targets(self):
        # ACRON: Refresh the panel, instrument bugs, and F/D from one set of targets.
        with mcp_targets_lock:
            targets = mcp_targets.copy()
        self.tas.set_selected_value(targets["speed_kt"])
        self.alt.set_selected_value(targets["altitude_ft"])
        self.compass.set_selected_heading(targets["heading_deg"])
        self.map_container.set_selected_heading(targets["heading_deg"])
        self.ai.overlay.set_selected_targets(targets["heading_deg"], targets["altitude_ft"])
        self.ai.overlay.fd_enabled = targets["fd_enabled"]
        self.ai.overlay.update()
        self.mcp.set_targets(targets)
        for key, field in [("speed_kt", "tas_kt"),
                           ("heading_deg", "hdg_deg"),
                           ("altitude_ft", "alt_ft")]:
            current = self.last_flight_state.get(field)
            self.mcp.set_sync_available(
                key, current is not None and math.isfinite(current)
            )

    def handle_route_selected(self, result):
        """Send the route to the map and point the cyan compass bug along its first leg."""
        self.map_container.set_route(result)
        route = result.get("selected") if result else None
        points = route.get("waypoints", []) if route else []
        if len(points) < 2:
            self.route_heading_bug = None
            return

        start, destination = points[0], points[1]
        lat1 = math.radians(float(start["lat"]))
        lon1 = math.radians(float(start["lon"]))
        lat2 = math.radians(float(destination["lat"]))
        lon2 = math.radians(float(destination["lon"]))
        delta_lon = lon2 - lon1
        y = math.sin(delta_lon) * math.cos(lat2)
        x = (math.cos(lat1) * math.sin(lat2)
             - math.sin(lat1) * math.cos(lat2) * math.cos(delta_lon))
        self.route_heading_bug = math.degrees(math.atan2(y, x)) % 360.0
        self.compass.set_bug(self.route_heading_bug)

    def change_selected_target(self, key, clicks):
        adjust_mcp_target(key, clicks)
        self.refresh_selected_targets()

    def sync_selected_target(self, key):
        fields = {"speed_kt": "tas_kt", "heading_deg": "hdg_deg", "altitude_ft": "alt_ft"}
        current = self.last_flight_state.get(fields[key])
        if current is not None and math.isfinite(current):
            set_mcp_target(key, current)
            self.refresh_selected_targets()

    def toggle_flight_director(self):
        toggle_mcp_fd()
        self.refresh_selected_targets()

    def toggle_ai_bg(self): # T to toggle terrain
        if hasattr(self, 'ai'):
            is_visible = self.ai.bg.isVisible()
            self.ai.bg.setVisible(not is_visible)
            print(f"SVT Mode: {is_visible}") # If BG was visible, it's now SVT

if __name__ == "__main__":
    print("main running")
        # Check if an instance already exists
    app = QApplication.instance()

    if app is None:
        # No instance exists, create a new one
        app = QApplication(sys.argv)
    else:
        # Use the existing instance
        print("Using existing QApplication instance")

    window = CockpitWindow()
    print("window created")
    window.show()
    sys.exit(app.exec())
