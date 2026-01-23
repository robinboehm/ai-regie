# service_f2_frame_filter.py - FrameFilter
# Filtert und vergleicht Frames über mehrere Frames hinweg

# -------------------
# Imports
# -------------------
import time
from datetime import datetime
from service_logger import log, LogType, get_logger
from var_constants import AREAS
from service_utils import point_in_area

# -------------------
# FrameFilter Klasse
# -------------------
class FrameFilter:
    """
    Filtert und analysiert Frames über mehrere Frames hinweg.
    Implementiert Multiball-Erkennung und Bereichserkennung basierend auf Frame-Historie.
    """
    
    def __init__(self, status_callback=None, area_detection_time=0.5, area_detection_threshold=0.70):
        """
        Initialisiert den FrameFilter.
        
        Args:
            status_callback: Callback-Funktion, die aufgerufen wird, wenn sich der Multiball-Status ändert.
                           Signatur: callback(multiball_detected: bool)
            area_detection_time: Zeitfenster für Bereichserkennung in Sekunden (Standard: 0.5)
            area_detection_threshold: Schwellenwert für Bereichserkennung in Prozent (Standard: 0.70 = 70%)
        """
        self.status_callback = status_callback
        # Multiball-Status = "Regie ausgesetzt" (gelatcht), nicht nur Roh-Erkennung.
        # Sobald Multiball erkannt wird, bleibt der Status für eine feste Dauer aktiv.
        self.multiball_erkannt = False  # True = Regie-Block aktiv
        self.multiball_block_duration = 20.0  # Sekunden
        self.multiball_block_until = 0.0  # Unix-Timestamp bis wann der Block gilt
        self.multiball_frame_history = []  # Liste von (timestamp, ball_count) Tupeln
        
        # Bereichserkennung
        self.area_frame_history = []  # Liste von (timestamp, area_name) Tupeln
        self.current_area = None  # Aktuell zugeordneter Bereich
        self.area_start_time = None  # Zeitpunkt, zu dem der aktuelle Bereich erkannt wurde
        self.area_detection_time = area_detection_time  # Zeitfenster für Bereichserkennung
        self.area_detection_threshold = area_detection_threshold  # Schwellenwert für Bereichserkennung
        self.last_logged_area = None  # Zuletzt geloggter Bereich (verhindert doppeltes Loggen)
        self.last_area_before_lost = None  # Letzter Bereich vor "ball_ist_weg" (für Kontinuität)
    
    def check_multiball(self, ball_count):
        """
        Prüft, ob Multiball erkannt wurde basierend auf der Frame-Historie der letzten Sekunde.
        
        Args:
            ball_count: Anzahl der erkannten Bälle im aktuellen Frame (nach Clustering)
        """
        current_time = time.time()
        
        # Entferne Einträge, die älter als 1 Sekunde sind
        self.multiball_frame_history = [
            (ts, count) for ts, count in self.multiball_frame_history
            if current_time - ts <= 1.0
        ]
        
        # Füge aktuellen Frame hinzu
        self.multiball_frame_history.append((current_time, ball_count))
        
        # Prüfe, ob mindestens 70% der Frames mehr als einen Ball enthalten
        if len(self.multiball_frame_history) > 0:
            multiball_frames = sum(1 for _, count in self.multiball_frame_history if count > 1)
            multiball_percentage = multiball_frames / len(self.multiball_frame_history)
            
            raw_multiball_detected = multiball_percentage >= 0.70

            # Sobald Multiball roh erkannt wird: Regie-Block für feste Dauer aktivieren/verlängern
            if raw_multiball_detected:
                self.multiball_block_until = max(
                    self.multiball_block_until,
                    current_time + self.multiball_block_duration
                )

            # "Aktiver Multiball-Status" = Block läuft noch
            new_multiball_status = current_time < self.multiball_block_until

            if new_multiball_status != self.multiball_erkannt:
                self.multiball_erkannt = new_multiball_status

                # Log-Einträge über globale log-Funktion
                if new_multiball_status:
                    log("Mehrere Bälle erkannt > Regie deaktiviert", LogType.REGIE)
                else:
                    log("Multiball-Block abgelaufen > Regie aktiviert", LogType.REGIE)

                # Status-Callback aufrufen, falls vorhanden
                if self.status_callback:
                    self.status_callback(new_multiball_status)
    
    def get_multiball_status(self):
        """
        Gibt den aktuellen Multiball-Status zurück.
        
        Returns:
            bool: True wenn Multiball erkannt wurde, False sonst
        """
        return self.multiball_erkannt
    
    def _get_area_for_ball(self, x_cm, y_cm):
        """
        Bestimmt den Bereich, in dem sich der Ball befindet.
        
        Args:
            x_cm: X-Koordinate des Balls in cm
            y_cm: Y-Koordinate des Balls in cm
        
        Returns:
            str: Name des Bereichs oder None, wenn der Ball in keinem definierten Bereich ist
        """
        for area_name, area_data in AREAS.items():
            if area_name == "ball_ist_weg":
                continue  # Dieser Bereich wird separat behandelt
            
            coords = area_data.get("coords")
            if coords and point_in_area(x_cm, y_cm, coords):
                return area_name
        
        return None
    
    def check_area_detection(self, ball_positions_cm):
        """
        Prüft, ob der Ball einem Bereich zugeordnet werden kann basierend auf der Frame-Historie.
        Ein Ball wird einem Bereich zugeordnet, wenn er in einem konfigurierbaren Prozentsatz der bewerteten Frames in diesem Bereich erkannt wurde.
        
        Args:
            ball_positions_cm: Liste von Ballpositionen in cm [(x_cm, y_cm), ...] (nach Clustering)
        """
        # Bereichserkennung deaktivieren, wenn Multiball erkannt wurde
        if self.multiball_erkannt:
            return
        
        current_time = time.time()
        
        # Entferne Einträge, die älter als das konfigurierte Zeitfenster sind
        self.area_frame_history = [
            (ts, area) for ts, area in self.area_frame_history
            if current_time - ts <= self.area_detection_time
        ]
        
        # Bestimme den Bereich für den aktuellen Frame
        # Wenn kein Ball oder mehrere Bälle erkannt wurden, wird "ball_ist_weg" verwendet
        if len(ball_positions_cm) == 0:
            # Kein Ball erkannt
            current_frame_area = "ball_ist_weg"
        elif len(ball_positions_cm) == 1:
            # Ein Ball erkannt - prüfe, in welchem Bereich er sich befindet
            x_cm, y_cm = ball_positions_cm[0]
            detected_area = self._get_area_for_ball(x_cm, y_cm)
            current_frame_area = detected_area if detected_area else "ball_ist_weg"
        else:
            # Mehrere Bälle erkannt - verwende den ersten Ball
            x_cm, y_cm = ball_positions_cm[0]
            detected_area = self._get_area_for_ball(x_cm, y_cm)
            current_frame_area = detected_area if detected_area else "ball_ist_weg"
        
        # Füge aktuellen Frame zur Historie hinzu
        self.area_frame_history.append((current_time, current_frame_area))
        
        # Prüfe, ob ein Bereich in 70% der Frames erkannt wurde
        if len(self.area_frame_history) > 0:
            # Zähle, wie oft jeder Bereich in der Historie vorkommt
            area_counts = {}
            for _, area in self.area_frame_history:
                area_counts[area] = area_counts.get(area, 0) + 1
            
            # Finde den Bereich mit dem höchsten Anteil (mindestens konfigurierter Schwellenwert)
            total_frames = len(self.area_frame_history)
            detected_area = None
            max_percentage = 0.0
            
            for area, count in area_counts.items():
                percentage = count / total_frames
                if percentage >= self.area_detection_threshold and percentage > max_percentage:
                    detected_area = area
                    max_percentage = percentage
            
            # Logge Bereichserkennung, wenn sich der Bereich geändert hat und nicht derselbe wie zuletzt geloggt
            if detected_area != self.current_area:
                # Prüfe ob Ball wieder im gleichen Bereich ist wie vor "ball_ist_weg"
                if detected_area and detected_area != "ball_ist_weg":
                    if detected_area == self.last_area_before_lost:
                        # Ball ist wieder im gleichen Bereich wie vor "ball_ist_weg"
                        # Behandle als durchgängig - kein neuer Log, aber last_logged_area aktualisieren
                        self.current_area = detected_area
                        # Zeit nicht zurücksetzen, um Kontinuität zu wahren
                        if self.area_start_time is None:
                            self.area_start_time = current_time - self.area_detection_time
                        self.last_logged_area = detected_area
                        self.last_area_before_lost = None  # Reset nach erfolgreicher Wiedererkennung
                    else:
                        # Neuer Bereich oder erster Bereich nach "ball_ist_weg"
                        self.current_area = detected_area
                        self.area_start_time = current_time if detected_area else None
                        
                        # Logge nur wenn es ein anderer Bereich ist als zuletzt geloggt
                        if detected_area != self.last_logged_area:
                            # Timestamp ist der Beginn der Erkennung (current_time - area_detection_time)
                            detection_start_time = current_time - self.area_detection_time
                            timestamp_str = datetime.fromtimestamp(detection_start_time).strftime("%H:%M:%S")
                            # Logge mit benutzerdefiniertem Timestamp (Erkennungsbeginn)
                            log_entry = f"[{timestamp_str}] [{LogType.BEREICH.value}]: Ball @ {detected_area}"
                            logger = get_logger()
                            if logger.ui_callback:
                                logger.ui_callback(log_entry, LogType.BEREICH)
                            # Auch in Historie speichern
                            logger.log_history.append({
                                'timestamp': timestamp_str,
                                'type': LogType.BEREICH,
                                'message': f"Ball @ {detected_area}",
                                'full_entry': log_entry
                            })
                            self.last_logged_area = detected_area
                        self.last_area_before_lost = None  # Reset
                elif detected_area == "ball_ist_weg" or detected_area is None:
                    # Ball ist weg - speichere letzten Bereich für Kontinuität
                    if self.current_area and self.current_area != "ball_ist_weg":
                        self.last_area_before_lost = self.current_area
                    self.current_area = detected_area
                    self.area_start_time = None
                else:
                    # Fallback
                    self.current_area = detected_area
                    self.area_start_time = current_time if detected_area else None
    
    def get_area_time(self):
        """
        Gibt die Zeit zurück, die der Ball im aktuellen Bereich verbracht hat.
        
        Returns:
            float: Zeit in Sekunden, oder 0.0 wenn kein Bereich erkannt wurde
        """
        if self.current_area is None or self.area_start_time is None:
            return 0.0
        return time.time() - self.area_start_time
    
    def get_current_area(self):
        """
        Gibt den aktuell erkannten Bereich zurück.
        
        Returns:
            str: Name des aktuellen Bereichs oder None
        """
        return self.current_area
# service_f2_frame_filter.py - Ende 