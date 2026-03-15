#!/usr/bin/env bash
# Build-Skript für macOS
# Erstellt eine .app-Datei und eine ZIP-Datei für AirDrop/Weitergabe
#
# Voraussetzung: setup_mac.sh muss zuvor ausgeführt worden sein

set -e

VENV_DIR=".venv"
DIST_APP="dist/AI-Regie.app"
DIST_ZIP="dist/AI-Regie-mac.zip"

echo "========================================"
echo "  AI-Regie – macOS Build"
echo "========================================"
echo ""

# -------------------------------------------------------
# 1. venv prüfen und aktivieren
# -------------------------------------------------------
if [ ! -d "$VENV_DIR" ]; then
    echo "FEHLER: Virtuelle Umgebung nicht gefunden."
    echo "Bitte zuerst ausführen: ./setup_mac.sh"
    exit 1
fi

source "$VENV_DIR/bin/activate"
echo "→ venv aktiviert ($(python3 --version))"

# -------------------------------------------------------
# 2. PyInstaller installieren falls nötig
# -------------------------------------------------------
if ! python3 -c "import PyInstaller" &>/dev/null; then
    echo "→ Installiere PyInstaller..."
    pip install pyinstaller --quiet
fi
echo "→ PyInstaller $(pyinstaller --version) bereit"

# -------------------------------------------------------
# 3. App-Icon: PNG → ICNS konvertieren
# -------------------------------------------------------
echo ""
echo "→ Erstelle App-Icon (ICNS)..."

ICONSET_DIR="Data/AI-Regie.iconset"
ICNS_FILE="Data/AI-Regie.icns"
SOURCE_PNG="Data/Logo_AI_Regie.png"

mkdir -p "$ICONSET_DIR"

sips -z 16   16   "$SOURCE_PNG" --out "$ICONSET_DIR/icon_16x16.png"      > /dev/null
sips -z 32   32   "$SOURCE_PNG" --out "$ICONSET_DIR/icon_16x16@2x.png"   > /dev/null
sips -z 32   32   "$SOURCE_PNG" --out "$ICONSET_DIR/icon_32x32.png"      > /dev/null
sips -z 64   64   "$SOURCE_PNG" --out "$ICONSET_DIR/icon_32x32@2x.png"   > /dev/null
sips -z 128  128  "$SOURCE_PNG" --out "$ICONSET_DIR/icon_128x128.png"    > /dev/null
sips -z 256  256  "$SOURCE_PNG" --out "$ICONSET_DIR/icon_128x128@2x.png" > /dev/null
sips -z 256  256  "$SOURCE_PNG" --out "$ICONSET_DIR/icon_256x256.png"    > /dev/null
sips -z 512  512  "$SOURCE_PNG" --out "$ICONSET_DIR/icon_256x256@2x.png" > /dev/null
sips -z 512  512  "$SOURCE_PNG" --out "$ICONSET_DIR/icon_512x512.png"    > /dev/null

iconutil -c icns "$ICONSET_DIR" -o "$ICNS_FILE"
rm -rf "$ICONSET_DIR"

echo "  ✓ Icon erstellt: $ICNS_FILE"

# -------------------------------------------------------
# 4. Altes Build aufräumen
# -------------------------------------------------------
echo ""
echo "→ Bereinige alte Build-Artefakte..."
rm -rf build/ dist/

# -------------------------------------------------------
# 5. PyInstaller-Build
# -------------------------------------------------------
echo ""
echo "→ Starte PyInstaller Build..."
echo "  (Das kann 5–15 Minuten dauern – PyTorch ist groß)"
echo ""

pyinstaller build_mac.spec

echo ""
echo "  ✓ Build abgeschlossen: $DIST_APP"

# -------------------------------------------------------
# 6. ZIP für AirDrop erstellen
# -------------------------------------------------------
echo ""
echo "→ Erstelle ZIP-Archiv für AirDrop..."

# ditto bewahrt macOS-Metadaten und Ausführbarkeit
ditto -c -k --keepParent "$DIST_APP" "$DIST_ZIP"

ZIP_SIZE=$(du -sh "$DIST_ZIP" | cut -f1)
APP_SIZE=$(du -sh "$DIST_APP" | cut -f1)

echo "  ✓ ZIP erstellt: $DIST_ZIP ($ZIP_SIZE)"

# -------------------------------------------------------
# 7. Fertig
# -------------------------------------------------------
echo ""
echo "========================================"
echo "  BUILD ERFOLGREICH"
echo "========================================"
echo ""
echo "App-Bundle:  $DIST_APP  ($APP_SIZE)"
echo "ZIP (AirDrop): $DIST_ZIP  ($ZIP_SIZE)"
echo ""
echo "Weitergabe via AirDrop:"
echo "  → '$DIST_ZIP' per AirDrop ans Ziel-MacBook senden"
echo "  → ZIP entpacken → AI-Regie.app in Programme oder auf Schreibtisch legen"
echo "  → Beim ersten Start: Rechtsklick → 'Öffnen' (Gatekeeper-Bypass)"
echo ""
