# service_f1_yolo.py - YOLO-Worker
# findet objekte
# filtert redundante objekte
# wenn vier ecken vorhanden, dann homolografie, sonst frame drop
# filtert Bälle außerhalb des Spielfeldes
# Erkennt multiball
# gibt eine liste mit bällen mit koordinaten x_cm und y_cm weiter

# -------------------
# Imports
# -------------------
import cv2
import numpy as np
from ultralytics import YOLO
import os
from var_constants import BALL_CLASS_ID, CORNER_CLASS_ID, TABLE_WIDTH, TABLE_LENGTH
from service_utils import order_corners_for_homography, get_ball_position

# -------------------
# YOLO Worker Klasse
# -------------------
class YOLOWorker:
    def __init__(self, model_path=None, device=None):
        """
        Initialisiert den YOLO-Worker.
        
        Args:
            model_path: Pfad zum YOLO-Modell (.pt Datei). Wenn None, wird das Standard-Modell verwendet.
            device: Device/Backend für Inferenz (z.B. "cpu", "cuda:0", "mps" oder torch_directml.device()).
        """
        self.model = None
        self.model_path = model_path
        self.device = device
        self.last_inference_error = None
        
        if model_path and os.path.exists(model_path):
            self.load_model(model_path)
    
    def load_model(self, model_path):
        """
        Lädt ein YOLO-Modell.
        
        Args:
            model_path: Pfad zum YOLO-Modell (.pt Datei)
        """
        try:
            self.model = YOLO(model_path)
            self.model_path = model_path
            
            # Wenn ein Device gesetzt ist, versuche Modell auf Device zu verschieben
            if self.device is not None:
                try:
                    # DirectML-Device-Objekt in String konvertieren
                    if hasattr(self.device, 'type') and self.device.type == 'privateuseone':
                        # Für DirectML: Device-Objekt direkt verwenden (PyTorch unterstützt es)
                        device_for_yolo = self.device
                    elif isinstance(self.device, str):
                        device_for_yolo = self.device
                    else:
                        device_for_yolo = str(self.device)
                    
                    # Modell auf Device verschieben (PyTorch .to() Methode)
                    # Das funktioniert auch mit DirectML-Device-Objekten
                    self.model.model.to(device_for_yolo)
                except Exception as e:
                    print(f"Warnung: Konnte Modell nicht auf Device verschieben: {e}")
            
            print(f"YOLO-Modell geladen: {model_path}")
        except Exception as e:
            print(f"Fehler beim Laden des YOLO-Modells: {e}")
            self.model = None

    def set_device(self, device):
        """Setzt das Device für die Inferenz."""
        self.device = device
        # Wenn Modell bereits geladen ist, auf neues Device verschieben
        if self.model is not None:
            try:
                if device is not None:
                    # DirectML-Device-Objekt direkt verwenden
                    if hasattr(device, 'type') and device.type == 'privateuseone':
                        device_for_yolo = device
                    elif isinstance(device, str):
                        device_for_yolo = device
                    else:
                        device_for_yolo = str(device)
                    # Modell auf Device verschieben (PyTorch .to() Methode)
                    self.model.model.to(device_for_yolo)
            except Exception as e:
                print(f"Warnung: Konnte Modell nicht auf Device verschieben: {e}")
    
    def cluster_objects(self, detections, image_height, threshold_percent=5.0):
        """
        Clustert redundante Objekte, die sich innerhalb eines Schwellenwerts befinden.
        
        Args:
            detections: Liste von Detections (dict mit 'class', 'bbox', 'confidence')
            image_height: Höhe des Bildes in Pixeln
            threshold_percent: Schwellenwert in Prozent der Bildhöhe (Standard: 5%)
        
        Returns:
            Liste von geclusterten Detections
        """
        if not detections:
            return []
        
        # Schwellenwert in Pixeln berechnen
        threshold_pixels = (threshold_percent / 100.0) * image_height
        
        # Nach Klasse gruppieren
        balls = [d for d in detections if d['class'] == BALL_CLASS_ID]
        corners = [d for d in detections if d['class'] == CORNER_CLASS_ID]
        
        clustered_balls = self._cluster_by_position(balls, threshold_pixels)
        clustered_corners = self._cluster_by_position(corners, threshold_pixels)
        
        return clustered_balls + clustered_corners
    
    def _cluster_by_position(self, detections, threshold):
        """
        Clustert Objekte basierend auf ihrer Position.
        
        Args:
            detections: Liste von Detections
            threshold: Schwellenwert in Pixeln
        
        Returns:
            Liste von geclusterten Detections
        """
        if not detections:
            return []
        
        clustered = []
        used = [False] * len(detections)
        
        for i, det1 in enumerate(detections):
            if used[i]:
                continue
            
            # Zentrum des ersten Objekts
            x1, y1, x2, y2 = det1['bbox']
            center1 = ((x1 + x2) / 2, (y1 + y2) / 2)
            
            # Cluster sammeln
            cluster = [det1]
            used[i] = True
            
            for j, det2 in enumerate(detections[i+1:], start=i+1):
                if used[j]:
                    continue
                
                # Zentrum des zweiten Objekts
                x1_2, y1_2, x2_2, y2_2 = det2['bbox']
                center2 = ((x1_2 + x2_2) / 2, (y1_2 + y2_2) / 2)
                
                # Euklidische Distanz berechnen
                distance = np.sqrt((center1[0] - center2[0])**2 + (center1[1] - center2[1])**2)
                
                if distance <= threshold:
                    cluster.append(det2)
                    used[j] = True
            
            # Durchschnittliche Position und höchste Confidence für Cluster
            if len(cluster) > 1:
                # Durchschnittliche Bounding Box
                avg_x1 = np.mean([d['bbox'][0] for d in cluster])
                avg_y1 = np.mean([d['bbox'][1] for d in cluster])
                avg_x2 = np.mean([d['bbox'][2] for d in cluster])
                avg_y2 = np.mean([d['bbox'][3] for d in cluster])
                max_conf = max([d['confidence'] for d in cluster])
                
                clustered.append({
                    'class': cluster[0]['class'],
                    'bbox': (avg_x1, avg_y1, avg_x2, avg_y2),
                    'confidence': max_conf
                })
            else:
                clustered.append(cluster[0])
        
        return clustered
    
    def process_frame(self, frame, y_offset=0.0):
        """
        Verarbeitet einen Frame und gibt die gefundenen Objekte zurück.
        Führt Homologation durch, wenn 4 Ecken vorhanden sind.
        
        Args:
            frame: OpenCV Frame (BGR Format)
            y_offset: Y-Versatz für Homologation in cm (Standard: 0.0)
        
        Returns:
            dict mit:
                - 'detections': Liste von Detections (geclustert)
                - 'annotated_frame': Frame mit eingezeichneten Objekten (BGR Format)
                - 'balls': Liste von Bällen (mit Pixel-Koordinaten)
                - 'corners': Liste von Ecken (mit Pixel-Koordinaten)
                - 'ball_positions_cm': Liste von Ballpositionen in cm [(x_cm, y_cm), ...] (nur wenn Homologation möglich)
        """
        if self.model is None:
            return {
                'detections': [],
                'annotated_frame': frame.copy(),
                'balls': [],
                'corners': [],
                'ball_positions_cm': []
            }
        
        try:
            self.last_inference_error = None

            # YOLO Inference
            # Das Modell wurde bereits beim Laden auf das Device verschoben (in load_model)
            # Daher kein device-Parameter nötig - das Modell läuft bereits auf dem richtigen Device
            results = None
            try:
                # bevorzugt: predict(...) API
                results = self.model.predict(frame, verbose=False)
            except Exception:
                # fallback: __call__ API
                results = self.model(frame, verbose=False)
            
            # Detections extrahieren
            detections = []
            frame_height = frame.shape[0]
            frame_width = frame.shape[1]
            
            for result in results:
                boxes = result.boxes
                for box in boxes:
                    # Bounding Box Koordinaten
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                    
                    # Klasse und Confidence
                    cls = int(box.cls[0].cpu().numpy())
                    conf = float(box.conf[0].cpu().numpy())
                    
                    detections.append({
                        'class': cls,
                        'bbox': (x1, y1, x2, y2),
                        'confidence': conf
                    })
            
            # Clustering anwenden (5% der Bildhöhe)
            clustered_detections = self.cluster_objects(detections, frame_height, threshold_percent=5.0)
            
            # Nach Klasse trennen
            balls = [d for d in clustered_detections if d['class'] == BALL_CLASS_ID]
            corners = [d for d in clustered_detections if d['class'] == CORNER_CLASS_ID]
            
            # Homologation durchführen, wenn 4 Ecken vorhanden sind
            ball_positions_cm = []
            
            if len(corners) >= 4:
                try:
                    # Ecken-Mittelpunkte extrahieren
                    corner_centers = []
                    for corner in corners[:4]:
                        x1, y1, x2, y2 = corner['bbox']
                        center_x = (x1 + x2) / 2
                        center_y = (y1 + y2) / 2
                        corner_centers.append([center_x, center_y])
                    
                    # Ecken ordnen
                    ordered_corners = order_corners_for_homography(corner_centers)
                    
                    # Für jeden Ball die Position transformieren
                    for ball in balls:
                        x1, y1, x2, y2 = ball['bbox']
                        ball_center_x = (x1 + x2) / 2
                        ball_center_y = (y1 + y2) / 2
                        
                        try:
                            # Transformiere zu realen Koordinaten (cm)
                            x_cm, y_cm = get_ball_position(
                                ordered_corners,
                                [ball_center_x, ball_center_y],
                                y_offset=y_offset
                            )
                            
                            # Prüfe, ob Ball innerhalb des Spielfelds ist
                            if 0 <= x_cm <= TABLE_WIDTH and 0 <= y_cm <= TABLE_LENGTH:
                                ball_positions_cm.append((x_cm, y_cm))
                        except Exception as e:
                            # Bei Fehler bei der Transformation, Ball überspringen
                            continue
                            
                except Exception as e:
                    # Falls Homographie fehlschlägt, keine Ballpositionen in cm
                    pass
            
            # Falls keine Homographie möglich, verwende einfache Skalierung als Fallback
            if not ball_positions_cm and balls:
                for ball in balls:
                    x1, y1, x2, y2 = ball['bbox']
                    ball_center_x = (x1 + x2) / 2
                    ball_center_y = (y1 + y2) / 2
                    
                    # Einfache Skalierung (nicht korrekt, aber besser als nichts)
                    # Annahme: Frame zeigt das gesamte Spielfeld
                    x_normalized = ball_center_x / frame_width
                    y_normalized = ball_center_y / frame_height
                    
                    x_cm = x_normalized * TABLE_WIDTH
                    y_cm = y_normalized * TABLE_LENGTH
                    
                    if 0 <= x_cm <= TABLE_WIDTH and 0 <= y_cm <= TABLE_LENGTH:
                        ball_positions_cm.append((x_cm, y_cm))
            
            # Frame mit Annotationen erstellen
            annotated_frame = self._draw_detections(frame.copy(), clustered_detections)
            
            return {
                'detections': clustered_detections,
                'annotated_frame': annotated_frame,
                'balls': balls,
                'corners': corners,
                'ball_positions_cm': ball_positions_cm
            }
            
        except Exception as e:
            self.last_inference_error = str(e)
            print(f"Fehler bei YOLO-Inference: {e}")
            return {
                'detections': [],
                'annotated_frame': frame.copy(),
                'balls': [],
                'corners': [],
                'ball_positions_cm': []
            }
    
    def _draw_detections(self, frame, detections):
        """
        Zeichnet Detections auf einen Frame.
        
        Args:
            frame: OpenCV Frame (BGR Format)
            detections: Liste von Detections
        
        Returns:
            Frame mit eingezeichneten Detections
        """
        for det in detections:
            x1, y1, x2, y2 = det['bbox']
            cls = det['class']
            conf = det['confidence']
            
            # Farbe basierend auf Klasse
            if cls == BALL_CLASS_ID:
                color = (0, 0, 255)  # Rot für Bälle
                label = f"Ball {conf:.2f}"
            elif cls == CORNER_CLASS_ID:
                color = (0, 255, 0)  # Grün für Ecken
                label = f"Corner {conf:.2f}"
            else:
                color = (255, 255, 0)  # Cyan für andere
                label = f"Class {cls} {conf:.2f}"
            
            # Bounding Box zeichnen
            cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
            
            # Label zeichnen
            label_size, _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(frame, (int(x1), int(y1) - label_size[1] - 10),
                         (int(x1) + label_size[0], int(y1)), color, -1)
            cv2.putText(frame, label, (int(x1), int(y1) - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        return frame
# service_f1_yolo.py - Ende 