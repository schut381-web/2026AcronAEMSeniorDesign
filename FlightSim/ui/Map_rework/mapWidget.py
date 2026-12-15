from .server import app
from PyQt6.QtCore import QRect, QUrl, Qt, QPointF, QTimer, QRect, QCoreApplication, QRectF, QPoint
import PyQt6.sip as sip
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QMainWindow, QPushButton, QStackedLayout
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtGui import QPainter, QPolygonF, QColor, QPen, QFont, QPalette, QResizeEvent, QBrush, QTextOption
import sys, threading,os,math, logging
from pathlib import Path
import numpy as np

# center_lon =-93.278
# center_lat = 44.943
# zoom_default = 12.0




btn_w = 70
btn_h = 35

class MapOverlay(QWidget):
   
    def  __init__(self, lat, lon,zoom,parent=None,):
        """Class to handle QtGui elements that overlay the maplibre map.
    
        Args:
            lat (float): Initial latitude
            lon (float): Initial longitude
            zoom (float): Initial map zoom level
            parent (QWidget): QWdiget to inherit from
        Returns:
            None
        """
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.heading = 0.0      
        self.map_bearing = 0.0
        self.north_up = True
        self.zoom = zoom
        self.lat = lat
        self.lon = lon
        self.is_north_up = True
        self.max_zoom = 15

        # drawing shenanigans kinda ripped from old version
        
        # --- FIXED UI SETTINGS ---
        self.RING_RADIUS_PX = 200  

    def paintEvent(self, event): #type: ignore
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy = self.width() / 2, self.height() / 2
        self.draw_circle(cx, cy, painter)
        self.draw_aircraft(cx, cy, painter)
       
    def draw_circle(self, cx, cy, painter: QPainter):
        meters_per_pixel = (156543.03 * math.cos(math.radians(self.lat))) / (2 ** self.zoom) * 0.5

        size = meters_per_pixel*self.RING_RADIUS_PX

        size_nm = size / 1852.0

        painter.save()

        # actually draw
        painter.setPen(QPen(QColor(0,0,0,255),6))
        painter.drawEllipse(QPointF(cx,cy), self.RING_RADIUS_PX, self.RING_RADIUS_PX)
      
        painter.setPen(QPen(QColor(255,255,255,255),4))
        painter.drawEllipse(QPointF(cx,cy), self.RING_RADIUS_PX, self.RING_RADIUS_PX)
        
        painter.restore()

    def draw_aircraft(self, cx, cy, painter):
        painter.save()
        painter.translate(cx,cy)
        if self.is_north_up:
            painter.rotate(self.heading)

        pointer = QPolygonF([QPointF(-8, 12), QPointF(8, 12), QPointF(0, -12)])
        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(QPen(Qt.GlobalColor.black, 1))
        painter.drawPolygon(pointer)
        painter.restore()
        

