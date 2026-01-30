# ui_camera.py - Kamera-Setup-Fenster

# -------------------
# Imports
# -------------------
import tkinter as tk
from tkinter import ttk
import threading
import subprocess
import re
import cv2
from PIL import Image, ImageTk
import importlib.util
import os
import platform
import warnings
import contextlib

# Import Logger und LogType
try:
    from service_logger import log, LogType
except ImportError:
    # Fallback falls service_logger nicht verfügbar
    import importlib.util
    from var_constants import resource_path
    _log_types_path = resource_path("var_log-types.py")
    spec = importlib.util.spec_from_file_location("var_log_types", _log_types_path)
    var_log_types = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(var_log_types)
    LogType = var_log_types.LogType
    # Fallback log-Funktion
    def log(msg, log_type=LogType.SYSTEM):
        print(f"[{log_type.value}]: {msg}")

# Import Config-Funktionen
try:
    from service_utils import load_config, save_config
except ImportError:
    # Fallback falls service_utils nicht verfügbar
    def load_config():
        return {}
    def save_config(cfg):
        pass

# -------------------
# Programmstart
# -------------------
@contextlib.contextmanager
def SuppressStderr():
    """Context Manager zum Unterdrücken von stderr-Ausgaben."""
    import sys
    try:
        # Öffne devnull für Dateideskriptor-Umleitung
        devnull_fd = os.open(os.devnull, os.O_WRONLY)
        old_stderr_fd = os.dup(sys.stderr.fileno())
        old_stderr = sys.stderr
        
        # Umleiten auf beiden Ebenen
        os.dup2(devnull_fd, sys.stderr.fileno())
        sys.stderr = open(os.devnull, 'w')
        
        try:
            yield
        finally:
            # Wiederherstellen
            os.dup2(old_stderr_fd, sys.stderr.fileno())
            os.close(old_stderr_fd)
            os.close(devnull_fd)
            sys.stderr.close()
            sys.stderr = old_stderr
    except:
        yield

def detect_backend(name_or_index):
    """OpenCV-Backend je nach OS und Gerätename/Index (plattformabhängig)."""
    sys_name = platform.system()
    if sys_name == "Windows":
        name = (str(name_or_index)).lower()
        virtual = ["obs", "virtual", "logi", "snap", "capture"]
        if any(v in name for v in virtual):
            return cv2.CAP_MSMF
        return cv2.CAP_DSHOW
    if sys_name == "Darwin":
        return cv2.CAP_AVFOUNDATION
    return cv2.CAP_V4L2  # Linux


