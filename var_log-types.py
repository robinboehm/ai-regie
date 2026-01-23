# var_log-types.py - LogType-Enum

# -------------------
# imports
# -------------------
from enum import Enum

# -------------------
# Programmstart
# -------------------
class LogType(Enum):
    SYSTEM = "System"
    DETEKTION = "Detektion"
    BEREICH = "Bereich"
    SPIELSITUATION = "Spielsituation"
    REGIE = "Regie"
    OBS = "OBS"
    DEBUG = "Debug"
# var_log-types.py - Ende 