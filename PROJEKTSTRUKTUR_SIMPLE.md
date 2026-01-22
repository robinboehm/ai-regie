# AI-Regie - Projektstruktur (Vereinfacht)

```
AI-Regie/
│
├── main.py                          # Entry Point
│
├── requirements.txt                 # Python-Abhängigkeiten
│
├── build.spec                       # PyInstaller Build-Konfiguration
├── post_build.py                    # Post-Build-Script
├── build.bat                        # Windows Build-Script
│
├── Data/                            # Daten-Ordner
│   ├── config_program.yaml          # Hauptkonfiguration
│   ├── log.txt                      # Log-Datei
│   ├── Tisch68zu111.png            # Spielfeld-Bild
│   ├── hintergrund_weiss.png       # Hintergrundbild
│   ├── kf.gif                       # GIF-Animation
│   └── TFVB_Logo_color_on_white.png # Logo
│
├── Models/                           # YOLO-Modelle
│   ├── FoosTracker_V003_20251118__YOLOv11__AI.pt
│   ├── yolo11n_playing_field_area.pt
│   └── yolov11n_Slow_and_Fast_Ball_Detection.pt
│
├── UI-Module/                       # Benutzeroberfläche
│   ├── ui_main.py                   # Hauptfenster
│   ├── ui_obs.py                    # OBS-Steuerung
│   └── ui_camera.py                 # Kamera-Setup
│
├── Service-Module/                   # Geschäftslogik
│   ├── service_f1_yolo.py           # YOLO-Ballerkennung
│   ├── service_f2_frame_filter.py   # Frame-Filter & Multiball
│   ├── service_f3_spielsituation.py  # Spielsituationen
│   ├── service_f4_regie.py           # Regie-Entscheidungen
│   ├── service_logger.py            # Logging
│   ├── service_obs_controller.py    # OBS-Controller
│   └── service_utils.py              # Utilities
│
└── Variablen/                        # Konstanten
    ├── var_constants.py              # Konstanten & Pfade
    └── var_log-types.py              # Log-Typen
```

## Python-Abhängigkeiten (requirements.txt)

```
opencv-python          # cv2 - Bildverarbeitung
Pillow                 # PIL - Bildverarbeitung
ultralytics            # YOLO-Modelle
numpy                  # Numerische Operationen
PyYAML                 # yaml - Konfiguration
obs-websocket-py       # OBS-Integration
pyinstaller            # Build-Tool (optional)
```

## Abhängigkeitsgraph

```
main.py
└── ui_main.py
    ├── ui_obs.py
    ├── ui_camera.py
    ├── service_obs_controller.py
    ├── service_utils.py
    │   └── var_constants.py
    ├── service_f1_yolo.py
    │   ├── var_constants.py
    │   └── service_utils.py
    ├── service_f2_frame_filter.py
    │   ├── service_logger.py
    │   │   └── var_log-types.py
    │   ├── var_constants.py
    │   └── service_utils.py
    ├── service_f3_spielsituation.py
    │   └── service_logger.py
    ├── service_f4_regie.py
    │   ├── service_logger.py
    │   └── service_utils.py
    └── service_logger.py
        └── var_log-types.py
```
