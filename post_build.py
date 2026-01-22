#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Post-Build-Script: Kopiert Data und Models Ordner neben die erstellte main.exe
Wird nach pyinstaller build.spec ausgeführt.
"""

import os
import shutil
import sys

def post_build():
    """Kopiert Data und Models Ordner neben die erstellte .exe"""
    # Finde das Projektverzeichnis (wo build.spec liegt)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    dist_dir = os.path.join(script_dir, 'dist')
    exe_path = os.path.join(dist_dir, 'main.exe')
    
    if not os.path.exists(exe_path):
        print(f"FEHLER: main.exe nicht gefunden in {exe_path}")
        return False
    
    exe_dir = os.path.dirname(exe_path)
    print(f"Zielverzeichnis: {exe_dir}")
    
    # Kopiere Data-Ordner
    src_data = os.path.join(script_dir, 'Data')
    dst_data = os.path.join(exe_dir, 'Data')
    if os.path.exists(src_data):
        if os.path.exists(dst_data):
            print(f"Lösche vorhandenen Data-Ordner: {dst_data}")
            shutil.rmtree(dst_data)
        print(f"Kopiere Data-Ordner von {src_data} nach {dst_data}")
        shutil.copytree(src_data, dst_data)
        print(f"✓ Data-Ordner erfolgreich kopiert")
    else:
        print(f"WARNUNG: Data-Ordner nicht gefunden: {src_data}")
    
    # Kopiere Models-Ordner
    src_models = os.path.join(script_dir, 'Models')
    dst_models = os.path.join(exe_dir, 'Models')
    if os.path.exists(src_models):
        if os.path.exists(dst_models):
            print(f"Lösche vorhandenen Models-Ordner: {dst_models}")
            shutil.rmtree(dst_models)
        print(f"Kopiere Models-Ordner von {src_models} nach {dst_models}")
        shutil.copytree(src_models, dst_models)
        print(f"✓ Models-Ordner erfolgreich kopiert")
    else:
        print(f"WARNUNG: Models-Ordner nicht gefunden: {src_models}")
    
    print("\n✓ Post-Build abgeschlossen!")
    print(f"Die main.exe befindet sich in: {exe_path}")
    print(f"Data- und Models-Ordner wurden neben die .exe kopiert.")
    return True

if __name__ == '__main__':
    success = post_build()
    sys.exit(0 if success else 1)
