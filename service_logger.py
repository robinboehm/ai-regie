# service_logger.py - Logger 

# -------------------
# Imports
# -------------------
from datetime import datetime
from enum import Enum

# -------------------
# LogType Enum
# -------------------
class LogType(Enum):
    SYSTEM = "System"
    DETEKTION = "Detektion"
    BEREICH = "Bereich"
    SPIELSITUATION = "Spielsituation"
    REGIE = "Regie"
    OBS = "OBS"
    DEBUG = "Debug"

# -------------------
# Logger Klasse
# -------------------
class Logger:
    def __init__(self, ui_callback=None):
        """
        Initialisiert den Logger.
        
        Args:
            ui_callback: Callback-Funktion, die aufgerufen wird, um Log-Einträge in der UI anzuzeigen.
                        Sollte die Signatur haben: callback(log_entry: str, log_type: LogType)
        """
        self.ui_callback = ui_callback
        self.log_history = []  # Optional: Historie speichern
    
    def log(self, message: str, log_type: LogType = LogType.SYSTEM):
        """
        Erstellt einen Log-Eintrag mit Timestamp und Thema.
        
        Args:
            message: Die Log-Nachricht
            log_type: Der Typ/Thema des Log-Eintrags
        """
        # Timestamp erstellen
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        # Log-Eintrag formatieren: "[Timestamp] [Thema]: Logeintrag"
        log_entry = f"[{timestamp}] [{log_type.value}]: {message}"
        
        # In Historie speichern (optional)
        self.log_history.append({
            'timestamp': timestamp,
            'type': log_type,
            'message': message,
            'full_entry': log_entry
        })
        
        # An UI-Callback senden, falls vorhanden
        if self.ui_callback:
            self.ui_callback(log_entry, log_type)
        else:
            # Fallback: Console-Output
            print(log_entry)
    
    def set_ui_callback(self, callback):
        """Setzt die UI-Callback-Funktion."""
        self.ui_callback = callback

# -------------------
# Globaler Logger (Singleton-Pattern)
# -------------------
_global_logger = None

def get_logger():
    """
    Gibt die globale Logger-Instanz zurück.
    Falls noch keine existiert, wird eine neue erstellt.
    """
    global _global_logger
    if _global_logger is None:
        _global_logger = Logger()
    return _global_logger

def set_global_logger(logger):
    """Setzt die globale Logger-Instanz."""
    global _global_logger
    _global_logger = logger

def log(message: str, log_type: LogType = LogType.SYSTEM):
    """
    Globale Log-Funktion, die von überall aus verwendet werden kann.
    
    Args:
        message: Die Log-Nachricht
        log_type: Der Typ/Thema des Log-Eintrags
    """
    logger = get_logger()
    logger.log(message, log_type)

# service_logger.py - Ende 