from .server import app
from PyQt6.QtCore import QRect, QUrl, Qt, QPointF, QTimer, QRect, QCoreApplication, QRectF
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QMainWindow, QPushButton
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtGui import QPainter, QPolygonF, QColor, QPen, QFont, QPalette
import sys, threading,os,math, logging
from pathlib import Path 



tile_server_url = "http://127.0.0.1:5000/tiles/{z}/{x}/{y}.pbf"
attribution = "Local Tile Server"

filepath = Path('.')

for file_path in filepath.rglob("Map_rework/map.html"):
    HTML_FILE = os.path.abspath(file_path)
    print(HTML_FILE,file=sys.stderr)




center_lon = 93.00
center_lat = 45.00
zoom_default = 12.0

class MapOverlay(QWidget):
    def  __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.heading = 0.0      
        self.map_bearing = 0.0
        self.north_up = True
        self.zoom = zoom_default
        self.lat = center_lat
        self.is_north_up = True

        # drawing shenanigans kinda ripped from old version
        
        # --- FIXED UI SETTINGS ---
        self.RING_RADIUS_PX = 200  

    def paintEvent(self, event):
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
      
        painter.setPen(QPen(QColor(255,255,255,200),2))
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
    def __init__(self, parent=None):
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)
            
        super().__init__(parent)
        self.north_up = True 
        self.current_zoom = float(zoom_default)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.view = QWebEngineView()
        s = self.view.settings()
        s.setAttribute(s.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        s.setAttribute(s.WebAttribute.LocalContentCanAccessFileUrls, True)
        
        self.view.load(QUrl.fromLocalFile(str(HTML_FILE)))
        layout.addWidget(self.view)

        self.overlay = MapOverlay(self)

        t = threading.Thread(
                target=lambda: app.run(host="127.0.0.1", port=5000, use_reloader=False, debug=False),
                daemon=True
            )
        t.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.overlay.setGeometry(0, 0, self.width(), self.height())
        
        # Bottom Left configuration
        # margin = 0
        # bottom_y = self.height() - self.btn_h - margin
        
        # Position buttons right next to each other (no extra padding)
        # Starting from the left margin
        # self.nubutton.move(margin, bottom_y)
        # self.plusbutton.move(margin + self.btn_w, bottom_y)
        # self.minusbutton.move(margin + (self.btn_w * 2), bottom_y)

        # Ensure UI stays on top
        self.overlay.raise_()
        # self.nubutton.raise_()
        # self.plusbutton.raise_()
        # self.minusbutton.raise_()
        
    def set_state(self, lat, lon, hdg):
        # NaN protection
        if any(math.isnan(x) for x in [lat, lon, hdg]):
            return 

        self.overlay.heading = hdg
        self.overlay.zoom = self.current_zoom
        self.overlay.lat = lat
        
        map_hdg = 0 if self.north_up else hdg
        self.overlay.map_bearing = map_hdg
        
        # Use standard values to ensure JS doesn't break
        js_code = f"if(window.updateMap) {{ window.updateMap({lat}, {lon}, {map_hdg}, {self.current_zoom}); }}"
        self.view.page().runJavaScript(js_code)
        self.overlay.update()

class ARCnav(QWidget):
    def __init__(self, parent = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)

        self.setAutoFillBackground(True)
        
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(0, 0, 0))
        self.setPalette(palette)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width()/2, self.height()*5/6

        r = self.height()/5
        self.draw_arc(painter,cx,cy,r,2,10,135)
        self.draw_arc(painter,cx,cy,r,3,10,135)
        self.draw_arc(painter,cx,cy,r,4,0,135)
        self.draw_arc(painter,cx,cy,r,1,10,135)

        # black out center for putting numbers?

    def draw_arc(self,painter: QPainter,cx,cy,r,s,dashsz: int,angle):
        painter.save()
        if dashsz == 0:
            pen = QPen(QColor(255,255,255,200),1.5,Qt.PenStyle.SolidLine)
            alenpx = int(angle*16)
            apx = int((180*16-alenpx)/2)
        else:
            pen = QPen(QColor(255,255,255,200),1.5,Qt.PenStyle.DashLine)

            alen =  2*math.pi*r*s*angle/360 # pixels
            repeats = (int(alen)-dashsz)/int(1.5*dashsz)

            alen_rounded = repeats*dashsz*1.5+dashsz
            angle_rounded = alen_rounded/(2*math.pi*r*s)*360

            alenpx = int(angle_rounded*16)
            
            apx = int((180*16-alenpx)/2)
            

            pen.setDashPattern([dashsz,0.5*dashsz])
        



        painter.setPen(pen)
        painter.drawArc(QRectF(cx-r*s,cy+r*(0.5-s),2*r*s,2*r*s),apx,alenpx)
        painter.restore()


if __name__ == '__main__':
    # sys.argv.append("--disable-gpu")

    # os.environ["QTWEBENGINE_REMOTE_DEBUGGING"] = "9222"
    
    # t = threading.Thread(
    #     target=lambda: app.run(host="127.0.0.1", port=5000, use_reloader=False, debug=True),
    #     daemon=True
    # )
    # t.start()
    # print("Flask tile server started in background thread.")


    
    
    q = QApplication(sys.argv)
    window = QMainWindow()
    window.resize(1024, 768)

    map_widget = ARCnav()
    window.setCentralWidget(map_widget)

    window.show()

    # def sim_update():
    #     global test_hdg
    #     test_hdg = (test_hdg + 1) % 360
    #     map_widget.set_state(center_lat, center_lon, test_hdg)
    
    
    
    sys.exit(q.exec())






