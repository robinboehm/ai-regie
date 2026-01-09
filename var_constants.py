# constants.py:

# -------------------
# imports
# -------------------
import os

# -------------------
# Programmstart
# -------------------
# Klassen-IDs deines YOLO-Modells
BALL_CLASS_ID = 0
CORNER_CLASS_ID = 1

# -------------------
# Config / Pfade
# -------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "Data", "config_program.yaml")
MODEL_PATH = os.path.join(BASE_DIR, "models", "FoosTracker_V003_20251118__YOLOv11__AI.pt")      # anpassen falls nötig
FIELD_IMAGE_PATH = os.path.join(BASE_DIR, "N_data_Test", "Tisch68zu111.png")  # anpassen

TABLE_LENGTH = 111.0
TABLE_WIDTH = 68.0

CANVAS_HEIGHT = 370
CANVAS_WIDTH = int(CANVAS_HEIGHT * (TABLE_WIDTH / TABLE_LENGTH))

# -------------------
# AREAS (wie vorher)
# -------------------
AREAS = {
    "verteidigung_links": {"coords": [(0,0), (68,0), (0,24), (68,24)], "message": "o > 1&2 L"},
    "verteidigung_rechts": {"coords": [(0,87), (68,87), (0,111), (68,111)], "message": "o > 1&2 R"},
    "3er_reihe_links": {"coords": [(0,72.3), (68,72.3), (0,84.2), (68,84.2)], "message": "o > 3 L"},
    "3er_reihe_rechts": {"coords": [(0,26.8), (68,26.8), (0,38.7), (68,38.7)], "message": "o > 3 R"},
    "5er_reihe_links": {"coords": [(0,41.5), (68,41.5), (0,53.7), (68,53.7)], "message": "o > 5 L"},
    "5er_reihe_rechts": {"coords": [(0,57.3), (68,57.3), (0,69.5), (68,69.5)], "message": "o > 5 R"},
    "ball_ist_weg": {"coords": None, "message": "o > ?"}
}