# service_f4_regie.py - RegieController für OBS
# Regie-Entscheidungen für OBS-Szenenwechsel

# -------------------
# Imports
# -------------------
import time
import random
import threading
from service_logger import log, LogType
from service_utils import load_config

# -------------------
# RegieController Klasse
# -------------------
class RegieController:
    """
    Trifft Regie-Entscheidungen für OBS-Szenenwechsel basierend auf Spielsituationen und Bereichserkennung.
    """
    
    def __init__(self, obs_controller=None, closeup_percentage=60, faces_percentage=65, faces_duration=3.0):
        """
        Initialisiert den RegieController.
        
        Args:
            obs_controller: OBSController-Instanz (kann None sein)
            closeup_percentage: Prozentsatz für CloseUp-Szenen (Standard: 60)
            faces_percentage: Prozentsatz für Faces-Szene nach Tor (Standard: 65)
            faces_duration: Dauer in Sekunden, wie lange die Faces-Szene nach einem Tor gezeigt wird (Standard: 3.0)
        """
        self.obs_controller = obs_controller
        self.closeup_percentage = closeup_percentage
        self.faces_percentage = faces_percentage
        self.faces_duration = faces_duration
        
        # Zentrale Regie-State-Struktur
        self.regie_state = {
            "current_obs_scene": None,  # Aktuell aktive OBS-Szene (Szenenname)
            "current_ball_area": None,  # Aktuell erkannte Ballbereich
            "current_game_state": None,  # Aktuelle Spielsituation (z.B. "Tor von der 3er_reihe_links")
            "last_scene_change_timestamp": None,  # Zeitpunkt des letzten Szenenwechsels
            "last_logical_state": None,  # Letzter vollständiger logischer Zustand (für Vergleich)
            "last_high_level_state": None,  # Letzter Top-Level-Zustand (Situation/Multiball/Bereich/None)
            "current_regie_decision": None,  # Letzte Regie-Entscheidung (verhindert doppelte Logs)
            "last_handled_area_stable": None  # Letzter stabil behandelter Bereich (verhindert erneute Entscheidungen bei kurzem Verschwinden)
        }
        
        # Lock-Mechanismus für Faces-Szene
        self.scene_lock_active = False  # True wenn Szenenwechsel blockiert sind
        self.scene_lock_until = None  # Zeitpunkt bis zu dem der Lock aktiv ist

        # Multiball-Regie-Block: während Sperre "Overview" erzwingen (throttled),
        # damit es auch nach kurzer OBS-Trennung zuverlässig gesetzt wird.
        self._multiball_last_enforce_ts = 0.0
        self._multiball_enforce_interval = 3.0  # Sekunden
        
        # Tracking
        self.goal_scene_timer = None  # Timer für Tor-Szenen (Faces -> Main)
        self.goal_scene_thread = None  # Thread für verzögerten Szenenwechsel nach Tor
        self.last_handled_situation = None  # Letzte behandelte Spielsituation (verhindert doppelte Behandlung)
        self.last_handled_area = None  # Letzte behandelte Bereichserkennung (verhindert doppelte Behandlung)
        
        # Closeup-Entscheidungen für 3er_reihe_links/rechts (verhindert redundante Entscheidungen)
        self.closeup_decision_3er_links = None  # True = Closeup, False = Main-buffered, None = noch nicht entschieden
        self.closeup_decision_3er_rechts = None  # True = Closeup, False = Main-buffered, None = noch nicht entschieden
        
        # Zufallsentscheidungen für Tor-Situationen (nur einmal pro Zustand)
        self.tor_decision_cache = {}  # Cache für Tor-Entscheidungen: {situation: decision}
        
        # Mapping von Handler-Namen zu Config-Keys
        self.handler_to_key = {
            "Main": "main",
            "Main-buffered": "main-buffered",
            "Right 3bar": "right-3bar",
            "Left 3bar": "left-3bar",
            "Faces": "faces",
            "Overview": "overview",
            "Tournament": "tournament"
        }
        
        # Reverse Mapping: Config-Key zu Handler-Name (für Logging)
        self.key_to_handler = {
            "main": "Main",
            "main-buffered": "Main_buffered",
            "right-3bar": "Right_3bar",
            "left-3bar": "Left_3bar",
            "faces": "Faces",
            "overview": "Overview",
            "tournament": "Tournament"
        }
    
    def set_obs_controller(self, obs_controller):
        """Setzt die OBS-Controller-Instanz."""
        self.obs_controller = obs_controller
        # Aktuelle Szene abrufen, um doppelte Wechsel zu vermeiden
        if obs_controller and obs_controller.connected:
            try:
                current_scene = obs_controller.get_current_scene()
                self.regie_state["current_obs_scene"] = current_scene
            except:
                self.regie_state["current_obs_scene"] = None
    
    def update_percentages(self, closeup_percentage=None, faces_percentage=None, faces_duration=None):
        """
        Aktualisiert die Prozentsätze und Dauer zur Laufzeit.
        
        Args:
            closeup_percentage: Neuer Prozentsatz für CloseUps
            faces_percentage: Neuer Prozentsatz für Faces
            faces_duration: Neue Dauer für Faces-Szene nach Tor in Sekunden
        """
        if closeup_percentage is not None:
            self.closeup_percentage = closeup_percentage
        if faces_percentage is not None:
            self.faces_percentage = faces_percentage
        if faces_duration is not None:
            self.faces_duration = faces_duration
    
    def _get_scene_mapping(self, handler_name):
        """
        Gibt die Szene und den enabled-Status für einen Handler zurück.
        
        Args:
            handler_name: Name des Handlers (z.B. "Main", "Faces", etc.)
        
        Returns:
            tuple: (scene_name, enabled, handler_name_for_log) oder (None, False, None) wenn nicht verfügbar
        """
        config = load_config()
        obs_mappings = config.get("obs_mappings", {})
        
        key = self.handler_to_key.get(handler_name)
        if not key:
            return None, False, None
        
        mapping = obs_mappings.get(key, {})
        scene_name = mapping.get("scene", "")
        enabled = mapping.get("enabled", True)
        handler_name_for_log = self.key_to_handler.get(key, handler_name)
        
        return scene_name, enabled, handler_name_for_log
    
    def _get_handler_for_scene(self, scene_name):
        """
        Gibt den Handler-Namen für einen Szenen-Namen zurück.
        
        Args:
            scene_name: Name der Szene (z.B. "001_OBS-Main_Buffered")
        
        Returns:
            str: Handler-Name (z.B. "Main_buffered") oder scene_name falls nicht gefunden
        """
        if not scene_name:
            return scene_name
        
        config = load_config()
        obs_mappings = config.get("obs_mappings", {})
        
        # Durchsuche alle Mappings
        for key, mapping in obs_mappings.items():
            if mapping.get("scene") == scene_name:
                handler_name = self.key_to_handler.get(key, scene_name)
                return handler_name
        
        # Fallback: gebe Szenenname zurück
        return scene_name
    
    def _switch_scene(self, scene_name, reason):
        """
        Schaltet eine Szene in OBS um, wenn sie nicht bereits aktiv ist (idempotent).
        
        Args:
            scene_name: Name der Szene
            reason: Grund für den Szenenwechsel (für Logging)
        
        Returns:
            bool: True wenn Szene gesetzt wurde, False sonst
        """
        if not scene_name:
            return False
        
        # LOCK-PRÜFUNG: Wenn Lock aktiv ist, blockiere alle Szenenwechsel (außer Main_buffered nach Faces)
        if self.scene_lock_active:
            current_time = time.time()
            if self.scene_lock_until and current_time < self.scene_lock_until:
                # Lock ist noch aktiv - prüfe ob es Main_buffered nach Faces ist (erlaubt)
                handler_name = self._get_handler_for_scene(scene_name)
                if "Main_buffered" not in handler_name or "nach Faces" not in reason:
                    # Nicht erlaubter Szenenwechsel während Lock - ignorieren
                    return False
            else:
                # Lock ist abgelaufen - deaktivieren
                self.scene_lock_active = False
                self.scene_lock_until = None
        
        # IDEMPOTENZ: Prüfe, ob die Szene bereits aktiv ist
        # 1. Prüfe gegen unseren internen State
        if scene_name == self.regie_state["current_obs_scene"]:
            # Szene ist bereits aktiv - keine Aktion nötig
            return False
        
        # 2. Prüfe gegen die tatsächlich aktive OBS-Szene (falls OBS verbunden ist)
        if self.obs_controller and self.obs_controller.connected:
            try:
                actual_current_scene = self.obs_controller.get_current_scene()
                if scene_name == actual_current_scene:
                    # Szene ist bereits aktiv in OBS - State synchronisieren und keine Aktion
                    self.regie_state["current_obs_scene"] = scene_name
                    return False
            except:
                pass  # Bei Fehler weitermachen mit normalem Setzen
        
        if not self.obs_controller or not self.obs_controller.connected:
            handler_name = self._get_handler_for_scene(scene_name)
            log(f"OBS nicht verbunden - kann Szene '{handler_name}' nicht setzen ({reason})", LogType.REGIE)
            return False
        
        try:
            # Prüfe, ob Szene existiert
            scenes = self.obs_controller.get_scene_list()
            if scene_name not in scenes:
                handler_name = self._get_handler_for_scene(scene_name)
                log(f"Szene '{handler_name}' existiert nicht in OBS - übersprungen ({reason})", LogType.REGIE)
                return False
            
            # Erstelle eindeutigen Entscheidungsschlüssel für Regie-Log
            regie_decision_key = f"{scene_name}:{reason}"
            
            # Prüfe, ob diese Regie-Entscheidung bereits getroffen wurde
            if regie_decision_key == self.regie_state["current_regie_decision"]:
                # Gleiche Entscheidung wurde bereits getroffen - kein Log nötig
                # Aber prüfe trotzdem, ob Szene wirklich gesetzt werden muss
                # (könnte sein, dass State nicht synchronisiert ist)
                try:
                    actual_current_scene = self.obs_controller.get_current_scene()
                    if scene_name == actual_current_scene:
                        # Szene ist bereits aktiv - State synchronisieren
                        self.regie_state["current_obs_scene"] = scene_name
                        return False
                except:
                    pass
            
            # Log vor dem Setzen (nur wenn Entscheidung neu ist)
            handler_name = self._get_handler_for_scene(scene_name)
            log(f"Nächste Szene '{handler_name}', weil: ({reason})", LogType.REGIE)
            
            # Szene setzen
            self.obs_controller.set_current_scene(scene_name)
            
            # State aktualisieren
            self.regie_state["current_obs_scene"] = scene_name
            self.regie_state["last_scene_change_timestamp"] = time.time()
            self.regie_state["current_regie_decision"] = regie_decision_key
            
            # Log nach erfolgreichem Setzen (nur wenn Szene tatsächlich gesetzt wurde)
            log(f"Szene '{scene_name}' gesetzt", LogType.OBS)
            return True
        except Exception as e:
            handler_name = self._get_handler_for_scene(scene_name)
            log(f"Fehler beim Setzen der Szene '{handler_name}': {e} ({reason})", LogType.REGIE)
            return False
    
    def _switch_scene_with_fallback(self, primary_handler, fallback_handler, reason):
        """
        Schaltet eine Szene mit Fallback um.
        
        Args:
            primary_handler: Primärer Handler-Name
            fallback_handler: Fallback Handler-Name (kann None sein)
            reason: Grund für den Szenenwechsel
        
        Returns:
            bool: True wenn eine Szene gesetzt wurde
        """
        # Versuche primäre Szene
        scene_name, enabled, _ = self._get_scene_mapping(primary_handler)
        if scene_name and enabled:
            if self._switch_scene(scene_name, reason):
                return True
        
        # Fallback verwenden
        if fallback_handler:
            scene_name, enabled, _ = self._get_scene_mapping(fallback_handler)
            if scene_name and enabled:
                if self._switch_scene(scene_name, f"{reason} (Fallback: {fallback_handler})"):
                    return True
        
        # Letzter Fallback: Main-buffered
        scene_name, enabled, _ = self._get_scene_mapping("Main-buffered")
        if scene_name and enabled:
            if self._switch_scene(scene_name, f"{reason} (Fallback: Main-buffered)"):
                return True
        
        log(f"Aktuelle Szene bleibt aktiv für {reason}", LogType.REGIE)
        return False
    
    def _schedule_scene_switch(self, scene_name, delay_seconds, reason):
        """
        Plant einen verzögerten Szenenwechsel.
        
        Args:
            scene_name: Name der Szene
            delay_seconds: Verzögerung in Sekunden
            reason: Grund für den Szenenwechsel
        """
        # Speichere den logischen Zustand zum Zeitpunkt der Planung
        logical_state_at_schedule = self.regie_state["last_logical_state"]
        
        def delayed_switch():
            time.sleep(delay_seconds)
            # Prüfe, ob sich der logische Zustand geändert hat
            # Wenn ja, sollte die verzögerte Szene nicht mehr gesetzt werden
            if self.regie_state["last_logical_state"] != logical_state_at_schedule:
                # Zustand hat sich geändert - verzögerte Szene nicht mehr setzen
                return
            
            # Prüfe, ob Szene noch gültig ist (nicht None)
            if scene_name:
                # _switch_scene ist idempotent - wird nur gesetzt, wenn nicht bereits aktiv
                if self._switch_scene(scene_name, reason):
                    # Wenn Main_buffered nach Faces gesetzt wurde, aktiviere Lock für weitere 2 Sekunden
                    if "nach Faces" in reason or "nach Overview" in reason:
                        self._activate_scene_lock(2.0)  # 2 Sekunden Lock nach Main_buffered
            self.goal_scene_timer = None
            self.goal_scene_thread = None
        
        # Stoppe vorherigen Timer falls vorhanden
        if self.goal_scene_thread and self.goal_scene_thread.is_alive():
            # Timer läuft noch - überschreibe nicht
            return
        
        self.goal_scene_thread = threading.Thread(target=delayed_switch, daemon=True)
        self.goal_scene_thread.start()
    
    def _activate_scene_lock(self, duration_seconds):
        """
        Aktiviert einen Lock, der alle neuen Szenenwechsel blockiert.
        
        Args:
            duration_seconds: Dauer des Locks in Sekunden
        """
        self.scene_lock_active = True
        self.scene_lock_until = time.time() + duration_seconds
    
    def handle_spiel_beendet(self):
        """Behandelt die Spielsituation 'Spiel beendet'."""
        self._switch_scene_with_fallback(
            "Tournament",
            "Overview",
            "Spielsituation: Spiel beendet"
        )
    
    def handle_timeout(self):
        """Behandelt die Spielsituation 'timeout' (ball_ist_weg)."""
        self._switch_scene_with_fallback(
            "Overview",
            "Tournament",
            "Spielsituation: timeout"
        )
    
    def handle_multiball(self):
        """Behandelt Multiball: Regie ausgesetzt, Übersicht zeigen (Fallback: Main_buffered)."""
        # Vorgabe: Während Multiball-Sperre immer "overview", sonst "Main_buffered".
        self._switch_scene_with_fallback(
            "Overview",
            None,
            "Multiball > Regie ausgesetzt"
        )
    
    def handle_area_3er_reihe_links(self):
        """Behandelt Bereichserkennung 'Ball auf der 3er_reihe_links'."""
        # Entscheidung nur einmal treffen, wenn noch nicht entschieden wurde
        if self.closeup_decision_3er_links is None:
            # Prozentsatz-basierte Entscheidung
            self.closeup_decision_3er_links = random.randint(1, 100) <= self.closeup_percentage
            
            # Entscheidung sofort umsetzen
            if self.closeup_decision_3er_links:
                scene_name, enabled, _ = self._get_scene_mapping("Left 3bar")
                if scene_name and enabled:
                    # Prozentsatz in Log anzeigen
                    self._switch_scene(scene_name, f"({self.closeup_percentage}%)")
                else:
                    # Fallback
                    self._switch_scene_with_fallback(
                        "Main-buffered",
                        None,
                        "Bereichserkennung: 3er_reihe_links (CloseUp nicht verfügbar)"
                    )
            else:
                # Log nur einmal schreiben, wenn Entscheidung gerade getroffen wurde
                log(f"CloseUp für 3er_reihe_links übersprungen ({100 - self.closeup_percentage}%)", LogType.REGIE)
        # Wenn Entscheidung bereits getroffen wurde, wird nichts gemacht (verhindert redundante Aufrufe)
    
    def handle_area_3er_reihe_rechts(self):
        """Behandelt Bereichserkennung 'Ball auf der 3er_reihe_rechts'."""
        # Entscheidung nur einmal treffen, wenn noch nicht entschieden wurde
        if self.closeup_decision_3er_rechts is None:
            # Prozentsatz-basierte Entscheidung
            self.closeup_decision_3er_rechts = random.randint(1, 100) <= self.closeup_percentage
            
            # Entscheidung sofort umsetzen
            if self.closeup_decision_3er_rechts:
                scene_name, enabled, _ = self._get_scene_mapping("Right 3bar")
                if scene_name and enabled:
                    # Prozentsatz in Log anzeigen
                    self._switch_scene(scene_name, f"({self.closeup_percentage}%)")
                else:
                    # Fallback
                    self._switch_scene_with_fallback(
                        "Main-buffered",
                        None,
                        "Bereichserkennung: 3er_reihe_rechts (CloseUp nicht verfügbar)"
                    )
            else:
                # Log nur einmal schreiben, wenn Entscheidung gerade getroffen wurde
                log(f"CloseUp für 3er_reihe_rechts übersprungen ({100 - self.closeup_percentage}%)", LogType.REGIE)
        # Wenn Entscheidung bereits getroffen wurde, wird nichts gemacht (verhindert redundante Aufrufe)
    
    def handle_area_verteidigung_links(self):
        """Behandelt Bereichserkennung 'Ball auf der verteidigung_links'."""
        self._switch_scene_with_fallback(
            "Main-buffered",
            None,
            "Bereichserkennung: verteidigung_links"
        )
    
    def handle_area_verteidigung_rechts(self):
        """Behandelt Bereichserkennung 'Ball auf der verteidigung_rechts'."""
        self._switch_scene_with_fallback(
            "Main-buffered",
            None,
            "Bereichserkennung: verteidigung_rechts"
        )
    
    def handle_area_5er_reihe_links(self):
        """Behandelt Bereichserkennung 'Ball auf der 5er_reihe_links'."""
        self._switch_scene_with_fallback(
            "Main-buffered",
            None,
            "Bereichserkennung: 5er_reihe_links"
        )
    
    def handle_area_5er_reihe_rechts(self):
        """Behandelt Bereichserkennung 'Ball auf der 5er_reihe_rechts'."""
        self._switch_scene_with_fallback(
            "Main-buffered",
            None,
            "Bereichserkennung: 5er_reihe_rechts"
        )
    
    def handle_tor_3er_reihe_links(self):
        """Behandelt Spielsituation 'Tor von der 3er_reihe_links'."""
        # Zufallslogik nur einmal pro Zustand auswerten
        situation_key = "Tor von der 3er_reihe_links"
        if situation_key not in self.tor_decision_cache:
            # Entscheidung noch nicht getroffen - jetzt auswerten
            self.tor_decision_cache[situation_key] = random.randint(1, 100) <= self.faces_percentage
        
        # Prozentsatz-basierte Entscheidung für Faces (aus Cache)
        if self.tor_decision_cache[situation_key]:
            scene_name, enabled, _ = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                if self._switch_scene(scene_name, "Spielsituation: Tor von der 3er_reihe_links"):
                    # Lock aktivieren für die Dauer der Faces-Szene
                    self._activate_scene_lock(self.faces_duration)
                # Nach konfigurierbarer Zeit zu Main-buffered wechseln
                main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        self.faces_duration,
                        "Spielsituation: Tor von der 3er_reihe_links (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled, _ = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der 3er_reihe_links (Faces nicht verfügbar)")
                    main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            self.faces_duration,
                            "Spielsituation: Tor von der 3er_reihe_links (nach Overview)"
                        )
                else:
                    # Direkt Main-buffered
                    self._switch_scene_with_fallback(
                        "Main-buffered",
                        None,
                        "Spielsituation: Tor von der 3er_reihe_links (Faces und Overview nicht verfügbar)"
                    )
        else:
            log(f"Faces übersprungen ({100 - self.faces_percentage}%)", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der 3er_reihe_links (Faces übersprungen)"
            )
    
    def handle_tor_3er_reihe_rechts(self):
        """Behandelt Spielsituation 'Tor von der 3er_reihe_rechts'."""
        # Zufallslogik nur einmal pro Zustand auswerten
        situation_key = "Tor von der 3er_reihe_rechts"
        if situation_key not in self.tor_decision_cache:
            # Entscheidung noch nicht getroffen - jetzt auswerten
            self.tor_decision_cache[situation_key] = random.randint(1, 100) <= self.faces_percentage
        
        # Prozentsatz-basierte Entscheidung für Faces (aus Cache)
        if self.tor_decision_cache[situation_key]:
            scene_name, enabled, _ = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                if self._switch_scene(scene_name, "Spielsituation: Tor von der 3er_reihe_rechts"):
                    # Lock aktivieren für die Dauer der Faces-Szene
                    self._activate_scene_lock(self.faces_duration)
                # Nach konfigurierbarer Zeit zu Main-buffered wechseln
                main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        self.faces_duration,
                        "Spielsituation: Tor von der 3er_reihe_rechts (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled, _ = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der 3er_reihe_rechts (Faces nicht verfügbar)")
                    main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            self.faces_duration,
                            "Spielsituation: Tor von der 3er_reihe_rechts (nach Overview)"
                        )
                else:
                    # Direkt Main-buffered
                    self._switch_scene_with_fallback(
                        "Main-buffered",
                        None,
                        "Spielsituation: Tor von der 3er_reihe_rechts (Faces und Overview nicht verfügbar)"
                    )
        else:
            log(f"Faces übersprungen ({100 - self.faces_percentage}%)", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der 3er_reihe_rechts (Faces übersprungen)"
            )
    
    def handle_tor_verteidigung_links(self):
        """Behandelt Spielsituation 'Tor von der verteidigung_links'."""
        # Zufallslogik nur einmal pro Zustand auswerten
        situation_key = "Tor von der verteidigung_links"
        if situation_key not in self.tor_decision_cache:
            # Entscheidung noch nicht getroffen - jetzt auswerten
            self.tor_decision_cache[situation_key] = random.randint(1, 100) <= self.faces_percentage
        
        # Prozentsatz-basierte Entscheidung für Faces (aus Cache)
        if self.tor_decision_cache[situation_key]:
            scene_name, enabled, _ = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                if self._switch_scene(scene_name, "Spielsituation: Tor von der verteidigung_links"):
                    # Lock aktivieren für die Dauer der Faces-Szene
                    self._activate_scene_lock(self.faces_duration)
                # Nach konfigurierbarer Zeit zu Main-buffered wechseln
                main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        self.faces_duration,
                        "Spielsituation: Tor von der verteidigung_links (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled, _ = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der verteidigung_links (Faces nicht verfügbar)")
                    main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            self.faces_duration,
                            "Spielsituation: Tor von der verteidigung_links (nach Overview)"
                        )
                else:
                    # Direkt Main-buffered
                    self._switch_scene_with_fallback(
                        "Main-buffered",
                        None,
                        "Spielsituation: Tor von der verteidigung_links (Faces und Overview nicht verfügbar)"
                    )
        else:
            log(f"Faces übersprungen({100 - self.faces_percentage}%)", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der verteidigung_links (Faces übersprungen)"
            )
    
    def handle_tor_verteidigung_rechts(self):
        """Behandelt Spielsituation 'Tor von der verteidigung_rechts'."""
        # Zufallslogik nur einmal pro Zustand auswerten
        situation_key = "Tor von der verteidigung_rechts"
        if situation_key not in self.tor_decision_cache:
            # Entscheidung noch nicht getroffen - jetzt auswerten
            self.tor_decision_cache[situation_key] = random.randint(1, 100) <= self.faces_percentage
        
        # Prozentsatz-basierte Entscheidung für Faces (aus Cache)
        if self.tor_decision_cache[situation_key]:
            scene_name, enabled, _ = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                if self._switch_scene(scene_name, "Spielsituation: Tor von der verteidigung_rechts"):
                    # Lock aktivieren für die Dauer der Faces-Szene
                    self._activate_scene_lock(self.faces_duration)
                # Nach konfigurierbarer Zeit zu Main-buffered wechseln
                main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        self.faces_duration,
                        "Spielsituation: Tor von der verteidigung_rechts (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled, _ = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der verteidigung_rechts (Faces nicht verfügbar)")
                    main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            self.faces_duration,
                            "Spielsituation: Tor von der verteidigung_rechts (nach Overview)"
                        )
                else:
                    # Direkt Main-buffered
                    self._switch_scene_with_fallback(
                        "Main-buffered",
                        None,
                        "Spielsituation: Tor von der verteidigung_rechts (Faces und Overview nicht verfügbar)"
                    )
        else:
            log(f"Faces übersprungen({100 - self.faces_percentage}%)", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der verteidigung_rechts (Faces übersprungen)"
            )
    
    def handle_tor_5er_reihe_links(self):
        """Behandelt Spielsituation 'Tor von der 5er_reihe_links'."""
        # Zufallslogik nur einmal pro Zustand auswerten
        situation_key = "Tor von der 5er_reihe_links"
        if situation_key not in self.tor_decision_cache:
            # Entscheidung noch nicht getroffen - jetzt auswerten
            self.tor_decision_cache[situation_key] = random.randint(1, 100) <= self.faces_percentage
        
        # Prozentsatz-basierte Entscheidung für Faces (aus Cache)
        if self.tor_decision_cache[situation_key]:
            scene_name, enabled, _ = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                if self._switch_scene(scene_name, "Spielsituation: Tor von der 5er_reihe_links"):
                    # Lock aktivieren für die Dauer der Faces-Szene
                    self._activate_scene_lock(self.faces_duration)
                # Nach konfigurierbarer Zeit zu Main-buffered wechseln
                main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        self.faces_duration,
                        "Spielsituation: Tor von der 5er_reihe_links (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled, _ = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der 5er_reihe_links (Faces nicht verfügbar)")
                    main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            self.faces_duration,
                            "Spielsituation: Tor von der 5er_reihe_links (nach Overview)"
                        )
                else:
                    # Direkt Main-buffered
                    self._switch_scene_with_fallback(
                        "Main-buffered",
                        None,
                        "Spielsituation: Tor von der 5er_reihe_links (Faces und Overview nicht verfügbar)"
                    )
        else:
            log(f"Faces übersprungen({100 - self.faces_percentage}%)", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der 5er_reihe_links (Faces übersprungen)"
            )
    
    def handle_tor_5er_reihe_rechts(self):
        """Behandelt Spielsituation 'Tor von der 5er_reihe_rechts'."""
        # Zufallslogik nur einmal pro Zustand auswerten
        situation_key = "Tor von der 5er_reihe_rechts"
        if situation_key not in self.tor_decision_cache:
            # Entscheidung noch nicht getroffen - jetzt auswerten
            self.tor_decision_cache[situation_key] = random.randint(1, 100) <= self.faces_percentage
        
        # Prozentsatz-basierte Entscheidung für Faces (aus Cache)
        if self.tor_decision_cache[situation_key]:
            scene_name, enabled, _ = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                if self._switch_scene(scene_name, "Spielsituation: Tor von der 5er_reihe_rechts"):
                    # Lock aktivieren für die Dauer der Faces-Szene
                    self._activate_scene_lock(self.faces_duration)
                # Nach konfigurierbarer Zeit zu Main-buffered wechseln
                main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        self.faces_duration,
                        "Spielsituation: Tor von der 5er_reihe_rechts (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled, _ = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der 5er_reihe_rechts (Faces nicht verfügbar)")
                    main_scene, _, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            self.faces_duration,
                            "Spielsituation: Tor von der 5er_reihe_rechts (nach Overview)"
                        )
                else:
                    # Direkt Main-buffered
                    self._switch_scene_with_fallback(
                        "Main-buffered",
                        None,
                        "Spielsituation: Tor von der 5er_reihe_rechts (Faces und Overview nicht verfügbar)"
                    )
        else:
            log(f"Faces übersprungen({100 - self.faces_percentage}%)", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der 5er_reihe_rechts (Faces übersprungen)"
            )
    
    def _get_logical_state_key(self, current_area, spielsituation, multiball_detected):
        """
        Erstellt einen eindeutigen Schlüssel für den logischen Zustand.
        
        Args:
            current_area: Aktuell erkannte Bereich
            spielsituation: Aktuelle Spielsituation
            multiball_detected: True wenn Multiball erkannt wurde
        
        Returns:
            str: Eindeutiger Schlüssel für den logischen Zustand
        """
        # Priorität: Spielsituationen > Multiball > Bereichserkennung
        if spielsituation:
            return f"situation:{spielsituation}"
        elif multiball_detected:
            return "multiball"
        elif current_area and current_area != "ball_ist_weg":
            # WICHTIG: Der logische Zustand darf NICHT von einer Zufallsentscheidung pro Frame abhängen.
            # Die CloseUp-Entscheidung (3er links/rechts) wird *einmalig beim Eintritt* getroffen
            # und danach nicht erneut ausgewürfelt, solange der Bereich gleich bleibt.
            return f"area:{current_area}"
        else:
            return "none"

    def _get_high_level_state_key(self, current_area, spielsituation, multiball_detected):
        """
        Top-Level-State für Reset-Entscheidungen.
        Dieser Key ist absichtlich gröber als _get_logical_state_key und wird genutzt, um
        Caches/Entscheidungen nur dann zu resetten, wenn wirklich ein neuer Zustand eintritt.
        """
        if spielsituation:
            return f"situation:{spielsituation}"
        if multiball_detected:
            return "multiball"
        if current_area and current_area != "ball_ist_weg":
            return f"area:{current_area}"
        return "none"
    
    def _reset_state_for_new_situation(self):
        """Setzt alle State-Variablen zurück, wenn eine neue Situation eintritt."""
        self.closeup_decision_3er_links = None
        self.closeup_decision_3er_rechts = None
        self.tor_decision_cache.clear()  # Cache leeren bei neuer Situation
        self.regie_state["current_regie_decision"] = None  # Reset Regie-Entscheidung für neue Situation
    
    def check_regie_decision(self, current_area, spielsituation, multiball_detected):
        """
        Prüft Regie-Entscheidungen basierend auf aktueller Situation.
        Entscheidungen werden nur bei Änderungen des logischen Zustands getroffen.
        
        Args:
            current_area: Aktuell erkannte Bereich (vom FrameFilter)
            spielsituation: Aktuelle Spielsituation (vom SpielsituationenDetector)
            multiball_detected: True wenn Multiball erkannt wurde
        """
        # Multiball hat Vorrang: Locks aufheben (Notfall/Block), damit Overview gesetzt werden kann.
        if multiball_detected and self.scene_lock_active:
            self.scene_lock_active = False
            self.scene_lock_until = None

        # LOCK-PRÜFUNG: Wenn Lock aktiv ist, blockiere alle neuen Regie-Entscheidungen
        # (außer Multiball, siehe oben)
        if self.scene_lock_active:
            current_time = time.time()
            if self.scene_lock_until and current_time < self.scene_lock_until:
                # Lock ist noch aktiv - keine neuen Entscheidungen
                return
            else:
                # Lock ist abgelaufen - deaktivieren
                self.scene_lock_active = False
                self.scene_lock_until = None
        
        # Erstelle logischen Zustandsschlüssel
        logical_state = self._get_logical_state_key(current_area, spielsituation, multiball_detected)

        # Top-Level-State: nur bei echten Wechseln State/Caches zurücksetzen.
        # Sonst würden wir z.B. die einmalig getroffene CloseUp-Entscheidung wieder löschen
        # und pro Frame neu würfeln (-> Flackern + redundante OBS-Set-Calls).
        high_level_state = self._get_high_level_state_key(current_area, spielsituation, multiball_detected)
        if high_level_state != self.regie_state.get("last_high_level_state"):
            self._reset_state_for_new_situation()
            self.regie_state["last_high_level_state"] = high_level_state
        
        # Multiball-Sperre: Regie für die Sperrdauer aussetzen und Szene erzwingen (throttled),
        # auch wenn der logische Zustand gleich bleibt (z.B. wenn OBS kurz getrennt war).
        if multiball_detected:
            # State aktualisieren (wichtig, damit geplante Delays sauber invalidiert werden)
            self.regie_state["current_ball_area"] = current_area if current_area and current_area != "ball_ist_weg" else None
            self.regie_state["current_game_state"] = spielsituation
            self.regie_state["last_logical_state"] = logical_state

            now = time.time()
            if now - self._multiball_last_enforce_ts >= self._multiball_enforce_interval:
                self._multiball_last_enforce_ts = now
                self.handle_multiball()

            self.last_handled_situation = "Multiball"
            self.last_handled_area = None
            return

        # Prüfe, ob sich der logische Zustand geändert hat
        if logical_state == self.regie_state["last_logical_state"]:
            # Zustand unverändert - keine Aktion nötig
            return
        
        # WICHTIG: Für Bereichserkennung prüfen, ob sich der Bereich wirklich geändert hat
        # (verhindert erneute Entscheidungen bei kurzem Verschwinden des Balls)
        if current_area and current_area != "ball_ist_weg":
            # Wenn der Bereich gleich bleibt wie der letzte stabile Bereich
            if current_area == self.regie_state["last_handled_area_stable"]:
                # Bereich ist gleich - prüfe ob sich die Entscheidung wirklich geändert hat
                if logical_state.startswith("area:"):
                    last_state = self.regie_state["last_logical_state"]
                    # Wenn der letzte Zustand auch für denselben Bereich war
                    if last_state and last_state.startswith(f"area:{current_area}"):
                        # Prüfe ob es nur ein Übergang von pending zu closeup/main ist
                        # (das ist OK - Entscheidung wurde getroffen)
                        if last_state.endswith(":pending") and not logical_state.endswith(":pending"):
                            # OK: Entscheidung wurde getroffen (pending -> closeup/main)
                            pass
                        elif logical_state == last_state:
                            # Bereich und Entscheidung gleich - keine neue Aktion
                            return
                        # Wenn sich der Bereich nicht geändert hat, aber die Entscheidung anders ist
                        # (z.B. closeup -> main), dann ist das ein neuer Zustand
                    elif not last_state or not last_state.startswith(f"area:{current_area}"):
                        # Letzter Zustand war nicht für diesen Bereich (z.B. "none" oder anderer Bereich)
                        # Aber der Bereich ist gleich wie der stabile Bereich - das bedeutet der Ball
                        # war kurz weg und ist wieder da. Keine neue Entscheidung nötig, wenn die
                        # Entscheidung bereits getroffen wurde.
                        if logical_state.endswith(":pending"):
                            # Entscheidung noch nicht getroffen - OK, neue Entscheidung treffen
                            pass
                        else:
                            # Entscheidung bereits getroffen - keine neue Aktion nötig
                            return
        
        # State aktualisieren
        self.regie_state["current_ball_area"] = current_area if current_area and current_area != "ball_ist_weg" else None
        self.regie_state["current_game_state"] = spielsituation
        self.regie_state["last_logical_state"] = logical_state
        
        # Priorität: Spielsituationen > Multiball > Bereichserkennung
        
        # 1. Spiel beendet
        if spielsituation == "Spiel beendet":
            self.handle_spiel_beendet()
            self.last_handled_situation = "Spiel beendet"
            self.last_handled_area = None
            return
        
        # 2. timeout (ball_ist_weg)
        if spielsituation == "ball_ist_weg":
            self.handle_timeout()
            self.last_handled_situation = "ball_ist_weg"
            self.last_handled_area = None
            return
        
        # 3. Multiball wird oben vor dem "unchanged"-Return behandelt.
        
        # 4. Tor-Situationen (hohe Priorität)
        if spielsituation and spielsituation.startswith("Tor von der"):
            if spielsituation == "Tor von der 3er_reihe_links":
                self.handle_tor_3er_reihe_links()
            elif spielsituation == "Tor von der 3er_reihe_rechts":
                self.handle_tor_3er_reihe_rechts()
            elif spielsituation == "Tor von der verteidigung_links":
                self.handle_tor_verteidigung_links()
            elif spielsituation == "Tor von der verteidigung_rechts":
                self.handle_tor_verteidigung_rechts()
            elif spielsituation == "Tor von der 5er_reihe_links":
                self.handle_tor_5er_reihe_links()
            elif spielsituation == "Tor von der 5er_reihe_rechts":
                self.handle_tor_5er_reihe_rechts()
            self.last_handled_situation = spielsituation
            self.last_handled_area = None
            return
        
        # 5. Bereichserkennung (nur wenn keine Spielsituation aktiv)
        if current_area and current_area != "ball_ist_weg":
            # Handler aufrufen (nur wenn sich der Bereich geändert hat - wird durch logischen Zustand sichergestellt)
            if current_area == "3er_reihe_links":
                self.handle_area_3er_reihe_links()
            elif current_area == "3er_reihe_rechts":
                self.handle_area_3er_reihe_rechts()
            elif current_area == "verteidigung_links":
                self.handle_area_verteidigung_links()
            elif current_area == "verteidigung_rechts":
                self.handle_area_verteidigung_rechts()
            elif current_area == "5er_reihe_links":
                self.handle_area_5er_reihe_links()
            elif current_area == "5er_reihe_rechts":
                self.handle_area_5er_reihe_rechts()
            
            self.last_handled_area = current_area
            # Speichere als stabilen Bereich (für Vergleich bei kurzem Verschwinden)
            self.regie_state["last_handled_area_stable"] = current_area
            self.last_handled_situation = None
        else:
            # Kein Bereich oder ball_ist_weg - aber behalte letzten stabilen Bereich
            # (wird nur zurückgesetzt wenn wirklich ein neuer Bereich erkannt wird)
            self.last_handled_area = None
# service_f4_regie.py - Ende 