# var_constants.py - Konstanten

# -------------------
# imports
# -------------------
import os
import sys

# -------------------
# Programmstart
# -------------------
# Klassen-IDs deines YOLO-Modells
BALL_CLASS_ID = 0
CORNER_CLASS_ID = 1

# -------------------
# Config / Pfade
# -------------------
def get_base_path():
    """
    Liefert den Basisordner der Anwendung.
    - Im Dev-Modus: Projektordner (wo var_constants.py liegt)
    - Als EXE/APP: Ordner der ausführbaren Datei (wo Data/ und Models/ liegen)
    
    Returns:
        Absoluter Pfad zum Basisverzeichnis
    """
    if getattr(sys, 'frozen', False):
        # PyInstaller-Build: Basisverzeichnis ist das Verzeichnis der .exe/.app
        # Data/ und Models/ liegen neben der EXE
        return os.path.dirname(sys.executable)
    else:
        # Entwicklungsmodus: Basisverzeichnis ist das Projektverzeichnis
        return os.path.dirname(os.path.abspath(__file__))

def resource_path(relative_path):
    """
    Zentrale Funktion für Pfade, die sowohl im Entwicklungsmodus als auch
    in PyInstaller-Builds funktioniert.
    
    Die Ordner "Data" und "Models" müssen sich im gleichen Verzeichnis wie die EXE befinden.
    
    Args:
        relative_path: Relativer Pfad (z.B. "Data/config_program.yaml" oder "Models/model.pt")
    
    Returns:
        Absoluter Pfad zur Ressource
    """
    base_dir = get_base_path()
    return os.path.join(base_dir, relative_path)

def get_base_dir():
    """
    Gibt das Basisverzeichnis zurück (Kompatibilität mit altem Code).
    Alias für get_base_path().
    """
    return get_base_path()

BASE_DIR = get_base_dir()
CONFIG_PATH = resource_path("Data/config_program.yaml")
MODEL_PATH = resource_path("Models/FoosTracker_V003_20251118__YOLOv11__AI.pt")
FIELD_IMAGE_PATH = resource_path("Data/Tisch68zu111.png")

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
# var_constants.py - Ende 