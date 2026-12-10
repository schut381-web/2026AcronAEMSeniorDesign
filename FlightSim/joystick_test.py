# Shows every joystick / thrust lever axis live, to find which device and axis each control uses.
# Run from the FlightSim folder:  python joystick_test.py      (Ctrl+C to stop)
# Move one control at a time and watch which number changes.

import time
import pygame

pygame.init()
pygame.joystick.init()

count = pygame.joystick.get_count()
if count == 0:
    print("No joysticks found. Check the USB connection (and the hub's power).")
    raise SystemExit

devices = [pygame.joystick.Joystick(i) for i in range(count)]
for i, d in enumerate(devices):
    d.init()
    print(f"Device {i}: {d.get_name()}  ({d.get_numaxes()} axes, {d.get_numbuttons()} buttons)")
print("\nMove one control at a time. Ctrl+C to stop.\n")

try:
    while True:
        pygame.event.pump()
        parts = []
        for i, d in enumerate(devices):
            axes = " ".join(f"a{a}:{d.get_axis(a):+.2f}" for a in range(d.get_numaxes()))
            parts.append(f"[dev {i}] {axes}")
        print("   ".join(parts) + "      ", end="\r", flush=True)
        time.sleep(0.05)
except KeyboardInterrupt:
    print()
