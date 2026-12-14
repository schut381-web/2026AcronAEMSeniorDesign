# Joystick / thrust lever test: shows which device and axis each control moves.
# Run from the FlightSim folder:  python joy_test.py      (Ctrl+C to stop)
# Move ONE control (or press one button / turn one switch) at a time and watch which line changes.

import time
import pygame

pygame.init()
pygame.joystick.init()
count = pygame.joystick.get_count()
if count == 0:
    print("No joystick or thrust lever found. Check the USB connection / hub.")
    raise SystemExit

devices = [pygame.joystick.Joystick(i) for i in range(count)]
for i, d in enumerate(devices):
    d.init()
    print(f"Device {i}: {d.get_name()}  ({d.get_numaxes()} axes, {d.get_numbuttons()} buttons)")
print("\nMove one control at a time. Only axes that move are printed.\n")

last = [[d.get_axis(a) for a in range(d.get_numaxes())] for d in devices]
last_btn = [[d.get_button(b) for b in range(d.get_numbuttons())] for d in devices]
try:
    while True:
        pygame.event.pump()
        for i, d in enumerate(devices):
            for a in range(d.get_numaxes()):
                v = d.get_axis(a)
                if abs(v - last[i][a]) > 0.05:
                    print(f"device {i} ({d.get_name()[:25]})  axis {a}:  {v:+.2f}")
                    last[i][a] = v
            for b in range(d.get_numbuttons()):
                v = d.get_button(b)
                if v != last_btn[i][b]:
                    print(f"device {i} ({d.get_name()[:25]})  button {b} (Windows {b + 1}):  {'pressed' if v else 'released'}")
                    last_btn[i][b] = v
        time.sleep(0.05)
except KeyboardInterrupt:
    pass
