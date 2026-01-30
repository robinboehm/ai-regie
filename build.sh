#!/usr/bin/env bash
# Build-Skript für macOS und Linux (PyInstaller)
# Windows: build.bat verwenden

set -e

echo "========================================"
echo "Building AI-Regie (macOS/Linux)"
echo "========================================"

pyinstaller build.spec

if [ $? -ne 0 ]; then
    echo ""
    echo "FEHLER: PyInstaller Build fehlgeschlagen!"
    exit 1
fi

echo ""
echo "========================================"
echo "Kopiere Data und Models..."
echo "========================================"

python3 post_build.py

if [ $? -ne 0 ]; then
    echo ""
    echo "FEHLER beim Post-Build!"
    exit 1
fi

echo ""
echo "========================================"
echo "BUILD ERFOLGREICH"
echo "========================================"
echo ""
echo "Ausgabe: dist/AI-Regie/"
echo ""
