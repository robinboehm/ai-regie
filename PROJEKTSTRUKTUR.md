# Projektstruktur AI-Regie

```
AI-Regie/
│
├── main.py                          # Hauptprogramm - Startet die UI
│
├── requirements.txt                 # Python-Abhängigkeiten
│
├── Data/
│   ├── config_program.yaml          # Konfigurationsdatei (OBS, Regie-Parameter, etc.)
│   ├── log.txt                      # Log-Datei
│   ├── Tisch68zu111.png             # Spielfeld-Bild für Homologation
│   ├── hintergrund_weiss.png        # Hintergrundbild
│   ├── kf.gif                       # Animation
│   └── TFVB_Logo_color_on_white.png # Logo
│
├── Models/
│   ├── FoosTracker_V003_20251118__YOLOv11__AI.pt
│   ├── yolo11n_playing_field_area.pt
│   └── yolov11n_Slow_and_Fast_Ball_Detection.pt
│
├── service_f1_yolo.py               # YOLO-Objekt-Erkennung (Bälle, Ecken)
├── service_f2_frame_filter.py      # Frame-Filter (Multiball, Bereichserkennung)
├── service_f3_spielsituation.py     # Spielsituationen-Erkennung (Tore, Timeouts, etc.)
├── service_f4_regie.py              # Regie-Controller (OBS-Szenenwechsel)
├── service_logger.py                # Logging-System
├── service_obs_controller.py         # OBS WebSocket-Controller
├── service_utils.py                 # Utility-Funktionen (Config, Homographie, etc.)
│
├── ui_main.py                       # Haupt-UI (Tkinter)
├── ui_camera.py                     # Kamera-Setup-Fenster
├── ui_obs.py                        # OBS-Steuerungsfenster
│
├── var_constants.py                 # Konstanten (Klassen-IDs, AREAS, Pfade)
└── var_log-types.py                 # LogType-Enum
```

## Modulübersicht

### Service-Module (Backend)
- **service_f1_yolo.py**: YOLO-Modell für Objekterkennung (Bälle, Ecken), Clustering, Homographie
- **service_f2_frame_filter.py**: Frame-Historie, Multiball-Erkennung, Bereichserkennung
- **service_f3_spielsituation.py**: Spielsituationen (Tore, Timeouts, Spielende)
- **service_f4_regie.py**: Regie-Entscheidungen für OBS-Szenenwechsel
- **service_logger.py**: Zentrales Logging-System mit verschiedenen Log-Typen
- **service_obs_controller.py**: OBS WebSocket-Verbindung und Szenensteuerung
- **service_utils.py**: Hilfsfunktionen (Config-Laden/Speichern, Homographie, Punkt-in-Bereich)

### UI-Module (Frontend)
- **ui_main.py**: Hauptfenster mit Einstellungen, Kontrollbildern, Log-Anzeige
- **ui_camera.py**: Kamera-Auswahl und -Setup
- **ui_obs.py**: OBS-Verbindungs- und Szenen-Mapping-Konfiguration

### Variablen-Module
- **var_constants.py**: Konstanten (BALL_CLASS_ID, CORNER_CLASS_ID, AREAS, Pfad-Funktionen)
- **var_log-types.py**: LogType-Enum-Definitionen

### Datenverzeichnisse
- **Data/**: Konfiguration, Logs, Bilder
- **Models/**: YOLO-Modelle (.pt Dateien)