class CameraSetupWindow(tk.Toplevel):

    def __init__(self, master, on_camera_selected=None, on_camera_removed=None):
        super().__init__(master)
        self.title("Kamera-Einstellungen")
        self.attributes("-topmost", True)
        self.resizable(False, False)

        self.master = master
        self.on_camera_selected = on_camera_selected
        self.on_camera_removed = on_camera_removed

        self.devices = []
        self.preview_running = False

        self.status = tk.Label(self, text="Noch nichts passiert")
        self.status.pack(fill="x", pady=5, anchor="w", padx=5)

        self.device_var = tk.StringVar()
        self.dropdown = ttk.Combobox(self, textvariable=self.device_var, state="readonly")
        self.dropdown.pack(fill="x", padx=20, pady=5)
        self.dropdown.bind("<<ComboboxSelected>>", self.on_select)

        self.canvas = tk.Canvas(self, width=640, height=360, bg="black")
        self.canvas.pack(pady=10)

        btm = tk.Frame(self)
        btm.pack(fill="x", pady=10)
        tk.Button(btm, text="Kamerainputs suchen", command=self.search_devices).pack(side="left", padx=10)
        tk.Button(btm, text="Lade gewählten Input", command=self.add_camera).pack(side="left", padx=10)
        tk.Button(btm, text="Input entfernen", command=self.remove_camera).pack(side="left", padx=10)
        tk.Button(btm, text="Schließen", command=self.on_close).pack(side="right", padx=10)

        # OpenCV Warnungen unterdrücken
        try:
            cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        except:
            pass
        
        # Python warnings für OpenCV unterdrücken
        warnings.filterwarnings('ignore', category=UserWarning, module='cv2')
        os.environ['OPENCV_LOG_LEVEL'] = 'ERROR'
        
        # Fenstergröße automatisch an Inhalt anpassen
        self.update_idletasks()
        
        # Automatisch Kameras suchen beim Öffnen
        self.search_devices()

    def log(self, msg):
        """Loggt eine Nachricht über den globalen Logger."""
        log(msg, LogType.SYSTEM)

    # ------------------------------------------------------------
    # Gerätesuche
    # ------------------------------------------------------------
    def search_devices(self):
        self.status.config(text="Suche Kameras…")
        self.log("Kamerasuche gestartet…")
        self.dropdown["values"] = []

        threading.Thread(target=self._search_worker, daemon=True).start()


    def _search_worker(self):
        devices = []
        sys_name = platform.system()
        backend = cv2.CAP_DSHOW if sys_name == "Windows" else (
            cv2.CAP_AVFOUNDATION if sys_name == "Darwin" else cv2.CAP_V4L2
        )

        # FFmpeg: Geräteliste je nach OS
        if sys_name == "Windows":
            for name in self._get_dshow_devices():
                be = detect_backend(name)
                devices.append((name, f"video={name}", be))
        elif sys_name == "Darwin":
            for name, idx, be in self._get_avfoundation_devices():
                devices.append((name, idx, be))
        else:
            for name, idx, be in self._get_v4l2_devices():
                devices.append((name, idx, be))

        # OpenCV Index (alle Plattformen)
        with SuppressStderr():
            for idx in range(6):
                if self._opencv_index_ok(idx):
                    name = f"Kamera {idx}"
                    devices.append((name, idx, backend))
                    self.log(f"Gefunden (opencv index): Kamera {idx}")

        self.after(0, lambda: self._devices_ready(devices))


    def _get_dshow_devices(self):
        """Nur Windows: DirectShow-Geräte via FFmpeg."""
        try:
            cmd = ["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
            out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, universal_newlines=True)
            names = re.findall(r'"(.*?)"', out)
            devices = []
            for n in names:
                if n.lower().startswith("@"):
                    continue
                if "microphone" in n.lower():
                    continue
                devices.append(n)
                self.log(f"Gefunden (dshow): {n}")
            return devices
        except Exception as e:
            self.log(f"Fehler bei FFmpeg Liste: {e}")
            return []

    def _get_avfoundation_devices(self):
        """macOS: AVFoundation-Geräte via FFmpeg. Yield (name, index, backend)."""
        try:
            cmd = ["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "avfoundation", "-i", ""]
            out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, universal_newlines=True)
            for line in out.splitlines():
                if "AVFoundation video" in line or ("AVFoundation" in line and "video" in line.lower()):
                    m = re.search(r'\[(\d+)\]', line)
                    if m:
                        idx = int(m.group(1))
                        name = f"AVFoundation Kamera {idx}"
                        self.log(f"Gefunden (avfoundation): {name}")
                        yield name, idx, cv2.CAP_AVFOUNDATION
        except Exception as e:
            self.log(f"Fehler bei FFmpeg avfoundation: {e}")

    def _get_v4l2_devices(self):
        """Linux: v4l2-Geräte via FFmpeg. Yield (name, index, backend)."""
        try:
            cmd = ["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "v4l2", "-i", ""]
            out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, universal_newlines=True)
            for m in re.finditer(r'"/dev/video(\d+)"', out):
                dev_id = int(m.group(1))
                name = f"Video {dev_id}"
                self.log(f"Gefunden (v4l2): {name}")
                yield name, dev_id, cv2.CAP_V4L2
        except Exception as e:
            self.log(f"Fehler bei FFmpeg v4l2: {e}")

    def _opencv_index_ok(self, idx):
        """Prüft OpenCV-Kamera-Index (Backend je nach OS)."""
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else (
            cv2.CAP_AVFOUNDATION if platform.system() == "Darwin" else cv2.CAP_V4L2
        )
        try:
            cap = cv2.VideoCapture(idx, backend)
            if not cap.isOpened():
                return False
            ret, _ = cap.read()
            cap.release()
            return ret
        except Exception:
            return False


    # ------------------------------------------------------------
    # Geräte bereit
    # ------------------------------------------------------------
    def _devices_ready(self, devices):
        if not devices:
            self.status.config(text="Keine Kameras gefunden.")
            return

        self.status.config(text=f"{len(devices)} Kameras gefunden.")
        self.devices = devices
        names = [d[0] for d in devices]
        self.dropdown["values"] = names
        self.device_var.set(names[0])

        # Preview starten (Snapshot)
        self.preview_snapshot(*devices[0])


    # ------------------------------------------------------------
    # Auswahl im Dropdown
    # ------------------------------------------------------------
    def on_select(self, event=None):
        name = self.device_var.get()
        for dev_name, src, be in self.devices:
            if dev_name == name:
                self.preview_snapshot(dev_name, src, be)
                return


    # ------------------------------------------------------------
    # Snapshot-Vorschau (kein permanentes Capture!)
    # ------------------------------------------------------------
    def preview_snapshot(self, name, source, backend):

        self.status.config(text=f"Snapshot von {name} wird geladen…")

        def worker():
            try:
                with SuppressStderr():
                    cap = cv2.VideoCapture(source, backend)
                    ret, frame = cap.read()
                    cap.release()

                if not ret:
                    self.log(f"Snapshot fehlgeschlagen: {name}")
                    img = None
                else:
                    img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            except Exception as e:
                self.log(f"Snapshot Fehler: {e}")
                img = None

            self.after(0, lambda: self._draw_snapshot(img))

        threading.Thread(target=worker, daemon=True).start()


    def _draw_snapshot(self, img):
        if img is None:
            self.status.config(text="Keine Vorschau möglich.")
            return

        imgtk = ImageTk.PhotoImage(Image.fromarray(img).resize((640, 360)))
        self.canvas.imgtk = imgtk
        self.canvas.create_image(0, 0, anchor="nw", image=imgtk)
        self.status.config(text="Vorschau fertig.")


    # ------------------------------------------------------------
    # Kamera übernehmen
    # ------------------------------------------------------------
    def add_camera(self):
        name = self.device_var.get()

        for dev_name, src, backend in self.devices:
            if dev_name == name:
                self.log(f"Kamera wird eingebunden: {name}")
                
                # Speichere Kamera-Name in Config
                try:
                    config = load_config()
                    if "camera" not in config:
                        config["camera"] = {}
                    config["camera"]["last_connected"] = name
                    save_config(config)
                    self.log(f"Kamera-Name '{name}' wurde in Config gespeichert")
                except Exception as e:
                    self.log(f"Fehler beim Speichern des Kamera-Namens in Config: {e}")
                
                self.on_camera_selected(src, backend)
                # Log-Eintrag wird bereits durch self.log() erstellt
                return


    def remove_camera(self):
        self.on_camera_removed()
        self.log("Kamera wurde entfernt.")


    # ------------------------------------------------------------
    def on_close(self):
        # KEIN stop_preview() → KEINE Kamera wird geschlossen!
        self.destroy()


# ui_camera.py - Ende 