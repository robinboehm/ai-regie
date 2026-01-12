# service_f4_regie.py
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
    
    def __init__(self, obs_controller=None, closeup_percentage=60, faces_percentage=65):
        """
        Initialisiert den RegieController.
        
        Args:
            obs_controller: OBSController-Instanz (kann None sein)
            closeup_percentage: Prozentsatz für CloseUp-Szenen (Standard: 60)
            faces_percentage: Prozentsatz für Faces-Szene nach Tor (Standard: 65)
        """
        self.obs_controller = obs_controller
        self.closeup_percentage = closeup_percentage
        self.faces_percentage = faces_percentage
        
        # Tracking
        self.last_scene = None  # Letzte gesetzte Szene (verhindert doppelte Wechsel)
        self.goal_scene_timer = None  # Timer für Tor-Szenen (Faces -> Main)
        self.goal_scene_thread = None  # Thread für verzögerten Szenenwechsel nach Tor
        self.last_handled_situation = None  # Letzte behandelte Spielsituation (verhindert doppelte Behandlung)
        self.last_handled_area = None  # Letzte behandelte Bereichserkennung (verhindert doppelte Behandlung)
        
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
    
    def set_obs_controller(self, obs_controller):
        """Setzt die OBS-Controller-Instanz."""
        self.obs_controller = obs_controller
        # Aktuelle Szene abrufen, um doppelte Wechsel zu vermeiden
        if obs_controller and obs_controller.connected:
            try:
                self.last_scene = obs_controller.get_current_scene()
            except:
                self.last_scene = None
    
    def update_percentages(self, closeup_percentage=None, faces_percentage=None):
        """
        Aktualisiert die Prozentsätze zur Laufzeit.
        
        Args:
            closeup_percentage: Neuer Prozentsatz für CloseUps
            faces_percentage: Neuer Prozentsatz für Faces
        """
        if closeup_percentage is not None:
            self.closeup_percentage = closeup_percentage
        if faces_percentage is not None:
            self.faces_percentage = faces_percentage
    
    def _get_scene_mapping(self, handler_name):
        """
        Gibt die Szene und den enabled-Status für einen Handler zurück.
        
        Args:
            handler_name: Name des Handlers (z.B. "Main", "Faces", etc.)
        
        Returns:
            tuple: (scene_name, enabled) oder (None, False) wenn nicht verfügbar
        """
        config = load_config()
        obs_mappings = config.get("obs_mappings", {})
        
        key = self.handler_to_key.get(handler_name)
        if not key:
            return None, False
        
        mapping = obs_mappings.get(key, {})
        scene_name = mapping.get("scene", "")
        enabled = mapping.get("enabled", True)
        
        return scene_name, enabled
    
    def _switch_scene(self, scene_name, reason):
        """
        Schaltet eine Szene in OBS um, wenn sie nicht die letzte gesetzte Szene ist.
        
        Args:
            scene_name: Name der Szene
            reason: Grund für den Szenenwechsel (für Logging)
        
        Returns:
            bool: True wenn Szene gesetzt wurde, False sonst
        """
        if not scene_name:
            return False
        
        # Prüfe, ob es die letzte Szene ist
        if scene_name == self.last_scene:
            log(f"Regie: Szene '{scene_name}' bereits aktiv - übersprungen ({reason})", LogType.REGIE)
            return False
        
        if not self.obs_controller or not self.obs_controller.connected:
            log(f"Regie: OBS nicht verbunden - kann Szene '{scene_name}' nicht setzen ({reason})", LogType.REGIE)
            return False
        
        try:
            # Prüfe, ob Szene existiert
            scenes = self.obs_controller.get_scene_list()
            if scene_name not in scenes:
                log(f"Regie: Szene '{scene_name}' existiert nicht in OBS - übersprungen ({reason})", LogType.REGIE)
                return False
            
            # Szene setzen
            self.obs_controller.set_current_scene(scene_name)
            self.last_scene = scene_name
            log(f"Regie: Szene '{scene_name}' gesetzt ({reason})", LogType.REGIE)
            return True
        except Exception as e:
            log(f"Regie: Fehler beim Setzen der Szene '{scene_name}': {e} ({reason})", LogType.REGIE)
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
        scene_name, enabled = self._get_scene_mapping(primary_handler)
        if scene_name and enabled:
            if self._switch_scene(scene_name, reason):
                return True
        
        # Fallback verwenden
        if fallback_handler:
            scene_name, enabled = self._get_scene_mapping(fallback_handler)
            if scene_name and enabled:
                if self._switch_scene(scene_name, f"{reason} (Fallback: {fallback_handler})"):
                    return True
        
        # Letzter Fallback: Main-buffered
        scene_name, enabled = self._get_scene_mapping("Main-buffered")
        if scene_name and enabled:
            if self._switch_scene(scene_name, f"{reason} (Fallback: Main-buffered)"):
                return True
        
        log(f"Regie: Keine verfügbare Szene für {reason}", LogType.REGIE)
        return False
    
    def _schedule_scene_switch(self, scene_name, delay_seconds, reason):
        """
        Plant einen verzögerten Szenenwechsel.
        
        Args:
            scene_name: Name der Szene
            delay_seconds: Verzögerung in Sekunden
            reason: Grund für den Szenenwechsel
        """
        def delayed_switch():
            time.sleep(delay_seconds)
            # Prüfe, ob Szene noch gültig ist (nicht None)
            if scene_name:
                self._switch_scene(scene_name, reason)
            self.goal_scene_timer = None
            self.goal_scene_thread = None
        
        # Stoppe vorherigen Timer falls vorhanden
        if self.goal_scene_thread and self.goal_scene_thread.is_alive():
            # Timer läuft noch - überschreibe nicht
            return
        
        self.goal_scene_thread = threading.Thread(target=delayed_switch, daemon=True)
        self.goal_scene_thread.start()
    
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
        """Behandelt die Spielsituation 'Multiball'."""
        self._switch_scene_with_fallback(
            "Overview",
            "Tournament",
            "Spielsituation: Multiball"
        )
    
    def handle_area_3er_reihe_links(self):
        """Behandelt Bereichserkennung 'Ball auf der 3er_reihe_links'."""
        # Prozentsatz-basierte Entscheidung
        if random.randint(1, 100) <= self.closeup_percentage:
            scene_name, enabled = self._get_scene_mapping("Left 3bar")
            if scene_name and enabled:
                self._switch_scene(scene_name, "Bereichserkennung: Ball auf der 3er_reihe_links")
            else:
                # Fallback
                self._switch_scene_with_fallback(
                    "Main-buffered",
                    None,
                    "Bereichserkennung: Ball auf der 3er_reihe_links (CloseUp nicht verfügbar)"
                )
        else:
            log(f"Regie: CloseUp für 3er_reihe_links übersprungen ({100 - self.closeup_percentage}% Zufall) - Main-buffered beibehalten", LogType.REGIE)
    
    def handle_area_3er_reihe_rechts(self):
        """Behandelt Bereichserkennung 'Ball auf der 3er_reihe_rechts'."""
        # Prozentsatz-basierte Entscheidung
        if random.randint(1, 100) <= self.closeup_percentage:
            scene_name, enabled = self._get_scene_mapping("Right 3bar")
            if scene_name and enabled:
                self._switch_scene(scene_name, "Bereichserkennung: Ball auf der 3er_reihe_rechts")
            else:
                # Fallback
                self._switch_scene_with_fallback(
                    "Main-buffered",
                    None,
                    "Bereichserkennung: Ball auf der 3er_reihe_rechts (CloseUp nicht verfügbar)"
                )
        else:
            log(f"Regie: CloseUp für 3er_reihe_rechts übersprungen ({100 - self.closeup_percentage}% Zufall) - Main-buffered beibehalten", LogType.REGIE)
    
    def handle_area_verteidigung_links(self):
        """Behandelt Bereichserkennung 'Ball auf der verteidigung_links'."""
        self._switch_scene_with_fallback(
            "Main-buffered",
            None,
            "Bereichserkennung: Ball auf der verteidigung_links"
        )
    
    def handle_area_verteidigung_rechts(self):
        """Behandelt Bereichserkennung 'Ball auf der verteidigung_rechts'."""
        self._switch_scene_with_fallback(
            "Main-buffered",
            None,
            "Bereichserkennung: Ball auf der verteidigung_rechts"
        )
    
    def handle_area_5er_reihe_links(self):
        """Behandelt Bereichserkennung 'Ball auf der 5er_reihe_links'."""
        self._switch_scene_with_fallback(
            "Main-buffered",
            None,
            "Bereichserkennung: Ball auf der 5er_reihe_links"
        )
    
    def handle_area_5er_reihe_rechts(self):
        """Behandelt Bereichserkennung 'Ball auf der 5er_reihe_rechts'."""
        self._switch_scene_with_fallback(
            "Main-buffered",
            None,
            "Bereichserkennung: Ball auf der 5er_reihe_rechts"
        )
    
    def handle_tor_3er_reihe_links(self):
        """Behandelt Spielsituation 'Tor von der 3er_reihe_links'."""
        # Prozentsatz-basierte Entscheidung für Faces
        if random.randint(1, 100) <= self.faces_percentage:
            scene_name, enabled = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                self._switch_scene(scene_name, "Spielsituation: Tor von der 3er_reihe_links")
                # Nach 3 Sekunden zu Main-buffered wechseln
                main_scene, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        3.0,
                        "Spielsituation: Tor von der 3er_reihe_links (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der 3er_reihe_links (Faces nicht verfügbar)")
                    main_scene, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            3.0,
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
            log(f"Regie: Faces nach Tor von 3er_reihe_links übersprungen ({100 - self.faces_percentage}% Zufall) - Main-buffered beibehalten", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der 3er_reihe_links (Faces übersprungen)"
            )
    
    def handle_tor_3er_reihe_rechts(self):
        """Behandelt Spielsituation 'Tor von der 3er_reihe_rechts'."""
        # Prozentsatz-basierte Entscheidung für Faces
        if random.randint(1, 100) <= self.faces_percentage:
            scene_name, enabled = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                self._switch_scene(scene_name, "Spielsituation: Tor von der 3er_reihe_rechts")
                # Nach 3 Sekunden zu Main-buffered wechseln
                main_scene, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        3.0,
                        "Spielsituation: Tor von der 3er_reihe_rechts (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der 3er_reihe_rechts (Faces nicht verfügbar)")
                    main_scene, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            3.0,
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
            log(f"Regie: Faces nach Tor von 3er_reihe_rechts übersprungen ({100 - self.faces_percentage}% Zufall) - Main-buffered beibehalten", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der 3er_reihe_rechts (Faces übersprungen)"
            )
    
    def handle_tor_verteidigung_links(self):
        """Behandelt Spielsituation 'Tor von der verteidigung_links'."""
        # Prozentsatz-basierte Entscheidung für Faces
        if random.randint(1, 100) <= self.faces_percentage:
            scene_name, enabled = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                self._switch_scene(scene_name, "Spielsituation: Tor von der verteidigung_links")
                # Nach 3 Sekunden zu Main-buffered wechseln
                main_scene, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        3.0,
                        "Spielsituation: Tor von der verteidigung_links (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der verteidigung_links (Faces nicht verfügbar)")
                    main_scene, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            3.0,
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
            log(f"Regie: Faces nach Tor von verteidigung_links übersprungen ({100 - self.faces_percentage}% Zufall) - Main-buffered beibehalten", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der verteidigung_links (Faces übersprungen)"
            )
    
    def handle_tor_verteidigung_rechts(self):
        """Behandelt Spielsituation 'Tor von der verteidigung_rechts'."""
        # Prozentsatz-basierte Entscheidung für Faces
        if random.randint(1, 100) <= self.faces_percentage:
            scene_name, enabled = self._get_scene_mapping("Faces")
            if scene_name and enabled:
                self._switch_scene(scene_name, "Spielsituation: Tor von der verteidigung_rechts")
                # Nach 3 Sekunden zu Main-buffered wechseln
                main_scene, _ = self._get_scene_mapping("Main-buffered")
                if main_scene:
                    self._schedule_scene_switch(
                        main_scene,
                        3.0,
                        "Spielsituation: Tor von der verteidigung_rechts (nach Faces)"
                    )
            else:
                # Fallback: Overview für 3 Sekunden, dann Main-buffered
                scene_name, enabled = self._get_scene_mapping("Overview")
                if scene_name and enabled:
                    self._switch_scene(scene_name, "Spielsituation: Tor von der verteidigung_rechts (Faces nicht verfügbar)")
                    main_scene, _ = self._get_scene_mapping("Main-buffered")
                    if main_scene:
                        self._schedule_scene_switch(
                            main_scene,
                            3.0,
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
            log(f"Regie: Faces nach Tor von verteidigung_rechts übersprungen ({100 - self.faces_percentage}% Zufall) - Main-buffered beibehalten", LogType.REGIE)
            self._switch_scene_with_fallback(
                "Main-buffered",
                None,
                "Spielsituation: Tor von der verteidigung_rechts (Faces übersprungen)"
            )
    
    def check_regie_decision(self, current_area, spielsituation, multiball_detected):
        """
        Prüft Regie-Entscheidungen basierend auf aktueller Situation.
        Entscheidungen werden nur bei Änderungen getroffen.
        
        Args:
            current_area: Aktuell erkannte Bereich (vom FrameFilter)
            spielsituation: Aktuelle Spielsituation (vom SpielsituationenDetector)
            multiball_detected: True wenn Multiball erkannt wurde
        """
        # Priorität: Spielsituationen > Bereichserkennung
        
        # 1. Spiel beendet
        if spielsituation == "Spiel beendet":
            if self.last_handled_situation != "Spiel beendet":
                self.handle_spiel_beendet()
                self.last_handled_situation = "Spiel beendet"
                self.last_handled_area = None  # Reset Bereich
            return
        
        # 2. timeout (ball_ist_weg)
        if spielsituation == "ball_ist_weg":
            if self.last_handled_situation != "ball_ist_weg":
                self.handle_timeout()
                self.last_handled_situation = "ball_ist_weg"
                self.last_handled_area = None  # Reset Bereich
            return
        
        # 3. Multiball
        if multiball_detected:
            if self.last_handled_situation != "Multiball":
                self.handle_multiball()
                self.last_handled_situation = "Multiball"
                self.last_handled_area = None  # Reset Bereich
            return
        
        # 12-15. Tor-Situationen (hohe Priorität)
        if spielsituation and spielsituation.startswith("Tor von der"):
            if self.last_handled_situation != spielsituation:
                if spielsituation == "Tor von der 3er_reihe_links":
                    self.handle_tor_3er_reihe_links()
                elif spielsituation == "Tor von der 3er_reihe_rechts":
                    self.handle_tor_3er_reihe_rechts()
                elif spielsituation == "Tor von der verteidigung_links":
                    self.handle_tor_verteidigung_links()
                elif spielsituation == "Tor von der verteidigung_rechts":
                    self.handle_tor_verteidigung_rechts()
                self.last_handled_situation = spielsituation
                self.last_handled_area = None  # Reset Bereich
            return
        
        # 4-11. Bereichserkennung (nur wenn keine Spielsituation aktiv)
        if current_area and current_area != "ball_ist_weg":
            if current_area != self.last_handled_area:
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
                self.last_handled_situation = None  # Reset Spielsituation
        else:
            # Kein Bereich oder ball_ist_weg
            self.last_handled_area = None