class Map(QWidget):
    
    def __init__(self, lat: float, lon: float, zoom: float, parent:QWidget, html:str="",) -> None:
        """Class to handle QtWidget integration of MapLibreGL JS.
            
            :param lat: Initial latitude for map center.
            :type lat: float
            :param lon: Initial longitude for map center.
            :type lon: float
            :param zoom: Initial zoom level for map display.
            :type zoom: float
            :param parent: Parent QWidget to inherit from
            :type parent: QWidget
            :param html: html map file name
            :type html: str
        """
        # disable obnoxious maplibre terminal spam
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)

        # set parent widget and main properties

        super().__init__(parent)
        self.north_up = True 
        self.current_zoom = float(zoom)
        self.btn_w=btn_w
        self.btn_h=btn_h

        self.alt = 0

        self.page = None

        self.init_buttons()

        # create Qt Layout for widget display

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Create QWebEngineView for html map display
        
        self.view = QWebEngineView()
        s = self.view.settings()
        if s:
            s.setAttribute(s.WebAttribute.LocalContentCanAccessRemoteUrls, True)
            s.setAttribute(s.WebAttribute.LocalContentCanAccessFileUrls, True)
        else:
            return

        # initialize QWebEngineView with html argument

        self.view.load(QUrl.fromLocalFile(str(html)))

        # add to widget sublayout 

        layout.addWidget(self.view)

        # init map overlay class for additional graphics

        self.overlay = MapOverlay(lat, lon,zoom, self)

        # create and begin thread to serve map tiles Flask web app 

        self.t = threading.Thread(
                target=lambda: app.run(host="127.0.0.1", port=5000, use_reloader=False, debug=False),
                daemon=True
            )
        self.t.start()
        self.server_is_run = True

        # create map with initial location 

        if page:=self.view.page():
            page.loadFinished.connect(lambda ok: self.load(lon,lat,zoom) if ok else None)
            
         
        


    def load(self,lon:float,lat:float,zoom:float=12) -> None:
        
        """Initialize the map with zoom and location settings."""

        js_code = f"map=create_map({lon},{lat},{zoom});"
        
        page = self.view.page()
        if page:
            page.runJavaScript(js_code)
            self.overlay.update()
            self.page = page
        else:
            raise RuntimeError("QWebEnginePage does not exist.")

    def init_buttons(self) -> None:
        """
        Create buttons for map control
        
        """
        btn_style = """
            QPushButton {
                background-color: black; 
                color: white; 
                border: 1px solid white;
                font-weight: bold; 
                font-family: Consolas, monospace;
            }
            QPushButton:pressed {
                background-color: #444;
            }
        """
        # All buttons same size: 100x35
            
        
    

        self.nubutton = QPushButton("North Up", self)       # toggle north up button
        self.nubutton.setFixedSize(self.btn_w, self.btn_h)
        self.nubutton.setStyleSheet(btn_style)
        self.nubutton.clicked.connect(self.toggle_north_up)

        self.plusbutton = QPushButton("Zoom +", self)       # zoom in button
        self.plusbutton.setFixedSize(self.btn_w, self.btn_h)
        self.plusbutton.setStyleSheet(btn_style)
        self.plusbutton.clicked.connect(self.zoom_in)

        self.minusbutton = QPushButton("Zoom -", self)      # zoom out button
        self.minusbutton.setFixedSize(self.btn_w, self.btn_h)
        self.minusbutton.setStyleSheet(btn_style)
        self.minusbutton.clicked.connect(self.zoom_out)

        self.btn_style = btn_style

    def resizeEvent(self, event): # type: ignore
        """
        Reposition buttons and overlays upon window resize.
        """
        super().resizeEvent(event)
        self.overlay.setGeometry(0, 0, self.width(), self.height())
        
        # Bottom Left configuration
        margin = 0
        bottom_y = self.height() - self.btn_h - margin  
        
        # Position buttons right next to each other (no extra padding)
        # Starting from the left margin
        self.nubutton.move(margin, bottom_y)
        self.plusbutton.move(margin + self.btn_w, bottom_y)
        self.minusbutton.move(margin + (self.btn_w * 2), bottom_y)
        

        # Ensure UI stays on top
        self.overlay.raise_()
        self.nubutton.raise_()
        self.plusbutton.raise_()
        self.minusbutton.raise_()
        
        
    def set_state(self, lat, lon, hdg):
        
        """Updates the location the map is centered around.
            :param lat: Latitude for map center/aircraft location.
            :type lat: float
            :param lon: Longitude for map center/aircraft location.
            :type lon: float
            :param hdg: Aircraft current heading.
            :type hdg: float
        """
        # NaN protection
        if any(math.isnan(x) for x in [lat, lon, hdg]):
            return 
        if sip.isdeleted(self.view):
            return
        page = self.view.page()
        if page is None or sip.isdeleted(page):
            return

        self.overlay.heading = hdg
        self.current_zoom = self.overlay.zoom
        self.overlay.lat = lat
      
        
        map_hdg = 0 if self.overlay.is_north_up else hdg
        self.overlay.map_bearing = map_hdg
        
        # Use standard values to ensure JS doesn't break
        js_code = f"if(window.updateMap) {{ window.updateMap({lat}, {lon}, {map_hdg}, {self.current_zoom}); }}"
        
        page = self.view.page()
        if page:
            page.runJavaScript(js_code)
            self.overlay.update()
        else:
            raise RuntimeError("QWebEnginePage does not exist.")

    def toggle_north_up(self):
        self.overlay.is_north_up = not self.overlay.is_north_up
        

    def zoom_in(self):
        if self.overlay.zoom>=self.overlay.max_zoom:
            print("Zoom limit reached", file=sys.stderr)
        else:
            self.overlay.zoom += 1

    def zoom_out(self):
        if self.overlay.zoom<=0:
            pass
        else:
            self.overlay.zoom -= 1 
