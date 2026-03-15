#!/usr/bin/env bash
# Build-Skript für Intel-Macs (x86_64 / Core i7)
# Läuft auf Apple Silicon via Rosetta 2 – erzeugt eine x86_64-.app
#
# Was dieses Skript tut:
#   1. Python 3.11 (Universal2) von Python.org installieren
#   2. x86_64-venv anlegen (.venv-intel)
#   3. Pakete im x86_64-Modus installieren
#   4. PyInstaller-Build für x86_64
#   5. ZIP für AirDrop erstellen

set -e

VENV_DIR=".venv-intel"
PYTHON_ORG_VERSION="3.11.9"
PYTHON_PKG_URL="https://www.python.org/ftp/python/${PYTHON_ORG_VERSION}/python-${PYTHON_ORG_VERSION}-macos11.pkg"
PYTHON_PKG_TMP="$HOME/Downloads/python-${PYTHON_ORG_VERSION}-macos11.pkg"
PYTHON_ORG_BIN="/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11"

DIST_APP="dist/AI-Regie-Intel.app"
DIST_ZIP="dist/AI-Regie-Intel-mac.zip"

echo "========================================"
echo "  AI-Regie – Build für Intel Mac (x86_64)"
echo "========================================"
echo ""

# -------------------------------------------------------
# 1. Python 3.11 Universal2 prüfen oder installieren
# -------------------------------------------------------
echo "→ Prüfe Python 3.11 (Universal2 / Python.org)..."

if [ -f "$PYTHON_ORG_BIN" ]; then
    ARCH_CHECK=$(arch -x86_64 "$PYTHON_ORG_BIN" -c "import platform; print(platform.machine())" 2>/dev/null)
    if [ "$ARCH_CHECK" = "x86_64" ]; then
        echo "  ✓ Python.org Python 3.11 Universal2 gefunden"
    else
        echo "  ✗ Python unter $PYTHON_ORG_BIN ist nicht x86_64-fähig"
        echo "    Bitte Python 3.11 von https://python.org neu installieren"
        exit 1
    fi
else
    echo ""
    echo "  Python 3.11 (Universal2) von python.org wird benötigt."
    echo ""

    if [ ! -f "$PYTHON_PKG_TMP" ]; then
        echo "  Lade Installer herunter ($PYTHON_PKG_URL)..."
        curl -L --progress-bar "$PYTHON_PKG_URL" -o "$PYTHON_PKG_TMP"
        echo ""
    fi

    echo "  ╔══════════════════════════════════════════════════════╗"
    echo "  ║  AKTION ERFORDERLICH                                 ║"
    echo "  ║                                                      ║"
    echo "  ║  Der macOS-Installer wird jetzt geöffnet.            ║"
    echo "  ║  Bitte Python 3.11 installieren (Durchklicken),      ║"
    echo "  ║  danach dieses Skript erneut ausführen:              ║"
    echo "  ║                                                      ║"
    echo "  ║    ./build_mac_intel.sh                              ║"
    echo "  ╚══════════════════════════════════════════════════════╝"
    echo ""
    open "$PYTHON_PKG_TMP"
    exit 0
fi

echo "  Python: $(arch -x86_64 "$PYTHON_ORG_BIN" --version)"

# -------------------------------------------------------
# 2. x86_64-venv anlegen
# -------------------------------------------------------
echo ""
echo "→ Erstelle x86_64-venv in '$VENV_DIR'..."

if [ -d "$VENV_DIR" ]; then
    echo "  ℹ  '$VENV_DIR' existiert bereits – überspringe."
else
    arch -x86_64 "$PYTHON_ORG_BIN" -m venv "$VENV_DIR"
    echo "  ✓ x86_64-venv erstellt"
fi

# -------------------------------------------------------
# 3. Pakete im x86_64-Modus installieren
# -------------------------------------------------------
echo ""
echo "→ Installiere Abhängigkeiten im x86_64-Modus..."
echo "  (Das kann 5–10 Minuten dauern – PyTorch ist groß)"
echo ""

arch -x86_64 /bin/bash -c "
    source '$VENV_DIR/bin/activate'
    pip install --upgrade pip --quiet
    pip install -r requirements-mac.txt
    pip install pyinstaller --quiet
"

echo ""
echo "  ✓ Pakete installiert"

# Prüfen ob alles wirklich x86_64 ist
echo ""
echo "→ Verifiziere Architektur der installierten Pakete..."
TORCH_ARCH=$(arch -x86_64 "$VENV_DIR/bin/python3" -c "import torch; print(torch.__version__)" 2>/dev/null)
echo "  ✓ PyTorch $TORCH_ARCH im x86_64-Modus geladen"

# -------------------------------------------------------
# 4. App-Icon: PNG → ICNS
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
echo "  ✓ Icon: $ICNS_FILE"

# -------------------------------------------------------
# 5. Altes Build aufräumen (nur Intel-Artefakte)
# -------------------------------------------------------
echo ""
echo "→ Bereinige alte Intel-Build-Artefakte..."
rm -rf build/
rm -rf "dist/AI-Regie-Intel.app"
rm -f  "dist/AI-Regie-Intel-mac.zip"

# -------------------------------------------------------
# 6. PyInstaller-Build im x86_64-Modus
# -------------------------------------------------------
echo ""
echo "→ Starte PyInstaller Build (x86_64)..."
echo "  (Das kann 5–15 Minuten dauern)"
echo ""

arch -x86_64 /bin/bash -c "
    source '$VENV_DIR/bin/activate'
    pyinstaller build_mac_intel.spec --noconfirm
"

echo ""
echo "  ✓ Build abgeschlossen: $DIST_APP"

# -------------------------------------------------------
# 7. Architektur des Build verifizieren
# -------------------------------------------------------
echo ""
echo "→ Verifiziere Build-Architektur..."
MAIN_BIN=$(find "$DIST_APP/Contents/MacOS" -name "AI-Regie" -type f | head -1)
if [ -n "$MAIN_BIN" ]; then
    BUILT_ARCH=$(lipo -info "$MAIN_BIN" 2>/dev/null | grep -o 'x86_64\|arm64\|universal' | head -1)
    echo "  ✓ Executable-Architektur: $BUILT_ARCH"
else
    echo "  ⚠  Executable nicht gefunden – Build prüfen"
fi

# -------------------------------------------------------
# 8. ZIP für AirDrop erstellen
# -------------------------------------------------------
echo ""
echo "→ Erstelle ZIP-Archiv für AirDrop..."
ditto -c -k --keepParent "$DIST_APP" "$DIST_ZIP"

ZIP_SIZE=$(du -sh "$DIST_ZIP" | cut -f1)
APP_SIZE=$(du -sh "$DIST_APP" | cut -f1)

echo "  ✓ ZIP erstellt: $DIST_ZIP ($ZIP_SIZE)"

# -------------------------------------------------------
# 9. Fertig
# -------------------------------------------------------
echo ""
echo "========================================"
echo "  BUILD FÜR INTEL ERFOLGREICH"
echo "========================================"
echo ""
echo "App-Bundle:    $DIST_APP  ($APP_SIZE)"
echo "ZIP (AirDrop): $DIST_ZIP  ($ZIP_SIZE)"
echo ""
echo "Weitergabe via AirDrop:"
echo "  → '$DIST_ZIP' per AirDrop ans Intel-MacBook senden"
echo "  → ZIP entpacken → AI-Regie-Intel.app öffnen"
echo "  → Beim ersten Start: Rechtsklick → 'Öffnen' (Gatekeeper-Bypass)"
echo ""
