# service_f2_frame_filter.py
# Filtert und vergleicht Frames über mehrere Frames hinweg

# -------------------
# Imports
# -------------------
import time
from service_logger import log, LogType

# -------------------
# FrameFilter Klasse
# -------------------
class FrameFilter:
    """
    Filtert und analysiert Frames über mehrere Frames hinweg.
    Implementiert Multiball-Erkennung basierend auf Frame-Historie.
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
