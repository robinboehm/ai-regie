# ui_main.py - Hauptfenster

# imports
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from ui_obs import open_obs_settings
from ui_camera import CameraSetupWindow, SuppressStderr, detect_backend
from service_obs_controller import OBSController
from service_utils import load_config, save_config
from service_f1_yolo import YOLOWorker
from service_f2_frame_filter import FrameFilter
from service_f3_spielsituation import SpielsituationenDetector
from service_f4_regie import RegieController
from service_logger import Logger, LogType, set_global_logger
from var_constants import resource_path
import cv2
from PIL import Image, ImageTk
import threading
import platform
import queue
from collections import deque
import os
import glob
import subprocess
import re
import time

# Start Variablen
CANVAS_BG = "#4a4a4a"
CANVAS_HEIGHT = 374  # 312 * 1.2 = 374.4 ≈ 374 (weitere 20% höher)

# -------------------------
# Plattform-Hilfen (Windows / macOS / Linux)
# -------------------------
def _get_obs_paths():
    """Liefert (exe_path, working_dir) für OBS je nach Betriebssystem."""
    sys_name = platform.system()
    if sys_name == "Windows":
        exe = r"C:\Program Files\obs-studio\bin\64bit\obs64.exe"
        cwd = r"C:\Program Files\obs-studio\bin\64bit"
        return exe, cwd
    if sys_name == "Darwin":  # macOS
        # OBS.app Bundle
        exe = "/Applications/OBS.app/Contents/MacOS/OBS"
        if os.path.isfile(exe):
            return exe, "/Applications/OBS.app/Contents/MacOS"
        return "OBS", None  # Fallback: Aufruf über PATH
    # Linux
    for candidate in ["/usr/bin/obs", "obs"]:
        if candidate == "obs" or os.path.isfile(candidate):
            return candidate, None
    return "obs", None

def _get_opencv_camera_backend():
    """OpenCV-Backend für Kamera je nach OS (für Index-basierte Suche)."""
    if platform.system() == "Windows":
        return cv2.CAP_DSHOW
    if platform.system() == "Darwin":
        return cv2.CAP_AVFOUNDATION
    return cv2.CAP_V4L2  # Linux

def _maximize_window_crossplatform(root):
    """Fenster maximieren (Windows: zoomed, macOS: zoomed, Linux: geometry)."""
    try:
        if platform.system() == "Linux":
            root.update_idletasks()
            w, h = root.winfo_screenwidth(), root.winfo_screenheight()
            root.geometry(f"{w}x{h}+0+0")
        else:
            root.state("zoomed")
    except Exception:
        pass

