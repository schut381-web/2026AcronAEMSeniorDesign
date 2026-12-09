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
        
        self.waypoint_reached:list[bool]
        if d := file["waypoints"]:
            self.waypoints = d
            self.waypoint_reached = [False]*self.waypoints.__len__()
        else:
            self.waypoints = None
            print("No waypoints loaded",file=sys.stderr)

    def dev_fxn(self):
        """Assignable function to perform arbitrary task."""
        # button to do something random, assign in here.
        self.waypoint_reached[0] = not self.waypoint_reached[0]
        
    def paintEvent(self, a0):
        # call all gui paint elements when needed with repaint()
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width()/2, self.height()*5/6

        r = self.height()/5

        cy += 0.5*r 
        
        num_arcs = 4

        for i in range(1,num_arcs+1):  
            self.draw_arc(painter,cx,cy,r,i,135)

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
        anglerad = 45/2*math.pi/180.0
        left = QPoint(int(-r*math.cos(anglerad)),int(-r*math.sin(anglerad)))
        right = QPoint(int(r*math.cos(anglerad)),int(-r*math.sin(anglerad)))

        for i in range(1,num+1):
            leftpt = i*left+QPoint(cx,self.height())
            rightpt = i*right+QPoint(cx,self.height())
            rangeval = f'{i/num*self.ranges[self.range_idx]:.1f}'
            painter.save()
            
            rect = painter.boundingRect(
                 0, 0, 0, 0, Qt.AlignmentFlag.AlignCenter, str(rangeval)
            )

            pen = QPen(QColor(LIGHTBLUECOLOR))
            painter.setPen(pen)
            painter.setFont(QFont("Arial",12,700))
            rect.moveCenter(leftpt)
            painter.drawText(QRectF(rect), str(rangeval))
            rect.moveCenter(rightpt)
            painter.drawText(QRectF(rect), str(rangeval))
            
            painter.restore()

    def draw_hdg_markers(self, painter:QPainter, cx, cy, r):
        
        # get current heading for orientation sake
        hdg = self.heading
        if hdg == 360: hdg=359.9

        vis_angle = 135 #degrees arc

        angle_r, angle_l = hdg+vis_angle/2, hdg-vis_angle/2

        # get angles to  keep >= 0
        
        if angle_l < 0: angle_l+=360
        if angle_r < angle_l: angle_r+=360
        # find min left angle
        
        min_left = int(angle_l/10)*10

        angles = [min_left]

        dash_thickness = 20 # pixels


        for i in range(16):
            angles.append(angles[i]+10)

            #bound to 0<=x<360
            if angles[i+1]> angle_r:
               break

        lines: list[QLineF] = []
        labels: list = []


        for j in range(angles.__len__()):
            plotting_angle = hdg-angles[j]+90
            if plotting_angle>=360:
                plotting_angle-=360
            elif plotting_angle<0:
                plotting_angle+=360

            if (plotting_angle>180) | (plotting_angle<0): raise ValueError
        
            # logic should be okay to here, now find points and add to QStackedPoint

            x_outer = cx+4*r*math.cos(plotting_angle*math.pi/180) 
            y_outer = cy-4*r*math.sin(plotting_angle*math.pi/180)
            x_inner = cx+(4*r+dash_thickness)*math.cos(plotting_angle*math.pi/180) 
            y_inner = cy-(4*r+dash_thickness)*math.sin(plotting_angle*math.pi/180)
            lines.append(QLineF(x_inner,y_inner,x_outer,y_outer))

            # hdg labels
            text = angles[j]
            if text >= 360: text = angles[j]-360
            text=str(text)
            metrics = self.fontMetrics()
            rect = metrics.boundingRect(text)

            x_text = cx+(4*r+2*dash_thickness)*math.cos(plotting_angle*math.pi/180) 
            y_text = cy-(4*r+2*dash_thickness)*math.sin(plotting_angle*math.pi/180)
            w = rect.width()/2
            h = rect.height()/2
            
            p = QPointF(x_text-w,y_text+h)
            painter.save()
            
            painter.drawText(p, text)
            painter.restore()
            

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
                    
                    return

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
                
                if pointindex>0: 
                    painter.drawLine(last_wp,wp)
                else:
                    painter.drawLine(QPointF(cx,cy),wp)
                    self.waypoint_alt = float(waypoint["alt"])
                    self.waypoint_hdg = float(abshdg)
                    self.waypoint_rng = float(rng)
                pen = QPen(QColor("#75e732"))
                pen.setWidth(4)

                

                painter.setPen(pen)
                
                
                painter.drawPolygon(QPolygonF([
                    wp+QPointF(0, radius),
                    wp+QPointF(radius, 0),
                    wp+QPointF(0, -radius),
                    wp+QPointF(-radius, 0),
                                                ]))
                
                painter.setFont(QFont("Arial",12,700))
                            
                painter.drawText(wp+QPointF(2*radius,0), f'{waypoint["alt"]}')

                pen = QPen(QColor("#ffffff"))
                

                painter.setPen(pen)

                painter.drawText(wp+QPointF(2*radius,14), f'{rng:.1f} NM')

                painter.restore()
                pointindex+=1
                last_wp = wp

           
        
