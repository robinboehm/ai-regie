# service_f2_frame_filter.py
# Filtert und vergleicht Frames über mehrere Frames hinweg

# -------------------
# Imports
# -------------------
import time
from service_logger import log, LogType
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
    
    def __init__(self, status_callback=None):
        """
        Initialisiert den FrameFilter.
        
        Args:
            status_callback: Callback-Funktion, die aufgerufen wird, wenn sich der Multiball-Status ändert.
                           Signatur: callback(multiball_detected: bool)
        """
        self.status_callback = status_callback
        self.multiball_erkannt = False  # Globale Variable für Multiball-Status
        self.multiball_frame_history = []  # Liste von (timestamp, ball_count) Tupeln
        
        # Bereichserkennung
        self.area_frame_history = []  # Liste von (timestamp, area_name) Tupeln
        self.current_area = None  # Aktuell zugeordneter Bereich
    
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
            
            # Aktualisiere Status, wenn sich der Wert geändert hat
            new_multiball_status = multiball_percentage >= 0.70
            
            if new_multiball_status != self.multiball_erkannt:
                self.multiball_erkannt = new_multiball_status
                
                # Log-Einträge über globale log-Funktion
                if new_multiball_status:
                    # Mehr als ein Ball erkannt
                    log("Mehrere Bälle erkannt > Regie deaktiviert", LogType.REGIE)
                else:
                    # Wieder weniger als zwei Bälle
                    log("Multiball vorbei > Regie aktiviert", LogType.REGIE)
                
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
        Prüft, ob der Ball einem Bereich zugeordnet werden kann basierend auf der Frame-Historie der letzten 0,5 Sekunden.
        Ein Ball wird einem Bereich zugeordnet, wenn er in 70% der bewerteten Frames in diesem Bereich erkannt wurde.
        
        Args:
            ball_positions_cm: Liste von Ballpositionen in cm [(x_cm, y_cm), ...] (nach Clustering)
        """
        # Bereichserkennung deaktivieren, wenn Multiball erkannt wurde
        if self.multiball_erkannt:
            return
        
        current_time = time.time()
        
        # Entferne Einträge, die älter als 0,5 Sekunden sind
        self.area_frame_history = [
            (ts, area) for ts, area in self.area_frame_history
            if current_time - ts <= 0.5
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
            
            # Finde den Bereich mit dem höchsten Anteil (mindestens 70%)
            total_frames = len(self.area_frame_history)
            detected_area = None
            max_percentage = 0.0
            
            for area, count in area_counts.items():
                percentage = count / total_frames
                if percentage >= 0.70 and percentage > max_percentage:
                    detected_area = area
                    max_percentage = percentage
            
            # Nur loggen, wenn sich der Bereich tatsächlich geändert hat
            # und es sich nicht um "ball_ist_weg" handelt
            if detected_area != self.current_area:
                self.current_area = detected_area
                if detected_area and detected_area != "ball_ist_weg":
                    log(f"Ball @ {detected_area}", LogType.BEREICH)
