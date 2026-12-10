from PyQt6.QtWidgets import QWidget, QPushButton, QVBoxLayout
from PyQt6.QtGui import QColor, QPalette, QPainter, QPen, QPolygonF, QFont, QFontMetrics
from PyQt6.QtCore import Qt, QRectF, QPoint, QPointF, QLineF
from pathlib import Path
import math, json,sys, os


btn_w = 70
btn_h = 35

## COLOR DEFINITIONS

LIGHTBLUECOLOR = "#00E0EC"
LIGHTGREENCOLOR = "#75e732"
LIGHTPURPLECOLOR = "#dd45d5"


class ARCnav(QWidget):
    def __init__(self, lat, lon, parent = None):
        """ARC mode navigation display QWidget class.
        """
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        
        self.setAutoFillBackground(True)
        
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(0, 0, 0))
        self.setPalette(palette)

        self.ranges = [10, 20, 30, 40, 80]
        
        self.scale_factors = []

        self.range_idx = 0
        self.heading = 0.0
        self.waypoint_alt = 0
        self.waypoint_hdg = 0
        self.alt = 0

        self.waypoint_rng = 0

        self.lat = lat
        self.lon = lon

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

        self.range_btn = QPushButton("Range",self)
        self.range_btn.setStyleSheet(btn_style)
        self.range_btn.setFixedSize(btn_w,btn_h)
        self.range_btn.clicked.connect(self.cycle_range)
        self.dev_btn = QPushButton("Dev",self)
        self.dev_btn.setGeometry(btn_w,0,btn_w,btn_h)
        self.dev_btn.setStyleSheet(btn_style)
        self.dev_btn.setFixedSize(btn_w,btn_h)
        self.dev_btn.clicked.connect(self.dev_fxn)

        filepath = Path('.')

        match = list(filepath.rglob("config.json"))

        if match:
            fileloc = match[0]
            dat = open(fileloc, 'r')
            file = json.load(dat)
        else:
            print(f"\033[31mError: config file not found")
            sys.exit()
        
        self.waypoints = file.get("waypoints", [])
        self.waypoint_reached = [False] * len(self.waypoints)

    def dev_fxn(self):
        """Toggle the first route waypoint's reached state for development."""
        if self.waypoint_reached:
            self.waypoint_reached[0] = not self.waypoint_reached[0]
            self.update()

    def set_route(self, route):
        """Load generated route waypoints into the ARC display format."""
        points = route.get("waypoints", []) if route else []
        self.waypoints = [
            {
                "id": point.get("id", f"WP-{index + 1}"),
                "coord": [point["lat"], point["lon"]],
                "alt": point.get("altitude_ft", 0),
            }
            for index, point in enumerate(points)
        ]
        self.waypoint_reached = [False] * len(self.waypoints)
        self.waypoint_alt = 0
        self.waypoint_hdg = 0
        self.waypoint_rng = 0
        if self.waypoints:
            farthest_nm = max(
                self.calculate_waypoint_range(point["coord"][0], point["coord"][1])[0]
                for point in self.waypoints
            )
            self.range_idx = next(
                (index for index, distance in enumerate(self.ranges) if distance >= farthest_nm),
                len(self.ranges) - 1,
            )
        self.update()
        
    def paintEvent(self, a0):
        # call all gui paint elements when needed with repaint()
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width()/2, self.height()/2
        r = max(1, (min(self.width(), self.height()) - 80)/8)
        
        num_arcs = 4

        for i in range(1,num_arcs+1):  
            self.draw_arc(painter,cx,cy,r,i,360)

        self.draw_range_labels(painter,int(cx),int(cy),int(r),num_arcs)
        self.draw_hdg_markers(painter,cx,cy,r)
        self.draw_waypoints(painter,cx,cy,r)
        self.draw_aircraft(painter,int(cx),int(cy))        
        self.draw_elevation(painter)
    
    def draw_aircraft(self, painter:QPainter,cx,cy):
        painter.save()
        painter.translate(cx,cy)
        r = self.height()/5
        # draw a triangle for airplane marker
        pointer = QPolygonF([QPointF(-8, 12), QPointF(8, 12), QPointF(0, -12)])
        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(QPen(Qt.GlobalColor.black, 1))
        painter.drawPolygon(pointer)
        painter.restore()

    def draw_arc(self,painter: QPainter,cx,cy,r,s: int,angle):
        painter.save()
        if s < 4:
            pen = QPen(QColor(255,255,255,200),1.5,Qt.PenStyle.DashLine)
            pen.setDashPattern([8,4])
        else:
            pen = QPen(QColor(255,255,255,200),1.5,Qt.PenStyle.SolidLine)
        alenpx = int(angle*16)
        apx = int((180*16-alenpx)/2)
    
        painter.setPen(pen)
        painter.drawArc(QRectF(cx-r*s,cy-r*s,2*r*s,2*r*s),apx,alenpx)
        painter.restore()

    def draw_range_labels(self, painter: QPainter, cx:int, cy:int, r:int , num:int):
        for i in range(1,num+1):
            rangeval = f'{i/num*self.ranges[self.range_idx]:.1f}'
            painter.save()
            painter.setPen(QPen(QColor(LIGHTBLUECOLOR)))
            painter.setFont(QFont("Arial",12,700))
            painter.drawText(QPointF(cx + i*r - 24, cy + 16), rangeval)
            painter.restore()

    def draw_hdg_markers(self, painter:QPainter, cx, cy, r):
        lines: list[QLineF] = []
        heading = self.heading % 360
        tick_length = 20
        label_radius = 4*r + 2*tick_length

        # Keep the current heading at the top and label the full compass ring.
        for compass_heading in range(0, 360, 10):
            plotting_angle = math.radians((heading - compass_heading + 90) % 360)
            x_outer = cx + 4*r*math.cos(plotting_angle)
            y_outer = cy - 4*r*math.sin(plotting_angle)
            x_inner = cx + (4*r + tick_length)*math.cos(plotting_angle)
            y_inner = cy - (4*r + tick_length)*math.sin(plotting_angle)
            lines.append(QLineF(x_inner,y_inner,x_outer,y_outer))

            text = str(compass_heading)
            metrics = self.fontMetrics()
            rect = metrics.boundingRect(text)
            x_text = cx + label_radius*math.cos(plotting_angle)
            y_text = cy - label_radius*math.sin(plotting_angle)
            w = rect.width()/2
            h = rect.height()/2
            painter.drawText(QPointF(x_text-w, y_text+h), text)

        painter.save()
        painter.drawLines(lines) # type: ignore
        
        painter.restore()
          
    def resizeEvent(self, a0):
        super().resizeEvent(a0)
        self.range_btn.raise_()
        self.dev_btn.raise_()

    def cycle_range(self):
        if self.range_idx >= (self.ranges.__len__()-1):
            self.range_idx = 0
        else:
            self.range_idx += 1
        print(self.range_idx)
        self.repaint()
    
    def draw_elevation(self,painter:QPainter):
        painter.save()
    ## DECLARE FONTSIZE WITH VARIABLE
        fontsize = 16
        fontsize = int(fontsize)
    # heading label
        tgthdg = f"{self.waypoint_hdg:03.0f}"
        # boundingbox = QFontMetrics(QFont("Arial",16)).boundingRect(tgthdg)
        coordx =(self.width()*0.85)
        coordy = fontsize*1.5
        painter.setPen(QPen(QColor(LIGHTGREENCOLOR)))
        painter.setFont(QFont("Arial",fontsize, 700))
        
        painter.drawText(QPointF(coordx,coordy),tgthdg)
    # range label
        tgtrng = f"{self.waypoint_rng:.1f}NM"
        # boundingbox = QFontMetrics(QFont("Arial",fontsize)).boundingRect(tgtrng)
        coordy = fontsize*3
        painter.setPen(QPen(QColor(LIGHTBLUECOLOR)))
        painter.drawText(QPointF(coordx,coordy),tgtrng)


        painter.restore()   
        pass

    def set_state(self, lat, lon, hdg, alt):
        """Update widget with current aircraft state."""
        # NaN protection
        if any(math.isnan(x) for x in [lat, lon, hdg, alt]):
            return 
        self.heading= float(hdg)
        self.lat = float(lat)
        self.lon = float(lon)
        self.alt = float(alt)
        self.repaint()

    def calculate_waypoint_range(self, lat, lon):
        r_earth = 3443.92 # nautical miles
        d2r=math.pi/180

        point1 = [self.lat*d2r,self.lon*d2r]
        point2 = [lat*d2r,lon*d2r]

        delta_lat = point2[0]-point1[0]
        delta_lon = point2[1]-point1[1]

        a = (math.sin(0.5*delta_lat)**2 +
        math.cos(point1[0])*math.cos(point2[0])*
        math.sin(0.5*delta_lon)**2
        )

        c = 2*math.atan2(math.sqrt(a),math.sqrt(1-a))

        dist_nm = r_earth*c

        absolute_bearing = math.atan2(delta_lon*math.cos(point2[0]),
                math.cos(point1[0])*math.sin(point2[0]) - 
                math.sin(point1[0])*math.cos(point2[0])*math.cos(delta_lon)      
                )

        relative_bearing = absolute_bearing/d2r - self.heading

        absolute_bearing=int(absolute_bearing/d2r)


        # output clamped angle 

        relative_bearing = relative_bearing % 360

        absolute_bearing = absolute_bearing % 360

        

        return dist_nm, relative_bearing, absolute_bearing

    def draw_waypoints(self, painter:QPainter, cx, cy, r):
        
        
        pointindex = 0
        last_wp = QPointF(0,0)
        if self.waypoints:
            for idx, waypoint in enumerate(self.waypoints):
                coord = waypoint["coord"]
                rng, hdg, abshdg = self.calculate_waypoint_range(coord[0],coord[1])

                if rng > self.ranges[self.range_idx]:
                    #exceeds max display range
                    continue

                if rng < 0.1:
                    self.waypoint_reached[idx]

                if self.waypoint_reached[idx]:
                    
                    continue

                arc_dist_nm = self.ranges[self.range_idx]/4
                x_wp = cx+math.sin(hdg*math.pi/180)*rng/arc_dist_nm*r
                y_wp = cy-math.cos(hdg*math.pi/180)*rng/arc_dist_nm*r

                if (x_wp>self.width()) | (x_wp < 0) |(y_wp>self.height()) | (y_wp < 0):
                    continue

                ## draw the stuff
                painter.save()
                wp = QPointF(x_wp, y_wp)
                # painter.drawEllipse(wp, radius, radius)

                col = QColor(LIGHTPURPLECOLOR)
                col.setAlpha(200)
                pen = QPen(col)

                pen.setWidth(2)
               
                radius = 8

                painter.setPen(pen)
                
                if pointindex > 0:
                    painter.drawLine(last_wp,wp)
                else:
                    self.waypoint_alt = float(waypoint["alt"])
                    self.waypoint_hdg = float(abshdg)
                    self.waypoint_rng = float(rng)
                if idx == 0:
                    marker_color = QColor("#00e0ec")
                    label = f'START {waypoint["id"]}'
                elif idx == len(self.waypoints) - 1:
                    marker_color = QColor("#ff6b6b")
                    label = f'END {waypoint["id"]}'
                else:
                    marker_color = QColor("#75e732")
                    label = waypoint["id"]

                pen = QPen(marker_color)
                pen.setWidth(4)

                

                painter.setPen(pen)
                
                
                painter.drawPolygon(QPolygonF([
                    wp+QPointF(0, radius),
                    wp+QPointF(radius, 0),
                    wp+QPointF(0, -radius),
                    wp+QPointF(-radius, 0),
                                                ]))
                
                painter.setFont(QFont("Arial",12,700))
                            
                painter.drawText(wp+QPointF(2*radius,0), label)

                pen = QPen(QColor("#ffffff"))
                

                painter.setPen(pen)

                painter.drawText(wp+QPointF(2*radius,14), f'{waypoint["alt"]} ft / {rng:.1f} NM')

                painter.restore()
                pointindex+=1
                last_wp = wp

           
        
