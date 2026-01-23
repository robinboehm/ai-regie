# post_build.py - Post-Build-Script für PyInstaller
import shutil
import os

DIST_DIR = os.path.join("dist", "AI-Regie")

DATA_SRC = "Data"
MODELS_SRC = "Models"

DATA_DST = os.path.join(DIST_DIR, "Data")
MODELS_DST = os.path.join(DIST_DIR, "Models")

def copy_folder(src, dst):
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)

if __name__ == "__main__":
    print("Kopiere Data...")
    copy_folder(DATA_SRC, DATA_DST)

    print("Kopiere Models...")
    copy_folder(MODELS_SRC, MODELS_DST)

    print("Post-Build abgeschlossen.")
# post_build.py - Ende