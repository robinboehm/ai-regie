# var_log-types.py:

# -------------------
# imports
# -------------------
from enum import Enum, auto
# -------------------
# Programmstart
# -------------------
class LogType(Enum):
    BALL = auto()
    GAME = auto()
    DIRECTOR = auto()
    OBS = auto()
    SYSTEM = auto()
    DEBUG = auto()