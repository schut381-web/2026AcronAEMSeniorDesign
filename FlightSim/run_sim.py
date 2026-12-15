import platform, os
# json stuff from ui.ui_update_loop import update_ui

if platform.system() == "Linux":
    # fix compatibility issue on Linux systems. Tested on Ubuntu 24.04.1
    os.environ["QT_QPA_PLATFORM"] = "xcb"

from PyQt6.QtWidgets import QApplication
from ui.main_window import *
from simcore.simulation_core import SimulationCore
from pathlib import Path
import json

# load configuration file w/ waypoints, starting location
searchpath = Path('.')

matches = list(searchpath.rglob("config.json"))
if matches:
    filename = matches[0]
    file = open(filename, encoding="utf-8")
    settings = json.load(file)
    file.close()
else:
    settings = None


app = QApplication(sys.argv)

sim = SimulationCore()
ui = CockpitWindow()

# PASS UI INPUT TO SIM CORE
ui.parent_sim = sim

# PASS SIM CORE STATE TO UI
# json stuff commtend out for now. sim.stateUpdated.connect(update_ui)

sim.start()
ui.show()

app.exec()
