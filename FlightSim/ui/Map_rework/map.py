from .server import app
from PyQt6.QtWidgets import QApplication, QWidget, QMainWindow, QPushButton, QStackedLayout
import os,math
from pathlib import Path

from .mapWidget import Map
from .arcNavWidget import ARCnav



tile_server_url = "http://127.0.0.1:5000/tiles/{z}/{x}/{y}.pbf"
attribution = "Local Tile Server"

HTML_FILE = str(Path(__file__).resolve().with_name("map.html"))

center = [44.6259852, -93.222785, 12.0]  # KLVN, matching the route origin
zoom = 12.0

btn_w = 70
btn_h = 35

class MapContainer(QWidget):
    def __init__(self,parent:QWidget|None=None):
        """Container that enables toggle between ARC Nav and Map mode.
        """
        super().__init__(parent)
            
        
        if center:
            self.map = Map(center[0],center[1],center[2],self,html=HTML_FILE)
            self.arc = ARCnav(center[0],center[1],self) 
        else:
            raise AttributeError
        


        self.stackedlayout = QStackedLayout(self)

        self.stackedlayout.addWidget(self.map)
        self.stackedlayout.addWidget(self.arc)
        self._pending_route = None
        self._route_update_pending = False

        self.toggle_btn = QPushButton("ARC", self)
        self.toggle_btn.setFixedSize(self.map.btn_w, self.map.btn_h)
        self.toggle_btn.setStyleSheet(self.map.btn_style)
        self.toggle_btn.clicked.connect(self.toggle_arc)

    def toggle_arc(self):
        idx = self.stackedlayout.currentIndex()

        if idx == 1 : 
            idx = 0 
        else: 
            idx = 1

        self.stackedlayout.setCurrentIndex(idx)
        if idx == 1 and self._route_update_pending:
            self.arc.set_route(self._pending_route)
            self._route_update_pending = False
        self.toggle_btn.raise_()
        pass

    def resizeEvent(self, a0):
        super().resizeEvent(a0)


        # Bottom Left configuration
        margin = 0
        bottom_y = self.height() - self.map.btn_h - margin  
        
        # Position buttons right next to each other (no extra padding)
        # Starting from the left margin
        
        self.toggle_btn.move(self.width() - (self.map.btn_w), bottom_y)
        
        # Ensure UI stays on top
        self.toggle_btn.raise_()

    def set_state(self, lat, lon, hdg, alt):
        """Send state information to child navigation widgets."""
        # NaN protection
        if any(math.isnan(x) for x in [lat, lon, hdg, alt]):
            return 
        self.map.set_state(lat,lon,hdg)
        self.arc.set_state(lat,lon,hdg,alt)

    def set_selected_heading(self, heading):
        self.arc.set_selected_heading(heading)

    def set_heading_bug(self, heading):
        self.arc.set_heading_bug(heading)

    def has_waypoints(self):
        return bool(self.arc.waypoints)

    def active_waypoint_heading(self):
        active = self.arc._first_unreached_waypoint()
        if active is None:
            return None
        return self.arc.waypoint_hdg

    def set_route(self, result):
        """Queue routes while the ARC view is hidden to avoid painting it offscreen."""
        self._pending_route = result.get("selected") if result else None
        self._route_update_pending = True
        if self.stackedlayout.currentIndex() == 1:
            self.arc.set_route(self._pending_route)
            self._route_update_pending = False
