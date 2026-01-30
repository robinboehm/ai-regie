# Plattform-Unterstützung (Windows / macOS / Linux)

Das Programm ist für **Windows**, **macOS** und **Linux** ausgelegt. Folgende Anpassungen wurden vorgenommen:

## OBS Studio

- **Windows**: Prüfung via `tasklist` (obs64.exe), Start aus `C:\Program Files\obs-studio\bin\64bit\`.
- **macOS**: Prüfung via `pgrep -x OBS`, Start aus `/Applications/OBS.app/Contents/MacOS/OBS` oder über PATH.
- **Linux**: Prüfung via `pgrep`, Start über `obs` (PATH) oder `/usr/bin/obs`.

OBS muss auf dem jeweiligen System installiert sein; unter macOS/Linux wird bei Standard-Installation der übliche Pfad bzw. Befehl verwendet.

## Kamera / Video-Input

- **Windows**: FFmpeg `-f dshow`, OpenCV `CAP_DSHOW` / `CAP_MSMF`.
- **macOS**: FFmpeg `-f avfoundation`, OpenCV `CAP_AVFOUNDATION`.
- **Linux**: FFmpeg `-f v4l2`, OpenCV `CAP_V4L2`.

Die Kamerasuche und -auswahl nutzt je nach Betriebssystem das passende Backend.

## Fenster-Maximierung

- **Windows / macOS**: `state("zoomed")`.
- **Linux**: Maximierung per `geometry` (volle Bildschirmauflösung), da viele Window-Manager `zoomed` nicht unterstützen.

## Build

- **Windows**: `build.bat` (PyInstaller, danach `post_build.py`).
- **macOS / Linux**: `build.sh` ausführbar machen (`chmod +x build.sh`) und ausführen: `./build.sh`.

Unter Linux/macOS wird `python3` und `pyinstaller` aus dem PATH verwendet. Voraussetzung: Python 3, PyInstaller und alle Abhängigkeiten aus `requirements.txt` sind installiert.

## Abhängigkeiten

- **FFmpeg** muss installiert und im PATH sein (Kamera-Erkennung).
- **OBS Studio** mit aktiviertem WebSocket-Server (Port 4455) für die Regie-Steuerung.
- Unter **macOS**: ggf. Berechtigungen für Kamera/Mikrofon in den Systemeinstellungen erteilen.

## Bekannte Einschränkungen

- **Linux**: `state("zoomed")` wird nicht genutzt; das Fenster wird per Geometry auf Vollbild gesetzt.
- **Linux**: Bei FFmpeg v4l2 kann die Geräteliste je nach Distribution leicht abweichen; OpenCV-Indizes (0–5) werden immer angeboten.
