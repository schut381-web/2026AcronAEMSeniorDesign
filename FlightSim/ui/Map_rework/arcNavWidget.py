from PyQt6.QtWidgets import QWidget, QPushButton, QVBoxLayout
from PyQt6.QtGui import QColor, QPalette, QPainter, QPen, QPolygonF
from PyQt6.QtCore import Qt, QRectF, QPoint, QPointF, QLineF
import math, time


btn_w = 70
btn_h = 35

class ARCnav(QWidget):
    def __init__(self, lat, lon, parent = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        
        self.setAutoFillBackground(True)
        
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(0, 0, 0))
        self.setPalette(palette)

        self.ranges = [10, 20, 30, 40, 80]
        
        self.scale_factors = []
        self.range_idx = 3
        self.hdg = 0.0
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

    def paintEvent(self, a0):
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width()/2, self.height()*5/6

        r = self.height()/5

        cy = cy + 0.5*r 

        if (num_arcs:= self.range_idx+1) >= 4:
            num_arcs = 4

        for i in range(1,num_arcs+1):
            if i==num_arcs:
                self.draw_arc(painter,cx,cy,r,i,135)
            else:
                self.draw_arc(painter,cx,cy,r,i,135)

        self.draw_range_labels(painter,int(cx),int(cy),int(r),num_arcs)

        self.draw_aircraft(painter,int(cx),int(cy))

        self.draw_hdg_markers(painter,cx,cy,r)
        
        
    def draw_aircraft(self, painter:QPainter,cx,cy):
        painter.save()
        painter.translate(cx,cy)
        r = self.height()/5
        pointer = QPolygonF([QPointF(-8, 12), QPointF(8, 12), QPointF(0, -12)])
        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(QPen(Qt.GlobalColor.black, 1))
        painter.drawPolygon(pointer)
        painter.restore()

    def draw_arc(self,painter: QPainter,cx,cy,r,s: int,angle):
        painter.save()
        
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

            rect.moveCenter(leftpt)
            painter.drawText(QRectF(rect), str(rangeval))
            rect.moveCenter(rightpt)
            painter.drawText(QRectF(rect), str(rangeval))
            
            painter.restore()

    def draw_hdg_markers(self, painter:QPainter, cx, cy, r):
        
        # get current heading for orientation sake
        hdg = self.hdg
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
            x_inner = cx+(4*r-dash_thickness)*math.cos(plotting_angle*math.pi/180) 
            y_inner = cy-(4*r-dash_thickness)*math.sin(plotting_angle*math.pi/180)
            lines.append(QLineF(x_inner,y_inner,x_outer,y_outer))

            # hdg labels
            text = angles[j]
            if text >= 360: text = angles[j]-360
            text=str(text)
            metrics = self.fontMetrics()
            rect = metrics.boundingRect(text)

            x_text = cx+(4*r-2*dash_thickness)*math.cos(plotting_angle*math.pi/180) 
            y_text = cy-(4*r-2*dash_thickness)*math.sin(plotting_angle*math.pi/180)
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

    def cycle_range(self):
        if self.range_idx >= (self.ranges.__len__()-1):
            self.range_idx = 0
        else:
            self.range_idx += 1
        print(self.range_idx)
        self.repaint()
        
        
    def set_state(self, lat, lon, hdg):
        # NaN protection
        if any(math.isnan(x) for x in [lat, lon, hdg]):
            return 
        self.hdg= hdg
        self.lat = lat
        self.lon = lon
        self.repaint()