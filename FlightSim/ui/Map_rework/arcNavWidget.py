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
        self.selected_heading = None
        self.heading_bug = None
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
            dat.close()
        else:
            print(f"\033[31mError: config file not found")
            sys.exit()
        
        self.waypoints = file.get("waypoints", [])
        self.waypoint_reached = [False] * len(self.waypoints)
        self.active_waypoint_idx = 0
        self._update_active_waypoint()

    def dev_fxn(self):
        """Advance to the next waypoint; reset to the first after the last."""
        active = self._first_unreached_waypoint()
        if active is None:
            self.waypoint_reached = [False] * len(self.waypoints)
            self.active_waypoint_idx = 0
        else:
            self.waypoint_reached[active] = True
            next_active = self._first_unreached_waypoint()
            if next_active is None and self.waypoints:
                self.waypoint_reached = [False] * len(self.waypoints)
                next_active = 0
            self.active_waypoint_idx = next_active or 0
        self._update_active_waypoint()
        self.update()

    def _first_unreached_waypoint(self):
        return next(
            (index for index, reached in enumerate(self.waypoint_reached) if not reached),
            None,
        )

    def _update_active_waypoint(self):
        """Refresh heading, range, and altitude for the active waypoint."""
        active = self._first_unreached_waypoint()
        if active is None:
            self.waypoint_hdg = self.heading % 360.0
            self.waypoint_rng = 0.0
            self.waypoint_alt = 0.0
            return
        self.active_waypoint_idx = active
        waypoint = self.waypoints[active]
        distance, _, bearing = self.calculate_waypoint_range(*waypoint["coord"])
        self.waypoint_hdg = float(bearing)
        self.waypoint_rng = float(distance)
        self.waypoint_alt = float(waypoint.get("alt", 0))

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
        self.active_waypoint_idx = 0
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
        self._update_active_waypoint()
        self.update()

    def set_selected_heading(self, heading):
        try:
            heading = float(heading)
        except (TypeError, ValueError):
            return
        if math.isfinite(heading):
            self.selected_heading = heading % 360.0
            self.update()

    def set_heading_bug(self, heading):
        try:
            heading = float(heading)
        except (TypeError, ValueError):
            heading = float("nan")
        self.heading_bug = heading % 360.0 if math.isfinite(heading) else None
        self.update()
        
    def paintEvent(self, a0):
        # call all gui paint elements when needed with repaint()
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx = self.width() / 2
        r = max(1, self.height() / 5)
        cy = self.height() * 5 / 6 + 0.5 * r
        
        num_arcs = 4

        for i in range(1,num_arcs+1):  
            self.draw_arc(painter, cx, cy, r, i, None if i == num_arcs else 10, 135)

        self.draw_range_labels(painter,int(cx),int(cy),int(r),num_arcs)
        self.draw_hdg_markers(painter,cx,cy,r)
        self.draw_waypoints(painter,cx,cy,r)
        self.draw_aircraft(painter,int(cx),int(cy))        
        self.draw_elevation(painter)
        painter.end()
    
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

    def draw_arc(self, painter: QPainter, cx, cy, r, scale: int,
                 dash_size: int | None, angle: float):
        painter.save()
        if dash_size is None:
            pen = QPen(QColor(255, 255, 255, 200), 1.5, Qt.PenStyle.SolidLine)
            arc_angle = angle
        else:
            pen = QPen(QColor(255, 255, 255, 200), 1.5, Qt.PenStyle.DashLine)
            arc_length = 2 * math.pi * r * scale * angle / 360
            repeats = max(1, round((arc_length - dash_size) / (1.5 * dash_size)))
            arc_angle = (repeats * dash_size * 1.5 + dash_size) / (2 * math.pi * r * scale) * 360
            pen.setDashPattern([dash_size, 0.5 * dash_size])
        alenpx = int(arc_angle * 16)
        apx = int((180 * 16 - alenpx) / 2)
        painter.setPen(pen)
        painter.drawArc(QRectF(cx-r*scale, cy-r*scale, 2*r*scale, 2*r*scale), apx, alenpx)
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
        lines: list[QLineF] = []
        heading = self.heading % 360
        tick_length = 12
        outer_radius = 4 * r
        label_radius = outer_radius + 18
        pen = QPen(QColor("#ffffff"))
        painter.setPen(pen)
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
        # Show the MCP selected heading in green and physical heading bug in cyan.
        for target, color in (
            (self.selected_heading, QColor(LIGHTGREENCOLOR)),
            (self.heading_bug, QColor(LIGHTBLUECOLOR)),
        ):
            if target is None or not math.isfinite(target):
                continue
            relative = (target - heading + 180.0) % 360.0 - 180.0
            if abs(relative) > 67.5:
                continue
            angle = math.radians(relative)
            marker_radius = outer_radius + 6
            tip = QPointF(cx + marker_radius * math.sin(angle),
                          cy - marker_radius * math.cos(angle))
            base = QPointF(cx + (marker_radius - 12) * math.sin(angle),
                           cy - (marker_radius - 12) * math.cos(angle))
            tangent = QPointF(math.cos(angle), math.sin(angle))
            painter.setPen(QPen(color, 2))
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF([
                tip,
                base + tangent * 6,
                base - tangent * 6,
            ]))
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
    # altitude label    
        altdev = self.waypoint_alt-self.alt
        altdevlbl = f'{10*int(altdev/10):d}'
        # boundingbox = QFontMetrics(QFont("Arial",16)).boundingRect(tgthdg)
        coordx =(self.width()*0.85)
        coordy = fontsize*1.5
        painter.setPen(QPen(QColor(LIGHTGREENCOLOR)))
        painter.setFont(QFont("Arial",fontsize, 700))
        
        painter.drawText(QPointF(coordx,coordy),altdevlbl)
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
        # Mark arrivals and immediately switch guidance to the next waypoint.
        while (active := self._first_unreached_waypoint()) is not None:
            distance = self.calculate_waypoint_range(*self.waypoints[active]["coord"])[0]
            if distance > 0.1:
                break
            self.waypoint_reached[active] = True
        self._update_active_waypoint()
        self.update()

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
                            
                painter.drawText(wp+QPointF(2*radius,0), f"{rng:.1f} NM")

                pen = QPen(QColor("#ffffff"))
                

                painter.setPen(pen)

                painter.drawText(wp+QPointF(2*radius,14), f'{waypoint["alt"]} ft')

                painter.restore()
                pointindex+=1
                last_wp = wp

           
        
