#!/usr/bin/env bash
# Startet AI-Regie im macOS venv

VENV_DIR=".venv"

if [ ! -d "$VENV_DIR" ]; then
    echo "Virtuelle Umgebung nicht gefunden."
    echo "Bitte zuerst Setup ausführen: ./setup_mac.sh"
    exit 1
fi

source "$VENV_DIR/bin/activate"
python3 main.py