# Start Programm
class AppUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("OBS Game Director")
        _maximize_window_crossplatform(self.root)

        # -------------------------
        # Default-Werte (aus Mockup)
        # -------------------------
        self.var_obs_delay = tk.DoubleVar(value=5.0)
        self.var_obs_delay_source = tk.StringVar(value="ManyCam_Buffer")
        self.var_obs_delay_filter = tk.StringVar(value="delay-by-ai-regie")
        self.var_y_offset_homologation = tk.DoubleVar(value=10.0)

        self.var_ball_lost_bounce = tk.DoubleVar(value=0.5)
        self.var_area_detection_percentage = tk.DoubleVar(value=70.0)

        self.var_goal_wait = tk.DoubleVar(value=3.5)
        self.var_timeout_wait = tk.DoubleVar(value=20.0)
        self.var_game_end_wait = tk.DoubleVar(value=120.0)

        self.var_recab_time = tk.DoubleVar(value=2.0)
        
        # Regie-Parameter
        self.var_closeup_percentage = tk.DoubleVar(value=60.0)
        self.var_faces_percentage = tk.DoubleVar(value=65.0)
        self.var_faces_duration = tk.DoubleVar(value=3.0)

        # OBS Controller Referenz (wird später gesetzt)
        self.obs_controller = None
        
        # Status-Licht Referenzen
        self.status_lights = {}
        
        # Video-Capture für Original Input
        self.video_capture = None
        self.video_running = False
        self.canvases = {}  # Speichert Canvas-Referenzen
        
        # AI-Modell Auswahl
        self.var_model_selection = tk.StringVar()

        # Inference Mode Auswahl (CPU/GPU)
        self.var_inference_mode = tk.StringVar(value="cpu")  # "cpu" | "gpu"
        self._effective_inference_backend = "cpu"  # "cpu" | "cuda" | "directml" | "mps"
        self._effective_inference_device = None  # kann str/obj sein, je nach Backend
        
        # YOLO Worker
        self.yolo_worker = None

        # Inferenz-Queue / Performance-Stats
        self._infer_queue = None
        self._infer_thread = None
        self._infer_running = False

        self._perf_window_s = 10.0
        self._perf_lock = threading.Lock()
        self._processed_ts = deque()
        self._dropped_ts = deque()
        self._inference_ms = deque()  # (timestamp, ms)
        self._perf_update_job = None

        # Debounce-Job: OBS Render-Delay bei Änderung an OBS senden
        self._obs_delay_apply_job = None
        
        # Frame Filter (für Multiball-Erkennung über mehrere Frames)
        # Initialisiere mit Standardwerten, werden beim Laden der Settings aktualisiert
        self.frame_filter = FrameFilter(
            status_callback=self._on_multiball_status_changed,
            area_detection_time=0.5,
            area_detection_threshold=0.70
        )
        
        # Spielsituationen Detector
        # Initialisiere mit Standardwerten, werden beim Laden der Settings aktualisiert
        self.spielsituationen_detector = SpielsituationenDetector(
            threshold_goal_ball_lost=3.5,
            threshold_ball_lost=20.0,
            threshold_game_end=120.0
        )
        
        # Regie Controller
        # Initialisiere mit Standardwerten, werden beim Laden der Settings aktualisiert
        self.regie_controller = RegieController(
            obs_controller=None,  # Wird später gesetzt
            closeup_percentage=60.0,
            faces_percentage=65.0,
            faces_duration=3.0
        )
        
        # Logger
        self.logger = Logger(ui_callback=self._add_log_entry)
        # Setze globalen Logger, damit alle Module darauf zugreifen können
        set_global_logger(self.logger)

        self._build_ui()
        
        # Initialer Log-Eintrag
        self.logger.log("User Interface ist gestartet. Guten Tag, wir können loslegen!", LogType.SYSTEM)
        
        # Lade Einstellungen beim Start
        self.load_settings()
        
        # Starte periodische Statusprüfung
        self._check_obs_status()
        
        # Starte periodische Verbindungsüberwachung
        self._last_obs_connection_state = False
        self._monitor_obs_connection()
        
        # Starte periodische Verbindungsüberwachung
        self._last_obs_connection_state = False
        self._monitor_obs_connection()
        
        # Führe Autoconnect beim Programmstart aus (nach kurzer Verzögerung, damit UI vollständig geladen ist)
        self.root.after(1000, self.auto_connect_obs)  # 1 Sekunde Delay

        self.root.protocol("WM_DELETE_WINDOW", self.on_exit)

    def run(self):
        self.root.mainloop()
    
    def _check_obs_status(self):
        """Prüft periodisch den OBS-Verbindungsstatus und aktualisiert die Anzeige."""
        if self.obs_controller:
            # Prüfe, ob die Verbindung noch aktiv ist
            try:
                # Versuche eine einfache Anfrage, um zu prüfen, ob die Verbindung noch besteht
                if hasattr(self.obs_controller, 'ws') and self.obs_controller.ws:
                    # Prüfe den aktuellen Status
                    is_connected = self.obs_controller.connected
                    self.update_obs_status(is_connected)
                else:
                    self.update_obs_status(False)
            except:
                # Bei Fehler als nicht verbunden markieren
                self.update_obs_status(False)
        else:
            self.update_obs_status(False)
        
        # Nächste Prüfung in 2 Sekunden
        self.root.after(2000, self._check_obs_status)
    
    def _monitor_obs_connection(self):
        """Überwacht die OBS-Verbindung und meldet Abbrüche im Log."""
        if self.obs_controller:
            try:
                # Prüfe, ob die Verbindung noch aktiv ist
                current_state = self.obs_controller.connected
                
                # Status-Anzeige aktualisieren
                self.update_obs_status(current_state)
                
                # Wenn sich der Verbindungsstatus geändert hat
                if hasattr(self, '_last_obs_connection_state'):
                    if self._last_obs_connection_state and not current_state:
                        # Verbindung wurde unterbrochen
                        from service_logger import log, LogType
                        log("⚠️ OBS-Websocket-Verbindung wurde unterbrochen.", LogType.OBS)
                    elif not self._last_obs_connection_state and current_state:
                        # Verbindung wurde wiederhergestellt
                        from service_logger import log, LogType
                        log("✅ OBS-Websocket-Verbindung wurde wiederhergestellt.", LogType.OBS)
                
                self._last_obs_connection_state = current_state
            except Exception as e:
                # Bei Fehler prüfen, ob Verbindung abgebrochen ist
                if hasattr(self, '_last_obs_connection_state') and self._last_obs_connection_state:
                    from service_logger import log, LogType
                    log(f"⚠️ OBS-Websocket-Verbindung wurde unterbrochen: {e}", LogType.OBS)
                    self._last_obs_connection_state = False
                # Status auf nicht verbunden setzen
                self.update_obs_status(False)
        else:
            # Kein Controller vorhanden
            if hasattr(self, '_last_obs_connection_state') and self._last_obs_connection_state:
                from service_logger import log, LogType
                log("⚠️ OBS-Websocket-Verbindung wurde getrennt.", LogType.OBS)
                self._last_obs_connection_state = False
            # Status auf nicht verbunden setzen
            self.update_obs_status(False)
        
        # Prüfe alle 3 Sekunden erneut
        self.root.after(3000, self._monitor_obs_connection)

    # -------------------------------------------------
    def _build_ui(self):
        self._build_settings()
        self._build_control_images()
        self._build_log_and_status()
        self._build_footer()

    # -------------------------------------------------
    # Einstellungen
    # -------------------------------------------------
    def _build_settings(self):
        frame = ttk.LabelFrame(self.root, text="Einstellungen", padding=10)
        frame.pack(fill="x", padx=10, pady=5)

        sections = {
            "Hauptparameter": [
                ("Main OBS Buffer / Delay [s]", self.var_obs_delay),
                ("OBS-Delay Quelle (Input-Name)", self.var_obs_delay_source, 28),
                ("OBS-Delay Filter (Name in OBS)", self.var_obs_delay_filter, 35),
                ("Y-Versatz Homolographie [cm]", self.var_y_offset_homologation)
            ],
            "Tweaks": [
                ("Bereichserkennung in [s]", self.var_ball_lost_bounce),
                ("Bereich in [%] der Frames erkannt", self.var_area_detection_percentage)
            ],
            "Entscheidungen": [
                ("Wartezeit Tor [s]", self.var_goal_wait),
                ("Wartezeit Timeout [s]", self.var_timeout_wait),
                ("Wartezeit Spielende [s]", self.var_game_end_wait)
            ],
            "Regie": [
                ("Recab-time [s]", self.var_recab_time),
                ("CloseUps für 3er-Reihe [%]", self.var_closeup_percentage),
                ("Gesichter nach Tor [%]", self.var_faces_percentage),
                ("Gesichter nach Tor [s]", self.var_faces_duration)
            ]
        }

        for title, entries in sections.items():
            lf = ttk.LabelFrame(frame, text=title, padding=8)
            lf.pack(side="left", fill="y", padx=8)

            for entry in entries:
                if len(entry) == 2:
                    label, var = entry
                    width = 8
                else:
                    label, var, width = entry
                self._labeled_entry(lf, label, var, width=width)
            
            # Spezielle Behandlung für "Hauptparameter": Dropdown für AI-Modelle hinzufügen
            if title == "Hauptparameter":
                self._add_model_dropdown(lf)
                self._add_inference_mode_radiobuttons(lf)
                # Bei Änderung des OBS-Delays (Sekunden) Wert an OBS senden (mit Debounce)
                self.var_obs_delay.trace_add("write", self._on_obs_delay_changed)

    def _labeled_entry(self, parent, label, var, width=8):
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=3)

        ttk.Entry(f, width=width, textvariable=var).pack(side="left")
        ttk.Label(f, text=label).pack(side="left", padx=6)
    
    def _add_model_dropdown(self, parent):
        """Fügt ein Dropdown für AI-Modell-Auswahl hinzu."""
        # Models-Ordner finden (PyInstaller-kompatibel)
        models_dir = resource_path("Models")
        
        # Alle .pt Dateien im Models-Ordner finden
        model_files = []
        if os.path.exists(models_dir):
            model_files = [f for f in os.listdir(models_dir) if f.endswith('.pt')]
            model_files.sort()
        
        # Standard-Modell setzen
        default_model = "FoosTracker_V003_20251118__YOLOv11__AI.pt"
        if default_model in model_files:
            self.var_model_selection.set(default_model)
        elif model_files:
            self.var_model_selection.set(model_files[0])
        
        # Dropdown erstellen
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=3)
        
        ttk.Label(f, text="AI-Modell:").pack(side="left", padx=6)
        model_dropdown = ttk.Combobox(f, textvariable=self.var_model_selection, 
                                       values=model_files, state="readonly", width=40)
        model_dropdown.pack(side="left", padx=6, fill="x", expand=True)
        model_dropdown.bind("<<ComboboxSelected>>", lambda e: self._on_model_changed())
        
        # Initiales Modell laden
        if self.var_model_selection.get():
            self._load_yolo_model()

    def _add_inference_mode_radiobuttons(self, parent):
        """Fügt Radiobuttons für CPU/GPU-Inferenz hinzu."""
        f = ttk.Frame(parent)
        f.pack(fill="x", pady=(6, 3))

        ttk.Label(f, text="Inference:").pack(side="left", padx=6)

        ttk.Radiobutton(
            f,
            text="Berechnung via CPU",
            value="cpu",
            variable=self.var_inference_mode,
            command=self._on_inference_mode_changed,
        ).pack(side="left", padx=6)

        ttk.Radiobutton(
            f,
            text="Berechnung via GPU",
            value="gpu",
            variable=self.var_inference_mode,
            command=self._on_inference_mode_changed,
        ).pack(side="left", padx=6)

    # -------------------------------------------------
    # Kontrollbilder
    # -------------------------------------------------
    def _build_control_images(self):
        frame = ttk.LabelFrame(self.root, text="Kontrollbilder", padding=10)
        frame.pack(fill="x", padx=10, pady=5)

        toolbar = ttk.Frame(frame)
        toolbar.pack(anchor="w", pady=5)

        self.anzeigen_in_ui_toggle = tk.BooleanVar(value=True)
        self.hauptfunktion_toggle = tk.BooleanVar(value=True)

        ttk.Checkbutton(
            toolbar,
            text="Show / hide Canvas",
            variable=self.anzeigen_in_ui_toggle
        ).pack(side="left", padx=5)

        ttk.Checkbutton(
            toolbar,
            text="Aktiviere / Deaktiviere AI-Regie",
            variable=self.hauptfunktion_toggle
        ).pack(side="left", padx=5)

        canvas_frame = ttk.Frame(frame)
        canvas_frame.pack(fill="x")

        configs = [
            "Original Input",
            "Kommentiert",
            "Homologation",
        ]

        for title in configs:
            self._canvas_block(canvas_frame, title)
        
        # Lade und zeige das Homologation-Bild
        self._load_homologation_image()

    def _canvas_block(self, parent, title):
        wrapper = ttk.Frame(parent)
        wrapper.pack(side="left", expand=True, fill="both", padx=6)

        ttk.Label(wrapper, text=title, font=("Arial", 10, "bold")).pack(pady=4)

        canvas = tk.Canvas(
            wrapper,
            height=CANVAS_HEIGHT,
            bg=CANVAS_BG,
            highlightthickness=1,
            highlightbackground="#2e2e2e"
        )
        canvas.pack(expand=True, fill="both")
        
        # Canvas-Referenz speichern
        self.canvases[title] = canvas
    
    def _load_homologation_image(self):
        """Lädt und zeigt das Homologation-Bild im entsprechenden Canvas an."""
        canvas = self.canvases.get("Homologation")
        if not canvas:
            return
        
        # Pfad zum Bild (PyInstaller-kompatibel)
        image_path = resource_path("Data/Tisch68zu111.png")
        
        if not os.path.exists(image_path):
            print(f"Warnung: Bild nicht gefunden: {image_path}")
            return
        
        try:
            # Bild laden
            img = Image.open(image_path)
            
            # Warte kurz, damit Canvas-Größe verfügbar ist
            self.root.update_idletasks()
            
            # Canvas-Größe ermitteln
            canvas_width = canvas.winfo_width()
            canvas_height = canvas.winfo_height()
            
            # Fallback auf CANVAS_HEIGHT wenn Größe noch nicht verfügbar
            if canvas_width <= 1:
                canvas_width = int(CANVAS_HEIGHT * (16/9))  # Standard-Seitenverhältnis
            if canvas_height <= 1:
                canvas_height = CANVAS_HEIGHT
            
            # Bild an Canvas-Größe anpassen (Seitenverhältnis beibehalten)
            img_width, img_height = img.size
            aspect_ratio = img_width / img_height
            canvas_aspect = canvas_width / canvas_height
            
            if aspect_ratio > canvas_aspect:
                # Bild ist breiter - an Breite anpassen
                new_width = canvas_width
                new_height = int(canvas_width / aspect_ratio)
            else:
                # Bild ist höher - an Höhe anpassen
                new_height = canvas_height
                new_width = int(canvas_height * aspect_ratio)
            
            img_resized = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            imgtk = ImageTk.PhotoImage(image=img_resized)
            
            # Bild im Canvas linksbündig anzeigen (mit Tag, damit es nicht gelöscht wird)
            canvas.create_image(0, canvas_height // 2, anchor="w", image=imgtk, tags="background")
            canvas.imgtk = imgtk  # Referenz behalten, damit das Bild nicht gelöscht wird
            
        except Exception as e:
            print(f"Fehler beim Laden des Homologation-Bildes: {e}")

    # -------------------------------------------------
    # Log + Status
    # -------------------------------------------------
    def _build_log_and_status(self):
        frame = ttk.Frame(self.root)
        frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        # Konfiguriere Zeile für volle Höhe
        frame.rowconfigure(0, weight=1)
        # Log-Bereich soll expandieren, Status-Bereich hat fixe Breite
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=0)  # Keine Expansion für Status-Bereich

        # -------------------------
        # Log-Bereich
        # -------------------------
        log_frame = ttk.LabelFrame(frame, text="Log", padding=5)
        log_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 5))

        # Log-Filter
        filter_bar = ttk.Frame(log_frame)
        filter_bar.pack(anchor="w", pady=(0, 5))

        self.log_system_toggle = tk.BooleanVar(value=True)
        self.log_detektion_toggle = tk.BooleanVar(value=True)
        self.log_bereich_toggle = tk.BooleanVar(value=True)
        self.log_spielsituation_toggle = tk.BooleanVar(value=True)
        self.log_regie_toggle = tk.BooleanVar(value=True)
        self.log_obs_toggle = tk.BooleanVar(value=True)
        self.log_debug_toggle = tk.BooleanVar(value=True)

        log_definitions = [
            ("System", self.log_system_toggle, LogType.SYSTEM),
            ("Detektion", self.log_detektion_toggle, LogType.DETEKTION),
            ("Bereich", self.log_bereich_toggle, LogType.BEREICH),
            ("Spielsituation", self.log_spielsituation_toggle, LogType.SPIELSITUATION),
            ("Regie", self.log_regie_toggle, LogType.REGIE),
            ("OBS", self.log_obs_toggle, LogType.OBS),
            ("Debug", self.log_debug_toggle, LogType.DEBUG),
        ]
        
        # Mapping für schnellen Zugriff
        self.log_type_toggles = {
            LogType.SYSTEM: self.log_system_toggle,
            LogType.DETEKTION: self.log_detektion_toggle,
            LogType.BEREICH: self.log_bereich_toggle,
            LogType.SPIELSITUATION: self.log_spielsituation_toggle,
            LogType.REGIE: self.log_regie_toggle,
            LogType.OBS: self.log_obs_toggle,
            LogType.DEBUG: self.log_debug_toggle,
        }

        for text, var, log_type in log_definitions:
            ttk.Checkbutton(
                filter_bar,
                text=text,
                variable=var
            ).pack(side="left", padx=4)

        # Clear Log und Save Log Buttons rechts neben den Checkboxen
        button_bar = ttk.Frame(filter_bar)
        button_bar.pack(side="right", padx=(10, 0))
        
        ttk.Button(
            button_bar,
            text="Clear Log",
            command=self.clear_log
        ).pack(side="left", padx=4)
        
        ttk.Button(
            button_bar,
            text="Save Log",
            command=self.save_log
        ).pack(side="left", padx=4)

        # -------------------------
        # Log-Textfeld (FEHLTE!)
        # -------------------------
        self.log_text = ScrolledText(
            log_frame,
            height=6,  # Reduziert von 8 auf 6, um Platz für größere Canvas zu schaffen
            wrap="word",
            state="disabled"
        )
        self.log_text.pack(fill="both", expand=True)

        # -------------------------
        # Status-Bereich
        # -------------------------
        # Fixe Breite für ca. 60 Zeichen (600 Pixel)
        status_frame = ttk.LabelFrame(frame, text="Status", padding=10, width=600)
        status_frame.grid(row=0, column=1, sticky="nsew")
        status_frame.grid_propagate(False)  # Verhindert, dass sich die Breite ändert

        for status in ["OBS-Websocket-Verbindung", "Multiball > Regie ausgesetzt"]:
            self._status_light(status_frame, status)
        
        # Setze initiale Farbe für OBS-Status auf rot (nicht verbunden)
        self.update_obs_status(False)
        
        # Setze initiale Farbe für Multiball-Status auf grau
        self.update_multiball_status(False)

        # Performance-Label (alle 10s aktualisiert, sobald Video läuft)
        self.perf_label = ttk.Label(
            status_frame,
            text="Kommentiert: 0 fps\nIgnoriert: 0 fps\nGesamt: 0 fps\nZeit pro Frame: 0 ms",
            wraplength=580,
            justify="left",
        )
        self.perf_label.pack(anchor="w", pady=(6, 0))

        # Inference-Label (CPU/GPU)
        self.inference_label = ttk.Label(
            status_frame,
            text="Inference via CPU",
            wraplength=220,
            justify="left",
        )
        self.inference_label.pack(anchor="w", pady=(6, 0))
    
    def _add_log_entry(self, log_entry: str, log_type: LogType):
        """
        Fügt einen Log-Eintrag zum Log-Textfeld hinzu, wenn der entsprechende Filter aktiviert ist.
        
        Args:
            log_entry: Der formatierte Log-Eintrag
            log_type: Der Typ des Log-Eintrags
        """
        # Prüfe, ob der Filter für diesen Log-Typ aktiviert ist
        toggle = self.log_type_toggles.get(log_type)
        if toggle and toggle.get():
            # Textfeld aktivieren, Eintrag hinzufügen, wieder deaktivieren
            self.log_text.config(state="normal")
            self.log_text.insert("end", log_entry + "\n")
            self.log_text.see("end")  # Automatisch scrollen
            self.log_text.config(state="disabled")
    
    def add_log(self, message: str, log_type: LogType = LogType.SYSTEM):
        """
        Öffentliche Methode zum Hinzufügen von Log-Einträgen.
        Wird von anderen Modulen verwendet.
        
        Args:
            message: Die Log-Nachricht
            log_type: Der Typ des Log-Eintrags
        """
        if self.logger:
            self.logger.log(message, log_type)

    def _status_light(self, parent, text):
        f = ttk.Frame(parent)
        f.pack(anchor="w", pady=6)

        c = tk.Canvas(f, width=18, height=18)
        c.pack(side="left")
        
        # Initiale Farbe: rot für OBS, grau für Multiball
        initial_color = "gray" if "Multiball" in text else "red"
        
        # Speichere die Canvas-Referenz und das Oval-Item
        oval_id = c.create_oval(2, 2, 16, 16, fill=initial_color)
        self.status_lights[text] = {"canvas": c, "oval_id": oval_id}

        ttk.Label(f, text=text).pack(side="left", padx=6)

    # -------------------------------------------------
    # Footer
    # -------------------------------------------------
    def _build_footer(self):
        frame = ttk.Frame(self.root)
        frame.pack(fill="x", padx=10, pady=10)

        frame.columnconfigure(0, weight=1)

        button_frame = ttk.Frame(frame)
        button_frame.grid(row=0, column=1, sticky="e")

        buttons = [
            "Autoconnect",
            "Stream Starten",
            "OBS-Steuerung",
            "Input Laden",
            "Load Config",
            "Save Config",
            "Exit"
        ]

        for b in buttons:
            if b == "Exit":
                ttk.Button(button_frame, text=b, command=self.on_exit).pack(side="left", padx=4)
            elif b == "OBS-Steuerung":
                ttk.Button(button_frame, text=b, command=self.open_obs_ui).pack(side="left", padx=4)
            elif b == "Stream Starten":
                ttk.Button(button_frame, text=b, command=self.start_stream).pack(side="left", padx=4)
            elif b == "Autoconnect":
                ttk.Button(button_frame, text=b, command=self.auto_connect_obs).pack(side="left", padx=4)
            elif b == "Input Laden":
                ttk.Button(button_frame, text=b, command=self.open_camera_ui).pack(side="left", padx=4)
            elif b == "Load Config":
                ttk.Button(button_frame, text=b, command=self.load_settings).pack(side="left", padx=4)
            elif b == "Save Config":
                ttk.Button(button_frame, text=b, command=self.save_settings).pack(side="left", padx=4)
            else:
                ttk.Button(button_frame, text=b).pack(side="left", padx=4)

    # -------------------------------------------------
    # Funktionen
    # -------------------------------------------------

    def set_obs_controller(self, obs_controller):
        """Setzt die OBS Controller Referenz und aktualisiert den Status."""
        self.obs_controller = obs_controller
        if obs_controller:
            self.update_obs_status(obs_controller.connected)
        else:
            self.update_obs_status(False)
        
        # Regie-Controller aktualisieren
        if self.regie_controller:
            self.regie_controller.set_obs_controller(obs_controller)

    def _on_obs_delay_changed(self, *args):
        """Debounce: OBS Render-Delay erst nach kurzer Pause (500 ms) an OBS senden."""
        if self._obs_delay_apply_job is not None:
            try:
                self.root.after_cancel(self._obs_delay_apply_job)
            except Exception:
                pass
        self._obs_delay_apply_job = self.root.after(500, self._apply_obs_delay_to_obs)

    def _apply_obs_delay_to_obs(self):
        """Liest den Delay-Wert (Sekunden) sowie Quelle und Filter aus der UI und setzt den OBS Render-Delay-Filter."""
        self._obs_delay_apply_job = None
        if not self.obs_controller or not self.obs_controller.connected:
            return
        try:
            delay_s = float(self.var_obs_delay.get())
        except (ValueError, tk.TclError):
            return
        if delay_s < 0:
            return
        source_name = (self.var_obs_delay_source.get() or "").strip()
        filter_name = (self.var_obs_delay_filter.get() or "").strip()
        if not source_name or not filter_name:
            return
        if self.obs_controller.set_render_delay_seconds(
            delay_s,
            input_name=source_name,
            filter_name=filter_name,
        ):
            self.logger.log(
                f"OBS Render-Delay auf {delay_s} s gesetzt (Quelle: {source_name}, Filter: {filter_name}).",
                LogType.OBS,
            )
        else:
            self.logger.log(
                f"OBS Render-Delay konnte nicht gesetzt werden (Quelle: {source_name}, Filter: {filter_name} – prüfen oder OBS-Verbindung).",
                LogType.OBS,
            )

    def update_obs_status(self, is_connected):
        """Aktualisiert die Farbe des OBS-Status-Lichts basierend auf dem Verbindungsstatus."""
        status_key = "OBS-Websocket-Verbindung"
        if status_key in self.status_lights:
            light = self.status_lights[status_key]
            color = "green" if is_connected else "red"
            light["canvas"].itemconfig(light["oval_id"], fill=color)
    
    def update_multiball_status(self, multiball_detected):
        """Aktualisiert die Farbe des Multiball-Status-Lichts basierend auf dem Erkennungsstatus."""
        status_key = "Multiball > Regie ausgesetzt"
        if status_key in self.status_lights:
            light = self.status_lights[status_key]
            color = "red" if multiball_detected else "gray"
            light["canvas"].itemconfig(light["oval_id"], fill=color)
    
    def _on_multiball_status_changed(self, multiball_detected):
        """
        Callback, der aufgerufen wird, wenn sich der Multiball-Status ändert.
        
        Args:
            multiball_detected: True wenn Multiball erkannt wurde, False sonst
        """
        # Status-Licht im Hauptthread aktualisieren
        self.root.after(0, lambda: self.update_multiball_status(multiball_detected))

    def open_obs_ui(self):
        """Öffnet das OBS-Steuerungsfenster."""
        open_obs_settings(self.root, app_ui=self)
    
    def start_stream(self):
        """Startet den Stream in OBS über WebSocket."""
        try:
            if not self.obs_controller or not self.obs_controller.connected:
                self.logger.log("❌ Keine OBS-Verbindung vorhanden. Bitte zuerst Autoconnect verwenden.", LogType.OBS)
                return
            
            if self.obs_controller.start_stream():
                self.logger.log("✅ Stream wurde gestartet.", LogType.OBS)
            else:
                self.logger.log("❌ Stream konnte nicht gestartet werden.", LogType.OBS)
        except Exception as e:
            self.logger.log(f"❌ Fehler beim Starten des Streams: {e}", LogType.OBS)
    
    def _is_obs_running(self):
        """Prüft, ob OBS Studio bereits läuft (plattformabhängig)."""
        try:
            creationflags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
            if platform.system() == "Windows":
                result = subprocess.run(
                    ["tasklist", "/FI", "IMAGENAME eq obs64.exe"],
                    capture_output=True,
                    encoding="utf-8",
                    errors="ignore",
                    creationflags=creationflags,
                )
                return "obs64.exe" in result.stdout
            # macOS / Linux: pgrep nach OBS-Prozess
            for proc_name in ["OBS", "obs"]:
                r = subprocess.run(
                    ["pgrep", "-x", proc_name],
                    capture_output=True,
                    creationflags=creationflags,
                )
                if r.returncode == 0 and r.stdout.strip():
                    return True
            return False
        except Exception:
            return False
    
    def start_obs_studio(self):
        """Startet OBS Studio als externes Programm (plattformabhängig)."""
        obs_exe_path, obs_working_dir = _get_obs_paths()
        try:
            if self._is_obs_running():
                self.logger.log("ℹ️ OBS Studio läuft bereits.", LogType.SYSTEM)
                return
            if obs_working_dir and not os.path.isfile(obs_exe_path):
                self.logger.log(f"❌ OBS Studio nicht gefunden: {obs_exe_path}", LogType.SYSTEM)
                return
            kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
            if platform.system() == "Windows":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            if obs_working_dir:
                kwargs["cwd"] = obs_working_dir
            subprocess.Popen([obs_exe_path], **kwargs)
            self.logger.log("✅ OBS Studio wurde gestartet.", LogType.SYSTEM)
        except Exception as e:
            self.logger.log(f"❌ Fehler beim Starten von OBS Studio: {e}", LogType.SYSTEM)
    
    def _ensure_obs_running(self, max_wait_seconds=30):
        """
        Stellt sicher, dass OBS Studio läuft (plattformabhängig). Startet es falls nötig.
        """
        obs_exe_path, obs_working_dir = _get_obs_paths()
        if self._is_obs_running():
            self.logger.log("ℹ️ OBS Studio läuft bereits.", LogType.SYSTEM)
            return True
        if obs_working_dir and not os.path.isfile(obs_exe_path):
            self.logger.log(f"❌ OBS Studio nicht gefunden: {obs_exe_path}", LogType.SYSTEM)
            return False
        try:
            self.logger.log("🚀 Starte OBS Studio...", LogType.SYSTEM)
            kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
            if platform.system() == "Windows":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            if obs_working_dir:
                kwargs["cwd"] = obs_working_dir
            subprocess.Popen([obs_exe_path], **kwargs)
            wait_interval = 0.5
            waited = 0.0
            while waited < max_wait_seconds:
                time.sleep(wait_interval)
                waited += wait_interval
                if self._is_obs_running():
                    self.logger.log("✅ OBS Studio wurde gestartet und läuft.", LogType.SYSTEM)
                    time.sleep(2)
                    return True
            self.logger.log(f"⚠️ OBS Studio nach {max_wait_seconds}s nicht als laufend erkannt.", LogType.SYSTEM)
            return False
        except Exception as e:
            self.logger.log(f"❌ Fehler beim Starten von OBS Studio: {e}", LogType.SYSTEM)
            return False
    
    def open_camera_ui(self):
        """Öffnet das Kamera-Setup-Fenster."""
        def on_camera_selected(source, backend):
            """Callback wenn eine Kamera ausgewählt wurde."""
            self.start_video_feed(source, backend)
        
        def on_camera_removed():
            """Callback wenn die Kamera entfernt wurde."""
            self.stop_video_feed()
        
        # Prüfe, ob bereits ein Fenster geöffnet ist
        for widget in self.root.winfo_children():
            if isinstance(widget, tk.Toplevel) and widget.title() == "Kamera-Einstellungen":
                widget.lift()
                widget.focus()
                return
        
        # Neues Fenster öffnen
        CameraSetupWindow(
            self.root,
            on_camera_selected=on_camera_selected,
            on_camera_removed=on_camera_removed
        )
    
    def auto_connect_obs(self):
        """
        Automatischer Verbindungsprozess:
        1. OBS Studio starten (falls nicht bereits läuft)
        2. Verbindung zu OBS herstellen (mit Retry-Logik)
        3. Virtuelle Kamera in OBS starten
        4. Kameras suchen
        5. Nach 4 Sekunden gespeicherte Kamera automatisch einbinden
        """
        self.logger.log("Autoconnect gestartet...", LogType.SYSTEM)
        
        # Schritt 1: OBS Studio starten und warten bis es läuft
        if not self._ensure_obs_running():
            self.logger.log("❌ Autoconnect abgebrochen: OBS Studio konnte nicht gestartet werden.", LogType.SYSTEM)
            return
        
        # Schritt 2: OBS-Verbindung herstellen (mit Retry-Logik)
        try:
            config = load_config()
            obs_config = config.get("obs", {})
            host = obs_config.get("host", "localhost")
            port = obs_config.get("port", 4455)
            password = obs_config.get("password", "")
            
            # Falls bereits eine Verbindung existiert, trennen
            if self.obs_controller:
                try:
                    self.obs_controller.disconnect()
                except:
                    pass
            
            # Retry-Logik: Mehrere Versuche mit Wartezeit zwischen den Versuchen
            max_retries = 5
            retry_delay = 2.0  # Sekunden zwischen Versuchen
            connected = False
            
            for attempt in range(1, max_retries + 1):
                self.logger.log(f"OBS-Verbindungsversuch {attempt}/{max_retries}...", LogType.OBS)
                
                # Neue Verbindung herstellen
                self.obs_controller = OBSController(host, port, password)
                self.set_obs_controller(self.obs_controller)
                
                # Regie-Controller aktualisieren
                if self.regie_controller:
                    self.regie_controller.set_obs_controller(self.obs_controller)
                
                if self.obs_controller.connected:
                    self.logger.log(f"✅ OBS-Verbindung erfolgreich hergestellt ({host}:{port})", LogType.OBS)
                    # Aktuellen OBS-Delay (aus UI) in OBS übernehmen
                    self._apply_obs_delay_to_obs()
                    connected = True
                    break
                else:
                    if attempt < max_retries:
                        self.logger.log(f"⏳ Warte {retry_delay}s bevor nächster Verbindungsversuch...", LogType.OBS)
                        time.sleep(retry_delay)
                    else:
                        self.logger.log("❌ OBS-Verbindung fehlgeschlagen nach allen Versuchen", LogType.OBS)
            
            if not connected:
                return
            
        except Exception as e:
            # Bei Fehler Status auf nicht verbunden setzen
            self.set_obs_controller(None)
            self.logger.log(f"❌ OBS-Verbindungsfehler: {e}", LogType.OBS)
            return
        
        # Schritt 2.5: Virtuelle Kamera starten
        try:
            if self.obs_controller and self.obs_controller.connected:
                if self.obs_controller.start_virtual_cam():
                    self.logger.log("✅ Virtuelle Kamera wurde gestartet.", LogType.OBS)
                else:
                    self.logger.log("⚠️ Virtuelle Kamera konnte nicht gestartet werden.", LogType.OBS)
        except Exception as e:
            self.logger.log(f"⚠️ Fehler beim Starten der virtuellen Kamera: {e}", LogType.OBS)
        
        # Schritt 3: Kameras suchen (in separatem Thread)
        self.logger.log("Suche nach Kameras...", LogType.SYSTEM)
        threading.Thread(target=self._auto_connect_camera_search, daemon=True).start()
    
    def _auto_connect_camera_search(self):
        """
        Sucht nach Kameras (plattformabhängig: Windows dshow, macOS avfoundation, Linux v4l2)
        und bindet nach 4 Sekunden die gespeicherte Kamera automatisch ein.
        """
        devices = []
        sys_name = platform.system()
        opencv_backend = _get_opencv_camera_backend()

        # FFmpeg: Geräteliste je nach OS
        if sys_name == "Windows":
            try:
                cmd = ["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
                out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, universal_newlines=True)
                names = re.findall(r'"(.*?)"', out)
                for n in names:
                    if n.lower().startswith("@"):
                        continue
                    if "microphone" in n.lower():
                        continue
                    backend = detect_backend(n)
                    devices.append((n, f"video={n}", backend))
                    self.logger.log(f"Gefunden (dshow): {n}", LogType.SYSTEM)
            except Exception as e:
                self.logger.log(f"Fehler bei FFmpeg Liste: {e}", LogType.SYSTEM)
        elif sys_name == "Darwin":
            try:
                cmd = ["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "avfoundation", "-i", ""]
                out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, universal_newlines=True)
                in_video = False
                for line in out.splitlines():
                    if "AVFoundation video" in line:
                        in_video = True
                        continue
                    if "AVFoundation audio" in line or "audio devices" in line.lower():
                        in_video = False
                        continue
                    if not in_video:
                        continue
                    m = re.search(r'\[(\d+)\]\s*(.*)', line)
                    if m:
                        idx = int(m.group(1))
                        label = (m.group(2) or "").strip() or f"Kamera {idx}"
                        name = f"AVFoundation {label}"
                        devices.append((name, idx, cv2.CAP_AVFOUNDATION))
                        self.logger.log(f"Gefunden (avfoundation): {name}", LogType.SYSTEM)
            except Exception as e:
                self.logger.log(f"Fehler bei FFmpeg avfoundation: {e}", LogType.SYSTEM)
        else:
            # Linux: Gerätenamen optional aus v4l2; OpenCV-Indizes werden unten ergänzt
            try:
                cmd = ["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "v4l2", "-i", ""]
                out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, universal_newlines=True)
                for m in re.finditer(r'"/dev/video(\d+)"', out):
                    dev_id = m.group(1)
                    name = f"Video {dev_id}"
                    devices.append((name, int(dev_id), opencv_backend))
                    self.logger.log(f"Gefunden (v4l2): {name}", LogType.SYSTEM)
            except Exception as e:
                self.logger.log(f"Fehler bei FFmpeg v4l2: {e}", LogType.SYSTEM)

        # OpenCV Index-Geräte (alle Plattformen)
        with SuppressStderr():
            for idx in range(6):
                if self._opencv_index_ok(idx):
                    name = f"Kamera {idx}"
                    devices.append((name, idx, opencv_backend))
                    self.logger.log(f"Gefunden (opencv index): {name}", LogType.SYSTEM)
        
        if not devices:
            self.logger.log("Keine Kameras gefunden", LogType.SYSTEM)
            return
        
        self.logger.log(f"{len(devices)} Kamera(s) gefunden", LogType.SYSTEM)
        
        # Schritt 3: Nach 4 Sekunden die gespeicherte Kamera aus Config einbinden
        time.sleep(4)
        
        # Lese gespeicherte Kamera aus Config
        try:
            config = load_config()
            camera_name = config.get("camera", {}).get("last_connected")
            if not camera_name:
                self.logger.log("❌ Keine gespeicherte Kamera in Config gefunden", LogType.SYSTEM)
                return
        except Exception as e:
            self.logger.log(f"❌ Fehler beim Lesen der Config: {e}", LogType.SYSTEM)
            return
        
        # Suche nach der gespeicherten Kamera
        camera_found = None
        for dev_name, src, backend in devices:
            if dev_name == camera_name:
                camera_found = (src, backend)
                break
        
        if camera_found:
            src, backend = camera_found
            self.root.after(0, lambda: self.start_video_feed(src, backend))
            self.logger.log(f"✅ {camera_name} wurde automatisch eingebunden", LogType.SYSTEM)
        else:
            self.logger.log(f"❌ Gespeicherte Kamera '{camera_name}' nicht gefunden", LogType.SYSTEM)
    
    def _opencv_index_ok(self, idx):
        """Prüft, ob ein OpenCV-Kamera-Index verfügbar ist (Backend je nach OS)."""
        try:
            backend = _get_opencv_camera_backend()
            with SuppressStderr():
                cap = cv2.VideoCapture(idx, backend)
                if not cap.isOpened():
                    return False
                ret, _ = cap.read()
                cap.release()
                return ret
        except Exception:
            return False

    def start_video_feed(self, source, backend):
        """Startet den Video-Feed im Original Input Canvas."""
        # Stoppe vorherigen Feed falls vorhanden
        self.stop_video_feed()
        
        # Neuen Video-Capture starten
        self.video_running = True
        self.video_capture = cv2.VideoCapture(source, backend)
        
        if not self.video_capture.isOpened():
            print(f"Fehler: Konnte Video-Capture nicht öffnen: {source}")
            self.video_running = False
            return
        
        # Starte Update-Loop in separatem Thread
        threading.Thread(target=self._update_video_feed, daemon=True).start()

        # Inferenz-Thread + Performance-Update starten
        self._reset_perf_counters()
        self._start_inference_pipeline()
        self._start_perf_updates()
    
    def stop_video_feed(self):
        """Stoppt den Video-Feed."""
        self.video_running = False
        if self.video_capture:
            self.video_capture.release()
            self.video_capture = None

        # Inferenz-Thread stoppen + Performance-Update stoppen
        self._stop_inference_pipeline()
        self._stop_perf_updates()
        
        # Canvas leeren
        if "Original Input" in self.canvases:
            canvas = self.canvases["Original Input"]
            canvas.delete("all")
    
    def _update_video_feed(self):
        """Aktualisiert kontinuierlich den Video-Feed im Canvas."""
        canvas = self.canvases.get("Original Input")
        if not canvas:
            return
        
        # Warte kurz, damit Canvas-Größe verfügbar ist
        import time
        time.sleep(0.1)
        
        while self.video_running and self.video_capture:
            try:
                ret, frame = self.video_capture.read()
                if not ret:
                    break
                
                # Frame für Canvas vorbereiten
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                
                # Canvas-Größe ermitteln (mit update_idletasks für aktuelle Größe)
                self.root.update_idletasks()
                canvas_width = canvas.winfo_width()
                canvas_height = canvas.winfo_height()
                
                # Fallback auf CANVAS_HEIGHT wenn Größe noch nicht verfügbar
                if canvas_width <= 1:
                    canvas_width = int(CANVAS_HEIGHT * (16/9))  # Standard-Seitenverhältnis
                if canvas_height <= 1:
                    canvas_height = CANVAS_HEIGHT
                
                # Frame an Canvas-Größe anpassen (Seitenverhältnis beibehalten)
                frame_height, frame_width = frame_rgb.shape[:2]
                aspect_ratio = frame_width / frame_height
                canvas_aspect = canvas_width / canvas_height
                
                if aspect_ratio > canvas_aspect:
                    # Frame ist breiter - an Breite anpassen
                    new_width = canvas_width
                    new_height = int(canvas_width / aspect_ratio)
                else:
                    # Frame ist höher - an Höhe anpassen
                    new_height = canvas_height
                    new_width = int(canvas_height * aspect_ratio)
                
                frame_resized = cv2.resize(frame_rgb, (new_width, new_height))
                img = Image.fromarray(frame_resized)
                imgtk = ImageTk.PhotoImage(image=img)
                
                # Im Hauptthread aktualisieren
                self.root.after(0, lambda img=imgtk: self._draw_frame(canvas, img))

                # Inferenz-Queue füttern (nur wenn Worker vorhanden)
                if self.yolo_worker and self._infer_queue is not None:
                    try:
                        y_offset = float(self.var_y_offset_homologation.get())
                    except Exception:
                        y_offset = 0.0

                    item = (frame, canvas_width, canvas_height, y_offset)
                    try:
                        self._infer_queue.put_nowait(item)
                    except queue.Full:
                        # Queue ist voll -> ältesten Eintrag verwerfen (Drop)
                        try:
                            _ = self._infer_queue.get_nowait()
                        except Exception:
                            pass
                        try:
                            self._infer_queue.put_nowait(item)
                        except Exception:
                            pass
                        self._mark_frame_dropped()
                
                # FPS begrenzen (ca. 30 FPS)
                time.sleep(1/30)
                
            except Exception as e:
                print(f"Fehler beim Lesen des Video-Frames: {e}")
                break
        
        # Cleanup
        if self.video_capture:
            self.video_capture.release()
            self.video_capture = None

    # -------------------------------------------------
    # Inferenz-Pipeline / Performance
    # -------------------------------------------------
    def _start_inference_pipeline(self):
        if self._infer_running:
            return
        self._infer_queue = queue.Queue(maxsize=1)
        self._infer_running = True
        self._infer_thread = threading.Thread(target=self._inference_loop, daemon=True)
        self._infer_thread.start()

    def _stop_inference_pipeline(self):
        self._infer_running = False
        self._infer_queue = None
        self._infer_thread = None

    def _inference_loop(self):
        while self._infer_running and self.video_running:
            if not self._infer_queue:
                time.sleep(0.05)
                continue
            try:
                frame, canvas_width, canvas_height, y_offset = self._infer_queue.get(timeout=0.2)
            except Exception:
                continue

            if not self.yolo_worker:
                continue

            t0 = time.perf_counter()
            yolo_results = self.yolo_worker.process_frame(frame, y_offset=y_offset)
            dt_ms = (time.perf_counter() - t0) * 1000.0

            # UI + Pipeline-Weiterverarbeitung im Hauptthread
            self.root.after(
                0,
                lambda res=yolo_results, w=canvas_width, h=canvas_height, ms=dt_ms: self._handle_inference_result(
                    res, w, h, ms
                ),
            )

    def _handle_inference_result(self, yolo_results, canvas_width, canvas_height, inference_ms):
        if not self.video_running:
            return

        annotated_frame = yolo_results.get("annotated_frame")
        ball_positions_cm = yolo_results.get("ball_positions_cm", [])
        balls = yolo_results.get("balls", [])

        # Performance markieren
        self._mark_frame_processed(inference_ms)

        # Kommentiert Canvas aktualisieren (mit Bereichszeit)
        area_time = self.frame_filter.get_area_time()
        if annotated_frame is not None:
            self._update_annotated_canvas(annotated_frame, canvas_width, canvas_height, area_time)

        # Homologation Canvas mit Bällen aktualisieren
        self._update_homologation_canvas(ball_positions_cm)

        # Multiball-Erkennung (über FrameFilter)
        self.frame_filter.check_multiball(len(balls))

        # Bereichserkennung (über FrameFilter)
        self.frame_filter.check_area_detection(ball_positions_cm)

        # Spielsituationen-Erkennung
        current_area = self.frame_filter.get_current_area()
        multiball_detected = self.frame_filter.get_multiball_status()
        self.spielsituationen_detector.check_situations(
            current_area,
            ball_positions_cm,
            multiball_detected,
        )

        # Regie-Entscheidungen
        if self.hauptfunktion_toggle.get():  # Nur wenn AI-Regie aktiviert ist
            current_situation = self.spielsituationen_detector.get_current_situation()
            self.regie_controller.check_regie_decision(
                current_area,
                current_situation,
                multiball_detected,
            )

    def _mark_frame_processed(self, inference_ms: float):
        now = time.time()
        with self._perf_lock:
            self._processed_ts.append(now)
            self._inference_ms.append((now, float(inference_ms)))
            self._trim_perf_deques_locked(now)

    def _mark_frame_dropped(self):
        now = time.time()
        with self._perf_lock:
            self._dropped_ts.append(now)
            self._trim_perf_deques_locked(now)

    def _trim_perf_deques_locked(self, now_ts: float):
        cutoff = now_ts - self._perf_window_s
        while self._processed_ts and self._processed_ts[0] < cutoff:
            self._processed_ts.popleft()
        while self._dropped_ts and self._dropped_ts[0] < cutoff:
            self._dropped_ts.popleft()
        while self._inference_ms and self._inference_ms[0][0] < cutoff:
            self._inference_ms.popleft()

    def _start_perf_updates(self):
        if self._perf_update_job is not None:
            return
        self._perf_update_job = self.root.after(10000, self._update_perf_label)

    def _stop_perf_updates(self):
        if self._perf_update_job is not None:
            try:
                self.root.after_cancel(self._perf_update_job)
            except Exception:
                pass
        self._perf_update_job = None

    def _reset_perf_counters(self):
        with self._perf_lock:
            self._processed_ts.clear()
            self._dropped_ts.clear()
            self._inference_ms.clear()
        try:
            self.perf_label.config(text="Kommentiert: 0 fps\nIgnoriert: 0 fps\nGesamt: 0 fps\nZeit pro Frame: 0 ms")
        except Exception:
            pass

    def _update_perf_label(self):
        self._perf_update_job = None

        # Nur aktualisieren, wenn Video läuft (Anforderung)
        if self.video_running and self.yolo_worker:
            now = time.time()
            with self._perf_lock:
                self._trim_perf_deques_locked(now)
                processed = len(self._processed_ts)
                dropped = len(self._dropped_ts)
                ms_values = [ms for _, ms in self._inference_ms]

            window = self._perf_window_s if self._perf_window_s > 0 else 10.0
            processed_fps = processed / window
            dropped_fps = dropped / window
            total_fps = processed_fps + dropped_fps
            avg_ms = (sum(ms_values) / len(ms_values)) if ms_values else 0.0

            self.perf_label.config(
                text=f"Kommentiert: {processed_fps:.1f} fps\nIgnoriert: {dropped_fps:.1f} fps\nGesamt: {total_fps:.1f} fps\nZeit pro Frame: {avg_ms:.1f} ms"
            )

        # reschedule
        self._perf_update_job = self.root.after(10000, self._update_perf_label)

    # -------------------------------------------------
    # Inference Mode / Backend
    # -------------------------------------------------
    def _on_inference_mode_changed(self):
        mode = self.var_inference_mode.get()
        if mode == "gpu":
            backend, device, reason = self._detect_best_gpu_backend()
            if backend is None:
                # Zurück auf CPU
                self.var_inference_mode.set("cpu")
                self._set_inference_backend("cpu", None, log_reason=reason)
                return
            self._set_inference_backend(backend, device, log_reason=reason)
        else:
            self._set_inference_backend("cpu", None, log_reason="CPU ausgewählt")

    def _set_inference_backend(self, backend: str, device, log_reason: str = ""):
        self._effective_inference_backend = backend
        self._effective_inference_device = device

        # Label nur CPU/GPU (wie gefordert)
        if backend == "cpu":
            self.inference_label.config(text="Inference via CPU")
        else:
            self.inference_label.config(text="Inference via GPU")

        # Log (mit genauerem Backend)
        try:
            if backend == "cpu":
                self.logger.log(f"Inference: CPU ({log_reason})".strip(), LogType.SYSTEM)
            else:
                self.logger.log(f"Inference: GPU/{backend} ({log_reason})".strip(), LogType.SYSTEM)
        except Exception:
            pass

        # Falls Modell bereits geladen: neu laden, damit Device übernommen wird
        if self.var_model_selection.get():
            self._load_yolo_model()

    def _detect_best_gpu_backend(self):
        os_name = platform.system().lower()

        # Torch ist (über ultralytics) meist vorhanden, aber wir behandeln es defensiv.
        try:
            import torch  # type: ignore
        except Exception as e:
            return None, None, f"torch nicht verfügbar ({e})"

        # Windows: CUDA, sonst DirectML
        if "windows" in os_name:
            try:
                if torch.cuda.is_available():
                    return "cuda", "cuda:0", "Windows: CUDA verfügbar"
            except Exception:
                pass

            # Fallback DirectML (optional)
            try:
                import torch_directml  # type: ignore

                dml = torch_directml.device()
                return "directml", dml, "Windows: CUDA nicht verfügbar, nutze DirectML"
            except Exception as e:
                return None, None, f"Windows: CUDA nicht verfügbar und DirectML nicht verfügbar ({e})"

        # macOS: MPS
        if "darwin" in os_name or "mac" in os_name:
            try:
                if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                    return "mps", "mps", "macOS: MPS verfügbar"
            except Exception:
                pass
            return None, None, "macOS: MPS nicht verfügbar"

        # Linux: GPU nur mit NVIDIA/CUDA
        if "linux" in os_name:
            try:
                if torch.cuda.is_available():
                    return "cuda", "cuda:0", "Linux: NVIDIA/CUDA verfügbar"
            except Exception:
                pass
            return None, None, "GPU auf Linux nur mit NVIDIA möglich"

        return None, None, f"Unbekanntes OS ({os_name})"
    
    def _draw_frame(self, canvas, imgtk):
        """Zeichnet einen Frame im Canvas (muss im Hauptthread aufgerufen werden)."""
        if not self.video_running:
            return
        
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=imgtk)
        canvas.imgtk = imgtk  # Referenz behalten, damit das Bild nicht gelöscht wird
    
    def _update_annotated_canvas(self, annotated_frame, canvas_width, canvas_height, area_time=0.0):
        """Aktualisiert das 'Kommentiert' Canvas mit dem annotierten Frame."""
        canvas = self.canvases.get("Kommentiert")
        if not canvas:
            return
        
        try:
            # Frame von BGR zu RGB konvertieren
            annotated_rgb = cv2.cvtColor(annotated_frame, cv2.COLOR_BGR2RGB)
            
            # Frame an Canvas-Größe anpassen
            frame_height, frame_width = annotated_rgb.shape[:2]
            aspect_ratio = frame_width / frame_height
            canvas_aspect = canvas_width / canvas_height
            
            if aspect_ratio > canvas_aspect:
                new_width = canvas_width
                new_height = int(canvas_width / aspect_ratio)
            else:
                new_height = canvas_height
                new_width = int(canvas_height * aspect_ratio)
            
            frame_resized = cv2.resize(annotated_rgb, (new_width, new_height))
            img = Image.fromarray(frame_resized)
            imgtk = ImageTk.PhotoImage(image=img)
            
            # Im Hauptthread aktualisieren (mit Bereichszeit)
            self.root.after(0, lambda img=imgtk, time=area_time: self._draw_annotated_frame(canvas, img, time))
        except Exception as e:
            print(f"Fehler beim Aktualisieren des annotierten Canvas: {e}")
    
    def _draw_annotated_frame(self, canvas, imgtk, area_time=0.0):
        """Zeichnet einen annotierten Frame im Canvas (muss im Hauptthread aufgerufen werden)."""
        if not self.video_running:
            return
        
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=imgtk)
        canvas.imgtk = imgtk  # Referenz behalten
        
        # Zeit unten rechts anzeigen
        if area_time > 0.0:
            canvas_width = canvas.winfo_width()
            canvas_height = canvas.winfo_height()
            
            # Zeit formatieren (Sekunden mit 1 Dezimalstelle)
            time_str = f"{area_time:.1f}s"
            
            # Position unten rechts
            text_x = canvas_width - 10
            text_y = canvas_height - 10
            
            # Font für Text-Messung
            font = ("Arial", 12, "bold")
            
            # Text erstellen (unsichtbar) um Bounding Box zu bekommen
            temp_text = canvas.create_text(text_x, text_y, text=time_str, anchor="se", fill="white", font=font)
            text_bbox = canvas.bbox(temp_text)
            canvas.delete(temp_text)  # Temporären Text löschen
            
            if text_bbox:
                # Hintergrund-Rechteck mit Padding
                padding = 5
                canvas.create_rectangle(
                    text_bbox[0] - padding, text_bbox[1] - padding,
                    text_bbox[2] + padding, text_bbox[3] + padding,
                    fill="black", outline="white", width=1, tags="time_bg"
                )
            
            # Text darüber zeichnen
            canvas.create_text(
                text_x, text_y,
                text=time_str,
                anchor="se",
                fill="white",
                font=font,
                tags="time_text"
            )
    
    def _update_homologation_canvas(self, ball_positions_cm):
        """
        Aktualisiert das 'Homologation' Canvas mit den erkannten Bällen.
        
        Args:
            ball_positions_cm: Liste von Ballpositionen in cm [(x_cm, y_cm), ...]
        """
        canvas = self.canvases.get("Homologation")
        if not canvas:
            return
        
        try:
            # Canvas-Größe ermitteln
            self.root.update_idletasks()
            canvas_width = canvas.winfo_width()
            canvas_height = canvas.winfo_height()
            
            if canvas_width <= 1 or canvas_height <= 1:
                return
            
            # Bälle auf Canvas zeichnen
            # Canvas-Größe für das Homologation-Bild ermitteln
            # Das Bild wird linksbündig angezeigt, daher müssen wir die Bild-Größe kennen
            # PyInstaller-kompatibler Pfad
            image_path = resource_path("Data/Tisch68zu111.png")
            
            if os.path.exists(image_path):
                img = Image.open(image_path)
                img_width, img_height = img.size
                aspect_ratio = img_width / img_height
                canvas_aspect = canvas_width / canvas_height
                
                if aspect_ratio > canvas_aspect:
                    # Bild ist breiter - an Breite angepasst
                    img_display_width = canvas_width
                    img_display_height = int(canvas_width / aspect_ratio)
                else:
                    # Bild ist höher - an Höhe angepasst
                    img_display_height = canvas_height
                    img_display_width = int(canvas_height * aspect_ratio)
                
                # Bild-Offset (linksbündig statt zentriert)
                img_offset_x = 0  # Linksbündig
                img_offset_y = (canvas_height - img_display_height) // 2  # Vertikal zentriert
                
                # Bälle zeichnen
                from var_constants import TABLE_WIDTH, TABLE_LENGTH
                self.root.after(0, lambda: self._draw_balls_on_homologation(
                    canvas, ball_positions_cm, img_display_width, img_display_height,
                    img_offset_x, img_offset_y, TABLE_WIDTH, TABLE_LENGTH
                ))
                
        except Exception as e:
            print(f"Fehler beim Aktualisieren des Homologation-Canvas: {e}")
    
    def _draw_balls_on_homologation(self, canvas, ball_positions, img_width, img_height, 
                                    offset_x, offset_y, table_width, table_length):
        """
        Zeichnet Bälle als weiße Kreise auf dem Homologation-Canvas.
        
        Args:
            canvas: Das Homologation-Canvas
            ball_positions: Liste von (x_cm, y_cm) Tupeln
            img_width, img_height: Angezeigte Bildgröße im Canvas
            offset_x, offset_y: Offset für zentriertes Bild
            table_width, table_length: Spielfeld-Dimensionen in cm
        """
        if not self.video_running:
            return
        
        # Lösche nur die Bälle (nicht das Hintergrundbild)
        # Wir speichern das Bild mit einem Tag, um es nicht zu löschen
        canvas.delete("ball")
        
        # Skalierungsfaktoren: von cm zu Pixel
        scale_x = img_width / table_width
        scale_y = img_height / table_length
        
        # Radius des Balls in Pixel (z.B. 5 Pixel)
        ball_radius = 5
        
        # Zeichne jeden Ball als weißen Kreis
        for x_cm, y_cm in ball_positions:
            # Transformiere von cm zu Pixel-Koordinaten im angezeigten Bild
            x_pixel = x_cm * scale_x
            y_pixel = y_cm * scale_y
            
            # Addiere Offset für zentriertes Bild
            canvas_x = offset_x + x_pixel
            canvas_y = offset_y + y_pixel
            
            # Zeichne weißen Kreis
            canvas.create_oval(
                canvas_x - ball_radius,
                canvas_y - ball_radius,
                canvas_x + ball_radius,
                canvas_y + ball_radius,
                fill="white",
                outline="white",
                tags="ball"
            )
    
    def _on_model_changed(self):
        """Wird aufgerufen, wenn das AI-Modell im Dropdown geändert wird."""
        self._load_yolo_model()
    
    def _load_yolo_model(self):
        """Lädt das ausgewählte YOLO-Modell."""
        model_name = self.var_model_selection.get()
        if not model_name:
            return
        
        # PyInstaller-kompatibler Pfad
        model_path = resource_path(f"Models/{model_name}")
        
        if os.path.exists(model_path):
            try:
                # Device/Backend übernehmen (CPU/GPU)
                device = self._effective_inference_device if self._effective_inference_backend != "cpu" else "cpu"
                self.yolo_worker = YOLOWorker(model_path, device=device)
                print(f"YOLO-Modell geladen: {model_name}")

                # Backend-Selbsttest: wenn GPU gewählt, aber Inferenz scheitert -> zurück auf CPU
                if self._effective_inference_backend != "cpu" and self.yolo_worker:
                    try:
                        import numpy as np

                        dummy = np.zeros((64, 64, 3), dtype=np.uint8)
                        _ = self.yolo_worker.process_frame(dummy, y_offset=0.0)
                        if getattr(self.yolo_worker, "last_inference_error", None):
                            err = self.yolo_worker.last_inference_error
                            self.logger.log(
                                f"GPU-Inferenz nicht möglich ({self._effective_inference_backend}): {err} → Fallback CPU",
                                LogType.SYSTEM,
                            )
                            self.var_inference_mode.set("cpu")
                            self._set_inference_backend("cpu", None, log_reason="Fallback nach GPU-Fehler")
                    except Exception as e:
                        # Wenn Selbsttest selbst scheitert: defensiv auf CPU
                        try:
                            self.logger.log(
                                f"GPU-Selbsttest fehlgeschlagen ({self._effective_inference_backend}): {e} → Fallback CPU",
                                LogType.SYSTEM,
                            )
                        except Exception:
                            pass
                        self.var_inference_mode.set("cpu")
                        self._set_inference_backend("cpu", None, log_reason="Fallback nach Selbsttest-Fehler")
            except Exception as e:
                print(f"Fehler beim Laden des YOLO-Modells: {e}")
                self.yolo_worker = None
        else:
            print(f"Modell-Datei nicht gefunden: {model_path}")
            self.yolo_worker = None

    def load_settings(self):
        """Lädt die Einstellungen aus der config_program.yaml Datei."""
        try:
            config = load_config()
            
            # Lade Hauptparameter
            if "main" in config:
                main_config = config["main"]
                if "obs_delay" in main_config:
                    self.var_obs_delay.set(main_config["obs_delay"])
                if "obs_delay_source" in main_config:
                    self.var_obs_delay_source.set(str(main_config["obs_delay_source"]))
                if "obs_delay_filter" in main_config:
                    self.var_obs_delay_filter.set(str(main_config["obs_delay_filter"]))
                if "y_offset_homologation" in main_config:
                    self.var_y_offset_homologation.set(main_config["y_offset_homologation"])
            
            # Lade Tweaks
            if "tweaks" in config:
                tweaks_config = config["tweaks"]
                if "area_detection_time" in tweaks_config:
                    self.var_ball_lost_bounce.set(tweaks_config["area_detection_time"])
                if "area_detection_percentage" in tweaks_config:
                    self.var_area_detection_percentage.set(tweaks_config["area_detection_percentage"])
            
            # Lade Entscheidungen
            if "decisions" in config:
                decisions_config = config["decisions"]
                if "goal_wait" in decisions_config:
                    self.var_goal_wait.set(decisions_config["goal_wait"])
                if "timeout_wait" in decisions_config:
                    self.var_timeout_wait.set(decisions_config["timeout_wait"])
                if "game_end_wait" in decisions_config:
                    self.var_game_end_wait.set(decisions_config["game_end_wait"])
            
            # Lade Regie
            if "regie" in config:
                regie_config = config["regie"]
                if "recab_time" in regie_config:
                    self.var_recab_time.set(regie_config["recab_time"])
                if "closeup_percentage" in regie_config:
                    self.var_closeup_percentage.set(regie_config["closeup_percentage"])
                if "faces_percentage" in regie_config:
                    self.var_faces_percentage.set(regie_config["faces_percentage"])
                if "faces_duration" in regie_config:
                    self.var_faces_duration.set(regie_config["faces_duration"])
            
            # Aktualisiere FrameFilter mit neuen Werten
            if self.frame_filter:
                self.frame_filter.area_detection_time = self.var_ball_lost_bounce.get()
                self.frame_filter.area_detection_threshold = self.var_area_detection_percentage.get() / 100.0
            
            # Aktualisiere SpielsituationenDetector mit neuen Werten
            if self.spielsituationen_detector:
                self.spielsituationen_detector.update_thresholds(
                    goal_ball_lost=self.var_goal_wait.get(),
                    ball_lost=self.var_timeout_wait.get(),
                    game_end=self.var_game_end_wait.get()
                )
            
            # Aktualisiere RegieController mit neuen Werten
            if self.regie_controller:
                self.regie_controller.update_percentages(
                    closeup_percentage=self.var_closeup_percentage.get(),
                    faces_percentage=self.var_faces_percentage.get(),
                    faces_duration=self.var_faces_duration.get()
                )
            
            self.logger.log("Einstellungen wurden geladen.", LogType.SYSTEM)
            # OBS Render-Delay mit geladenem Wert abgleichen (wenn verbunden)
            self._apply_obs_delay_to_obs()
        except Exception as e:
            self.logger.log(f"Fehler beim Laden der Einstellungen: {e}", LogType.SYSTEM)
    
    def save_settings(self):
        """Speichert die aktuellen Einstellungen in die config_program.yaml Datei."""
        try:
            config = load_config()
            
            # Speichere Hauptparameter
            if "main" not in config:
                config["main"] = {}
            config["main"]["obs_delay"] = self.var_obs_delay.get()
            config["main"]["obs_delay_source"] = self.var_obs_delay_source.get().strip() or "ManyCam_Buffer"
            config["main"]["obs_delay_filter"] = self.var_obs_delay_filter.get().strip() or "delay-by-ai-regie"
            config["main"]["y_offset_homologation"] = self.var_y_offset_homologation.get()
            
            # Speichere Tweaks
            if "tweaks" not in config:
                config["tweaks"] = {}
            config["tweaks"]["area_detection_time"] = self.var_ball_lost_bounce.get()
            config["tweaks"]["area_detection_percentage"] = self.var_area_detection_percentage.get()
            
            # Speichere Entscheidungen
            if "decisions" not in config:
                config["decisions"] = {}
            config["decisions"]["goal_wait"] = self.var_goal_wait.get()
            config["decisions"]["timeout_wait"] = self.var_timeout_wait.get()
            config["decisions"]["game_end_wait"] = self.var_game_end_wait.get()
            
            # Speichere Regie
            if "regie" not in config:
                config["regie"] = {}
            config["regie"]["recab_time"] = self.var_recab_time.get()
            config["regie"]["closeup_percentage"] = self.var_closeup_percentage.get()
            config["regie"]["faces_percentage"] = self.var_faces_percentage.get()
            config["regie"]["faces_duration"] = self.var_faces_duration.get()
            
            # Speichere Config
            save_config(config)
            
            # Aktualisiere FrameFilter mit neuen Werten
            if self.frame_filter:
                self.frame_filter.area_detection_time = self.var_ball_lost_bounce.get()
                self.frame_filter.area_detection_threshold = self.var_area_detection_percentage.get() / 100.0
            
            # Aktualisiere SpielsituationenDetector mit neuen Werten
            if self.spielsituationen_detector:
                self.spielsituationen_detector.update_thresholds(
                    goal_ball_lost=self.var_goal_wait.get(),
                    ball_lost=self.var_timeout_wait.get(),
                    game_end=self.var_game_end_wait.get()
                )
            
            # Aktualisiere RegieController mit neuen Werten
            if self.regie_controller:
                self.regie_controller.update_percentages(
                    closeup_percentage=self.var_closeup_percentage.get(),
                    faces_percentage=self.var_faces_percentage.get(),
                    faces_duration=self.var_faces_duration.get()
                )
            
            self.logger.log("Einstellungen wurden gespeichert.", LogType.SYSTEM)
        except Exception as e:
            self.logger.log(f"Fehler beim Speichern der Einstellungen: {e}", LogType.SYSTEM)
    
    def clear_log(self):
        """Löscht den kompletten Inhalt des Log-Textfelds."""
        try:
            self.log_text.config(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.config(state="disabled")
            self.logger.log("Log wurde geleert.", LogType.SYSTEM)
        except Exception as e:
            self.logger.log(f"Fehler beim Leeren des Logs: {e}", LogType.SYSTEM)
    
    def save_log(self):
        """Speichert den aktuellen Log-Inhalt in die Datei Data/log.txt."""
        try:
            # Pfad zur Log-Datei (PyInstaller-kompatibel)
            log_path = resource_path("Data/log.txt")
            
            # Stelle sicher, dass der Data-Ordner existiert
            data_dir = os.path.dirname(log_path)
            if not os.path.exists(data_dir):
                os.makedirs(data_dir)
            
            # Lese den Inhalt aus dem Log-Textfeld
            self.log_text.config(state="normal")
            log_content = self.log_text.get("1.0", "end-1c")  # "end-1c" entfernt das letzte Zeilenende
            self.log_text.config(state="disabled")
            
            # Speichere in Datei
            with open(log_path, "w", encoding="utf-8") as f:
                f.write(log_content)
            
            self.logger.log(f"Log wurde gespeichert: {log_path}", LogType.SYSTEM)
        except Exception as e:
            self.logger.log(f"Fehler beim Speichern des Logs: {e}", LogType.SYSTEM)

    # schließen des Programms
    def on_exit(self):
        # Video-Feed stoppen
        self.stop_video_feed()
        
        # OBS-Verbindung trennen beim Beenden
        if self.obs_controller:
            try:
                self.obs_controller.disconnect()
            except:
                pass
        self.root.destroy()

# ui_main.py - Ende 