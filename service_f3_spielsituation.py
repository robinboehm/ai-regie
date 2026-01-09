# service_f3_spielsituation.py
# Erkennt Spielsituationen basierend auf Ballposition und Zeit

# -------------------
# Imports
# -------------------
import time
from service_logger import log, LogType

# -------------------
# SpielsituationenDetector Klasse
# -------------------
class SpielsituationenDetector:
    """
    Erkennt verschiedene Spielsituationen basierend auf Ballposition und Zeit.
    """
    
    def __init__(self, 
                 threshold_ball_on_area=1.0,
                 threshold_goal_ball_lost=2.0,
                 threshold_ball_lost=10.0,
                 threshold_game_end=300.0):
        """
        Initialisiert den SpielsituationenDetector.
        
        Args:
            threshold_ball_on_area: Mindestzeit in Sekunden, die der Ball in einem Bereich sein muss (Standard: 1.0)
            threshold_goal_ball_lost: Mindestzeit in Sekunden, die der Ball verschwinden muss für Tor-Erkennung (Standard: 2.0)
            threshold_ball_lost: Mindestzeit in Sekunden, die der Ball weg sein muss für "ball_ist_weg" (Standard: 10.0)
            threshold_game_end: Mindestzeit in Sekunden, die der Ball weg sein muss für "Spiel beendet" (Standard: 300.0)
        """
        self.threshold_ball_on_area = threshold_ball_on_area
        self.threshold_goal_ball_lost = threshold_goal_ball_lost
        self.threshold_ball_lost = threshold_ball_lost
        self.threshold_game_end = threshold_game_end
        
        # Historie für Tor-Erkennung
        self.area_history = []  # Liste von (timestamp, area_name) Tupeln
        self.last_area_before_lost = None  # Letzter Bereich vor dem Ball verschwindet
        self.ball_lost_start_time = None  # Zeitpunkt, zu dem der Ball verschwunden ist
        
        # Tracking für "Ball auf Bereich" Situationen
        self.current_area = None
        self.area_start_time = None
        self.last_logged_situation = None  # Verhindert doppeltes Loggen derselben Situation
        self.last_logged_area = None  # Zuletzt geloggter Bereich (für sofortige Bereichserkennung)
        
        # Tracking für Bewegung
        self.last_ball_position = None
        self.last_position_time = None
        self.position_change_threshold = 5.0  # Mindestbewegung in cm, um als Bewegung zu gelten
    
    def update_thresholds(self, ball_on_area=None, goal_ball_lost=None, ball_lost=None, game_end=None):
        """
        Aktualisiert die Thresholds zur Laufzeit.
        
        Args:
            ball_on_area: Neue Mindestzeit für "Ball auf Bereich"
            goal_ball_lost: Neue Mindestzeit für Tor-Erkennung
            ball_lost: Neue Mindestzeit für "ball_ist_weg"
            game_end: Neue Mindestzeit für "Spiel beendet"
        """
        if ball_on_area is not None:
            self.threshold_ball_on_area = ball_on_area
        if goal_ball_lost is not None:
            self.threshold_goal_ball_lost = goal_ball_lost
        if ball_lost is not None:
            self.threshold_ball_lost = ball_lost
        if game_end is not None:
            self.threshold_game_end = game_end
    
    def check_situations(self, current_area, ball_positions_cm, multiball_detected):
        """
        Prüft alle Spielsituationen basierend auf dem aktuellen Zustand.
        
        Args:
            current_area: Aktuell erkannte Bereich (vom FrameFilter)
            ball_positions_cm: Liste von Ballpositionen in cm [(x_cm, y_cm), ...]
            multiball_detected: True wenn Multiball erkannt wurde
        """
        current_time = time.time()
        
        # Multiball-Erkennung (wird bereits im FrameFilter gemacht, aber hier loggen wir die Situation)
        if multiball_detected:
            if self.last_logged_situation != "Multiball":
                log("Multiball", LogType.SPIELSITUATION)
                self.last_logged_situation = "Multiball"
            return  # Bei Multiball keine weiteren Situationen prüfen
        
        # Prüfe Bewegung des Balls
        ball_moved = False
        if ball_positions_cm and len(ball_positions_cm) > 0:
            current_ball_pos = ball_positions_cm[0]
            if self.last_ball_position is not None:
                # Berechne Distanz
                dx = current_ball_pos[0] - self.last_ball_position[0]
                dy = current_ball_pos[1] - self.last_ball_position[1]
                distance = (dx**2 + dy**2)**0.5
                if distance > self.position_change_threshold:
                    ball_moved = True
                    self.last_position_time = current_time
            else:
                ball_moved = True  # Erste Position = Bewegung
                self.last_position_time = current_time
            
            self.last_ball_position = current_ball_pos
        else:
            # Kein Ball erkannt
            self.last_ball_position = None
        
        # Prüfe "Spiel beendet" (Ball >300 sek nicht im Spiel oder nicht bewegt)
        if current_area == "ball_ist_weg" or current_area is None:
            if self.ball_lost_start_time is None:
                self.ball_lost_start_time = current_time
                # Speichere den letzten Bereich, bevor der Ball verschwunden ist
                # Verwende self.current_area, da dieser den Bereich vor dem Verschwinden enthält
                if self.current_area and self.current_area != "ball_ist_weg":
                    self.last_area_before_lost = self.current_area
                else:
                    self.last_area_before_lost = None
            
            time_lost = current_time - self.ball_lost_start_time
            
            # Prüfe ob Ball sich nicht bewegt hat (auch wenn er erkannt wird)
            if self.last_position_time is not None:
                time_since_movement = current_time - self.last_position_time
                if time_since_movement >= self.threshold_game_end:
                    if self.last_logged_situation != "Spiel beendet":
                        log("Spiel beendet", LogType.SPIELSITUATION)
                        self.last_logged_situation = "Spiel beendet"
                    return
            
            # Prüfe ob Ball lange weg ist
            if time_lost >= self.threshold_game_end:
                if self.last_logged_situation != "Spiel beendet":
                    log("Spiel beendet", LogType.SPIELSITUATION)
                    self.last_logged_situation = "Spiel beendet"
                return
        else:
            # Ball ist wieder da - reset
            if self.ball_lost_start_time is not None:
                # Ball war weg und ist jetzt wieder da - prüfe auf Tor
                time_lost = current_time - self.ball_lost_start_time
                if time_lost >= self.threshold_goal_ball_lost and self.last_area_before_lost:
                    # Prüfe ob es ein Tor sein könnte
                    goal_situation = self._check_goal(self.last_area_before_lost, current_area)
                    if goal_situation:
                        if self.last_logged_situation != goal_situation:
                            log(goal_situation, LogType.SPIELSITUATION)
                            self.last_logged_situation = goal_situation
                            # Reset nach Tor-Erkennung
                            self.ball_lost_start_time = None
                            self.last_area_before_lost = None
                            return
            
            self.ball_lost_start_time = None
            self.last_area_before_lost = None
        
        # Prüfe "ball_ist_weg" (Ball >10 sek nicht im Spiel oder nicht bewegt)
        if current_area == "ball_ist_weg" or current_area is None:
            if self.ball_lost_start_time is None:
                self.ball_lost_start_time = current_time
            
            time_lost = current_time - self.ball_lost_start_time
            
            # Prüfe ob Ball sich nicht bewegt hat
            if self.last_position_time is not None:
                time_since_movement = current_time - self.last_position_time
                if time_since_movement >= self.threshold_ball_lost:
                    if self.last_logged_situation != "ball_ist_weg":
                        log("ball_ist_weg", LogType.SPIELSITUATION)
                        self.last_logged_situation = "ball_ist_weg"
                    return
            
            # Prüfe ob Ball lange weg ist (aber nicht lang genug für Spiel beendet)
            if time_lost >= self.threshold_ball_lost and time_lost < self.threshold_game_end:
                if self.last_logged_situation != "ball_ist_weg":
                    log("ball_ist_weg", LogType.SPIELSITUATION)
                    self.last_logged_situation = "ball_ist_weg"
                return
        
        # Prüfe "Ball auf Bereich" Situationen
        if current_area and current_area != "ball_ist_weg":
            if current_area != self.current_area:
                # Bereich hat sich geändert - sofortige Bereichserkennung loggen
                if current_area != self.last_logged_area:
                    log(f"Ball @ {current_area}", LogType.SPIELSITUATION)
                    self.last_logged_area = current_area
                
                # Bereich hat sich geändert
                self.current_area = current_area
                self.area_start_time = current_time
                self.last_logged_situation = None  # Reset für neue Situation
            else:
                # Gleicher Bereich - prüfe ob Zeit überschritten für "Ball auf Bereich"
                if self.area_start_time is not None:
                    time_in_area = current_time - self.area_start_time
                    if time_in_area >= self.threshold_ball_on_area:
                        situation_name = f"Ball auf der {current_area}"
                        if self.last_logged_situation != situation_name:
                            log(situation_name, LogType.SPIELSITUATION)
                            self.last_logged_situation = situation_name
        else:
            # Kein Bereich oder ball_ist_weg - speichere letzten Bereich für Tor-Erkennung
            if self.current_area and self.current_area != "ball_ist_weg":
                # Nur speichern wenn es ein echter Bereich war
                if self.ball_lost_start_time is None:
                    # Speichere den Bereich, bevor der Ball verschwindet
                    self.last_area_before_lost = self.current_area
            
            # Logge "ball_ist_weg" wenn der Bereich sich zu ball_ist_weg geändert hat
            if current_area == "ball_ist_weg" and self.current_area != "ball_ist_weg":
                if self.last_logged_area != "ball_ist_weg":
                    log("Ball @ ball_ist_weg", LogType.SPIELSITUATION)
                    self.last_logged_area = "ball_ist_weg"
            
            # Reset für Bereichserkennung
            if self.current_area is not None:
                self.current_area = None
                self.area_start_time = None
    
    def _check_goal(self, area_before_lost, area_after_return):
        """
        Prüft, ob eine Tor-Situation erkannt wurde.
        
        Args:
            area_before_lost: Bereich, in dem der Ball war, bevor er verschwunden ist
            area_after_return: Bereich, in dem der Ball wieder aufgetaucht ist
        
        Returns:
            str: Name der Tor-Situation oder None
        """
        # Tor von der 3er_reihe_links: Ball war auf 3er_reihe_links, jetzt auf 5er_reihe_rechts
        if area_before_lost == "3er_reihe_links" and area_after_return == "5er_reihe_rechts":
            return "Tor von der 3er_reihe_links"
        
        # Tor von der 3er_reihe_rechts: Ball war auf 3er_reihe_rechts, jetzt auf 5er_reihe_links
        if area_before_lost == "3er_reihe_rechts" and area_after_return == "5er_reihe_links":
            return "Tor von der 3er_reihe_rechts"
        
        # Tor von der verteidigung_links: Ball war auf verteidigung_links, jetzt auf 5er_reihe_rechts
        if area_before_lost == "verteidigung_links" and area_after_return == "5er_reihe_rechts":
            return "Tor von der verteidigung_links"
        
        # Tor von der verteidigung_rechts: Ball war auf verteidigung_rechts, jetzt auf 5er_reihe_links
        if area_before_lost == "verteidigung_rechts" and area_after_return == "5er_reihe_links":
            return "Tor von der verteidigung_rechts"
        
        return None
