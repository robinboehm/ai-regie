# var_log-types.py:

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