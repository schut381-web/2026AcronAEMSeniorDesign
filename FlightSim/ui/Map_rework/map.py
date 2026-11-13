from .server import app
from PyQt6.QtCore import QRect, QUrl, Qt, QPointF, QTimer, QRect, QCoreApplication, QRectF, QPoint
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QMainWindow, QPushButton, QStackedLayout
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtGui import QPainter, QPolygonF, QColor, QPen, QFont, QPalette, QResizeEvent, QBrush, QTextOption
import sys, threading,os,math, logging
from pathlib import Path
import numpy as np
from .mapWidget import Map, MapOverlay
from .arcNavWidget import ARCnav



tile_server_url = "http://127.0.0.1:5000/tiles/{z}/{x}/{y}.pbf"
attribution = "Local Tile Server"

filepath = Path('.')

for file_path in filepath.rglob("Map_rework/map.html"):
    HTML_FILE = os.path.abspath(file_path)
    print(HTML_FILE,file=sys.stderr)

center = [44.881472813975215, -93.22078487168805, 12.0]
zoom = 12.0

btn_w = 70
btn_h = 35

class MapContainer(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        print(center,file=sys.stderr)
        self.map = Map(center[0],center[1],center[2],self,html=HTML_FILE)
        self.arc = ARCnav(center[0],center[1],self) 
        


        self.stackedlayout = QStackedLayout(self)

        self.stackedlayout.addWidget(self.map)
        self.stackedlayout.addWidget(self.arc)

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
        self.toggle_btn.raise_()
        pass

    def resizeEvent(self, event):
        super().resizeEvent(event)


        # Bottom Left configuration
        margin = 0
        bottom_y = self.height() - self.map.btn_h - margin  
        
        # Position buttons right next to each other (no extra padding)
        # Starting from the left margin
        
        self.toggle_btn.move(self.width() - (self.map.btn_w), bottom_y)
        
        # Ensure UI stays on top
        self.toggle_btn.raise_()

    def set_state(self, lat, lon, hdg):
        # NaN protection
        if any(math.isnan(x) for x in [lat, lon, hdg]):
            return 
        self.arc.heading= hdg
        self.arc.lat = lat
        self.arc.lon = lon

        self.map.set_state(lat,lon,hdg)

if __name__ == '__main__':

    q = QApplication(sys.argv)
    window = QMainWindow()
    window.resize(1024, 768)

    map_widget = ARCnav(center[0],center[1],center[2])
    window.setCentralWidget(map_widget)

    window.show()

    # def sim_update():
    #     global test_hdg
    #     test_hdg = (test_hdg + 1) % 360
    #     map_widget.set_state(center_lat, center_lon, test_hdg)
    
    
    
    sys.exit(q.exec())






