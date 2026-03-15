#!/usr/bin/env bash
# Setup-Skript für macOS
# Installiert Python 3.11, erstellt ein venv und installiert alle Abhängigkeiten

set -e

PYTHON_BIN=""
VENV_DIR=".venv"

echo "========================================"
echo "  AI-Regie – macOS Setup"
echo "========================================"
echo ""

# -------------------------------------------------------
# 1. Python 3.11 suchen oder installieren
# -------------------------------------------------------
echo "→ Suche Python 3.11..."

if command -v python3.11 &>/dev/null; then
    PYTHON_BIN="python3.11"
    echo "  ✓ python3.11 gefunden: $(python3.11 --version)"
else
    if ! command -v brew &>/dev/null; then
        echo ""
        echo "FEHLER: Homebrew nicht gefunden."
        echo "Bitte installiere Homebrew: https://brew.sh"
        echo "  /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
        exit 1
    fi

    echo "  Python 3.11 nicht gefunden – installiere via Homebrew..."
    brew install python@3.11 python-tk@3.11

    if command -v python3.11 &>/dev/null; then
        PYTHON_BIN="python3.11"
    else
        # Homebrew-Pfad direkt prüfen (Apple Silicon)
        BREW_PYTHON="/opt/homebrew/bin/python3.11"
        if [ -f "$BREW_PYTHON" ]; then
            PYTHON_BIN="$BREW_PYTHON"
        else
            echo "FEHLER: python3.11 konnte nicht gefunden werden."
            exit 1
        fi
    fi
    echo "  ✓ $($PYTHON_BIN --version) installiert"
fi

# -------------------------------------------------------
# 2. Virtuelles Environment erstellen
# -------------------------------------------------------
echo ""
echo "→ Erstelle virtuelles Environment in '$VENV_DIR'..."

if [ -d "$VENV_DIR" ]; then
    echo "  ℹ  '$VENV_DIR' existiert bereits – überspringe."
else
    $PYTHON_BIN -m venv "$VENV_DIR"
    echo "  ✓ venv erstellt"
fi

# venv aktivieren
source "$VENV_DIR/bin/activate"

# -------------------------------------------------------
# 3. pip aktualisieren
# -------------------------------------------------------
echo ""
echo "→ Aktualisiere pip..."
pip install --upgrade pip --quiet

# -------------------------------------------------------
# 4. Abhängigkeiten installieren
# -------------------------------------------------------
echo ""
echo "→ Installiere Abhängigkeiten aus requirements-mac.txt..."
echo "  (Das kann einige Minuten dauern – PyTorch ist groß)"
echo ""

pip install -r requirements-mac.txt

echo ""
echo "  ✓ Alle Pakete installiert"

# -------------------------------------------------------
# 5. Tkinter prüfen (wird für die UI benötigt)
# -------------------------------------------------------
echo ""
echo "→ Prüfe Tkinter..."
if python3 -c "import tkinter" &>/dev/null; then
    echo "  ✓ Tkinter verfügbar"
else
    echo "  Tkinter fehlt – installiere python-tk@3.11..."
    brew install python-tk@3.11
    if python3 -c "import tkinter" &>/dev/null; then
        echo "  ✓ Tkinter installiert"
    else
        echo "  ⚠  Tkinter konnte nicht installiert werden – UI wird nicht starten"
    fi
fi

# -------------------------------------------------------
# 6. MPS-Verfügbarkeit prüfen
# -------------------------------------------------------
echo ""
echo "→ Prüfe GPU-Unterstützung (MPS)..."
python3 - <<'PYEOF'
import torch
if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
    print("  ✓ Apple MPS (Metal GPU) verfügbar – nutze GPU-Beschleunigung")
else:
    print("  ℹ  MPS nicht verfügbar – nutze CPU (nur Intel-Macs oder älteres macOS)")
PYEOF

# -------------------------------------------------------
# 7. Erforderliche System-Tools prüfen
# -------------------------------------------------------
echo ""
echo "→ Prüfe System-Abhängigkeiten..."

# FFmpeg
if command -v ffmpeg &>/dev/null; then
    echo "  ✓ FFmpeg gefunden"
else
    echo "  ⚠  FFmpeg nicht gefunden – wird für Kamera-Erkennung benötigt"
    echo "     Installiere mit: brew install ffmpeg"
fi

# OBS
if [ -d "/Applications/OBS.app" ]; then
    echo "  ✓ OBS Studio gefunden (/Applications/OBS.app)"
else
    echo "  ⚠  OBS Studio nicht gefunden – für Regie-Steuerung benötigt"
    echo "     Lade herunter: https://obsproject.com/"
fi

# -------------------------------------------------------
# 8. Fertig
# -------------------------------------------------------
echo ""
echo "========================================"
echo "  SETUP ABGESCHLOSSEN"
echo "========================================"
echo ""
echo "Programm starten:"
echo ""
echo "  source $VENV_DIR/bin/activate"
echo "  python3 main.py"
echo ""
echo "Oder direkt mit dem run_mac.sh Skript:"
echo ""
echo "  ./run_mac.sh"
echo ""
