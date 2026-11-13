from PyQt6.QtWidgets import QWidget, QPushButton, QVBoxLayout
from PyQt6.QtGui import QColor, QPalette, QPainter, QPen, QPolygonF
from PyQt6.QtCore import Qt, QRectF, QPoint, QPointF
import math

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
        self.heading = 0.0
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

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width()/2, self.height()*5/6

        r = self.height()/5

        cy = cy + 0.5*r 

        if (num_arcs:= self.range_idx+1) >= 4:
            num_arcs = 4

        for i in range(1,num_arcs+1):
            if i==num_arcs:
                self.draw_arc(painter,cx,cy,r,i,None,135)
            else:
                self.draw_arc(painter,cx,cy,r,i,10,135)

        self.draw_range_labels(painter,int(cx),int(cy),int(r),num_arcs)

        self.draw_aircraft(painter,int(cx),int(cy))
        
    def draw_aircraft(self, painter:QPainter,cx,cy):
        painter.save()
        painter.translate(cx,cy)
        r = self.height()/5
        pointer = QPolygonF([QPointF(-8, 12), QPointF(8, 12), QPointF(0, -12)])
        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(QPen(Qt.GlobalColor.black, 1))
        painter.drawPolygon(pointer)
        painter.restore()

    def draw_arc(self,painter: QPainter,cx,cy,r,s,dashsz: int|None,angle):
        painter.save()
        if dashsz == None:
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
        
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.range_btn.raise_()

    def cycle_range(self):
        if self.range_idx >= (self.ranges.__len__()-1):
            self.range_idx = 0
        else:
            self.range_idx += 1
        print(self.range_idx)
        self.repaint()
        
    def draw_heading_tape(self, painter: QPainter, cx, cy, r):

        

        pass
        
    def set_state(self, lat, lon, hdg):
        # NaN protection
        if any(math.isnan(x) for x in [lat, lon, hdg]):
            return 
        self.heading= hdg
        self.lat = lat
        self.lon = lon
