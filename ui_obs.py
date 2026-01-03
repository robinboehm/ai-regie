# ui_obs.py:

# -------------------
# Imports
# -------------------
import tkinter as tk
from tkinter import ttk, messagebox
import importlib.util
from service_obs_controller import OBSController
from service_utils import load_config, save_config

# Import LogType aus var_log-types.py (Dateiname mit Bindestrich)
import os
_log_types_path = os.path.join(os.path.dirname(__file__), "var_log-types.py")
spec = importlib.util.spec_from_file_location("var_log_types", _log_types_path)
var_log_types = importlib.util.module_from_spec(spec)
spec.loader.exec_module(var_log_types)
LogType = var_log_types.LogType

# -------------------
# Programmstart
# -------------------

def open_obs_settings(root, app_ui=None):
    """OBS Settings-Fenster: Verbindung + Szenen-Mappings."""
    win = tk.Toplevel(root)
    win.title("OBS Steuerung")
    win.geometry("650x550")
    win.transient(root)  # Fenster bleibt über dem Hauptfenster

    # OBS Controller Instanz (wird bei Verbindung erstellt)
    obs_controller = None

    # Config laden
    config = load_config()
    obs_config = config.get("obs", {})
    obs_mappings = config.get("obs_mappings", {})

    frm = ttk.Frame(win, padding=10)
    frm.pack(fill="both", expand=True, padx=10, pady=10)

    # --- Verbindungsdaten ---
    connection_frame = ttk.LabelFrame(frm, text="OBS Verbindung", padding=10)
    connection_frame.pack(fill="x", pady=5)

    # Status-Label
    status_label = ttk.Label(connection_frame, text="Status: Nicht verbunden", foreground="red")
    status_label.grid(row=0, column=0, columnspan=2, sticky="w", pady=5)

    ttk.Label(connection_frame, text="Host:").grid(row=1, column=0, sticky="w", pady=5)
    host_e = ttk.Entry(connection_frame, width=30)
    host_e.grid(row=1, column=1, sticky="ew", padx=5, pady=5)
    host_e.insert(0, obs_config.get("host", "localhost"))

    ttk.Label(connection_frame, text="Port:").grid(row=2, column=0, sticky="w", pady=5)
    port_e = ttk.Entry(connection_frame, width=30)
    port_e.grid(row=2, column=1, sticky="ew", padx=5, pady=5)
    port_e.insert(0, str(obs_config.get("port", 4455)))

    ttk.Label(connection_frame, text="Password:").grid(row=3, column=0, sticky="w", pady=5)
    pw_e = ttk.Entry(connection_frame, show="*", width=30)
    pw_e.grid(row=3, column=1, sticky="ew", padx=5, pady=5)
    pw_e.insert(0, obs_config.get("password", ""))

    connection_frame.columnconfigure(1, weight=1)

    # --- Szenen-Mappings ---
    scenes_frame = ttk.LabelFrame(frm, text="Szenen-Mappings", padding=10)
    scenes_frame.pack(fill="both", expand=True, pady=5)

    # Szenenliste (wird später gefüllt, wenn verbunden)
    scenes = []

    mapping_vars = {}     # area_key -> StringVar (Szenenname)
    enable_vars = {}      # area_key -> BooleanVar (aktiv?)
    mapping_widgets = {}  # area_key -> Combobox-Widget

    area_rows = [
        ("main",      "Main"),
        ("main-buffered", "Main-buffered"),
        ("right-3bar","Right 3bar"),
        ("left-3bar", "Left 3bar"),
        ("faces",     "Faces"),
        ("overview",  "Overview"),
        ("tournament","Tournament"),
    ]

    for area_key, label_text in area_rows:
        frame_row = ttk.Frame(scenes_frame)
        frame_row.pack(fill="x", pady=2)

        # Checkbox: aktiviert / deaktiviert
        mapping_data = obs_mappings.get(area_key, {})
        enabled = tk.BooleanVar(value=mapping_data.get("enabled", True))
        chk = ttk.Checkbutton(frame_row, variable=enabled)
        chk.pack(side="left", padx=4)
        enable_vars[area_key] = enabled

        # Label
        ttk.Label(frame_row, text=label_text, width=15, anchor="w").pack(side="left")

        # Combobox mit Szenennamen
        var = tk.StringVar(value=mapping_data.get("scene", ""))
        cb = ttk.Combobox(frame_row, textvariable=var, values=scenes, width=25)
        cb.pack(side="left", padx=4, fill="x", expand=True)
        mapping_vars[area_key] = var
        mapping_widgets[area_key] = cb

        # Button: Szene sofort setzen
        def make_switch_func(area=area_key, get_var=lambda v=var: v.get()):
            def _switch():
                if not obs_controller or not obs_controller.connected:
                    messagebox.showwarning("OBS", "Nicht mit OBS verbunden.")
                    return
                
                scene_name = get_var()
                if scene_name:
                    try:
                        obs_controller.set_current_scene(scene_name)
                        messagebox.showinfo("OBS", f"Szene '{scene_name}' wurde gesetzt.")
                        if app_ui and hasattr(app_ui, 'add_log'):
                            app_ui.add_log(f"OBS Szene manuell gesetzt: {scene_name}", LogType.OBS)
                    except Exception as e:
                        messagebox.showerror("OBS Fehler", f"Fehler beim Setzen der Szene: {e}")
                else:
                    messagebox.showwarning("OBS", "Bitte wählen Sie eine Szene aus.")
            return _switch

        ttk.Button(frame_row, text="Szene setzen", command=make_switch_func()).pack(side="left", padx=4)

    # --- Funktion zum Aktualisieren der Szenenliste ---
    def update_scenes_list():
        """Aktualisiert die Szenenliste in allen Comboboxen."""
        if obs_controller and obs_controller.connected:
            scenes_local = obs_controller.get_scene_list() or []
            for area_key, cb in mapping_widgets.items():
                cb["values"] = scenes_local
            return scenes_local
        return []

    # --- OBS-Verbindung trennen ---
    def do_disconnect():
        nonlocal obs_controller
        if obs_controller and obs_controller.connected:
            try:
                obs_controller.disconnect()
                obs_controller = None
                status_label.config(text="Status: Getrennt", foreground="red")
                # Status in app_ui aktualisieren
                if app_ui and hasattr(app_ui, 'set_obs_controller'):
                    app_ui.set_obs_controller(None)
                messagebox.showinfo("OBS", "Verbindung zu OBS getrennt.")
                if app_ui and hasattr(app_ui, 'add_log'):
                    app_ui.add_log("OBS Verbindung getrennt", LogType.OBS)
            except Exception as e:
                messagebox.showerror("OBS Disconnect Error", f"Fehler beim Trennen: {e}")
        else:
            messagebox.showwarning("OBS", "Keine aktive Verbindung.")

    # --- OBS verbinden ---
    def do_connect():
        nonlocal obs_controller
        host = host_e.get().strip()
        port_str = port_e.get().strip()
        pw = pw_e.get()

        if not host:
            messagebox.showerror("OBS", "Bitte geben Sie einen Host ein.")
            return

        try:
            port = int(port_str)
        except ValueError:
            messagebox.showerror("OBS", "Bitte geben Sie eine gültige Port-Nummer ein.")
            return

        # Falls bereits eine Verbindung existiert, trennen
        if obs_controller:
            try:
                obs_controller.disconnect()
            except:
                pass

        # Neue Verbindung herstellen
        status_label.config(text="Status: Verbinde...", foreground="orange")
        win.update()
        
        try:
            obs_controller = OBSController(host, port, pw)
            
            if obs_controller.connected:
                status_label.config(text=f"Status: Verbunden ({host}:{port})", foreground="green")
                scenes_list = update_scenes_list()
                messagebox.showinfo("OBS", f"✅ Erfolgreich mit OBS verbunden.\n{len(scenes_list)} Szenen gefunden.")
                # OBS-Controller an app_ui übergeben, damit der Status angezeigt wird
                if app_ui and hasattr(app_ui, 'set_obs_controller'):
                    app_ui.set_obs_controller(obs_controller)
                if app_ui and hasattr(app_ui, 'add_log'):
                    app_ui.add_log(f"✅ Erfolgreich mit OBS verbunden ({host}:{port})", LogType.OBS)
            else:
                status_label.config(text="Status: Verbindung fehlgeschlagen", foreground="red")
                messagebox.showerror("OBS", "❌ Verbindung zu OBS fehlgeschlagen.\nBitte Host/Port/Passwort prüfen.")
                obs_controller = None
                # Status auf nicht verbunden setzen
                if app_ui and hasattr(app_ui, 'set_obs_controller'):
                    app_ui.set_obs_controller(None)
                if app_ui and hasattr(app_ui, 'add_log'):
                    app_ui.add_log(f"❌ OBS Verbindung fehlgeschlagen ({host}:{port})", LogType.OBS)
        except Exception as e:
            status_label.config(text="Status: Fehler", foreground="red")
            messagebox.showerror("OBS", f"❌ Fehler bei der Verbindung: {e}")
            obs_controller = None
            # Status auf nicht verbunden setzen
            if app_ui and hasattr(app_ui, 'set_obs_controller'):
                app_ui.set_obs_controller(None)
            if app_ui and hasattr(app_ui, 'add_log'):
                app_ui.add_log(f"❌ OBS Verbindungsfehler: {e}", LogType.OBS)

    # --- Settings speichern ---
    def do_save():
        # OBS-Config speichern
        config_local = load_config()
        obs_cfg = config_local.setdefault("obs", {})
        obs_cfg["host"] = host_e.get().strip()
        try:
            obs_cfg["port"] = int(port_e.get().strip())
        except ValueError:
            messagebox.showerror("OBS", "Ungültige Port-Nummer.")
            return
        obs_cfg["password"] = pw_e.get()

        # OBS-Mappings speichern
        mappings = {}
        for area_key in mapping_vars:
            mappings[area_key] = {
                "scene": mapping_vars[area_key].get(),
                "enabled": enable_vars[area_key].get()
            }
        config_local["obs_mappings"] = mappings

        try:
            save_config(config_local)
            messagebox.showinfo("OBS Settings", "Settings erfolgreich gespeichert.")
            if app_ui and hasattr(app_ui, 'add_log'):
                app_ui.add_log("OBS Settings gespeichert", LogType.OBS)
        except Exception as e:
            messagebox.showerror("OBS Settings", f"Fehler beim Speichern: {e}")

    # --- Mappings aus Config laden ---
    def load_from_config():
        nonlocal obs_mappings
        try:
            config_local = load_config()
            obs_mappings = config_local.get("obs_mappings", {})
            
            # GUI aktualisieren
            for area_key, var in mapping_vars.items():
                mapping_data = obs_mappings.get(area_key, {})
                var.set(mapping_data.get("scene", ""))
                enable_vars[area_key].set(mapping_data.get("enabled", True))
            
            # OBS-Config auch laden
            obs_cfg = config_local.get("obs", {})
            host_e.delete(0, tk.END)
            host_e.insert(0, obs_cfg.get("host", "localhost"))
            port_e.delete(0, tk.END)
            port_e.insert(0, str(obs_cfg.get("port", 4455)))
            pw_e.delete(0, tk.END)
            pw_e.insert(0, obs_cfg.get("password", ""))
            
            messagebox.showinfo("OBS", "Settings aus Config geladen.")
            if app_ui and hasattr(app_ui, 'add_log'):
                app_ui.add_log("OBS Settings aus Config geladen", LogType.OBS)
        except Exception as e:
            messagebox.showerror("Config Load Error", f"Fehler beim Laden: {e}")

    # --- Buttons unten ---
    btn_frame = ttk.Frame(win)
    btn_frame.pack(fill="x", pady=10, padx=10)

    ttk.Button(btn_frame, text="Verbinden", command=do_connect, width=12).pack(side="left", padx=4)
    ttk.Button(btn_frame, text="Trennen", command=do_disconnect, width=12).pack(side="left", padx=4)
    ttk.Button(btn_frame, text="Speichern", command=do_save, width=12).pack(side="left", padx=4)
    ttk.Button(btn_frame, text="Aus Config laden", command=load_from_config, width=15).pack(side="left", padx=4)
    
    def on_close():
        """Beim Schließen des Fensters nur das Fenster schließen, Verbindung bleibt bestehen."""
        win.destroy()
    
    # Handler für das X-Symbol (Fenster schließen)
    win.protocol("WM_DELETE_WINDOW", on_close)
    
    ttk.Button(btn_frame, text="Schließen", command=on_close, width=12).pack(side="right", padx=4)
    
    # Die Settings werden bereits beim Erstellen der UI-Elemente aus obs_mappings geladen
    # (siehe Zeile 91 und 101, wo mapping_data verwendet wird)