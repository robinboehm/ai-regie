# Performance-Engstellen Analyse

## Identifizierte Engstellen (nach Priorität)

### 🔴 **KRITISCH: Clustering-Algorithmus O(n²)**
**Datei:** `service_f1_yolo.py`, Zeile 119-180

**Problem:**
- Der `_cluster_by_position()` Algorithmus hat O(n²) Komplexität
- Bei vielen Detections (z.B. 20+ Objekte) wird dies sehr langsam
- Verschachtelte Schleife vergleicht jedes Detection mit jedem anderen

**Aktueller Code:**
```python
for i, det1 in enumerate(detections):
    for j, det2 in enumerate(detections[i+1:], start=i+1):
        # Euklidische Distanz berechnen
        distance = np.sqrt((center1[0] - center2[0])**2 + (center1[1] - center2[1])**2)
```

**Impact:** Bei 20 Detections = 190 Distanzberechnungen pro Frame

**Lösung:** 
- Verwende räumliche Datenstrukturen (KD-Tree, Ball-Tree) oder
- Vektorisierte NumPy-Operationen für Batch-Distanzberechnung

---

### 🔴 **KRITISCH: Queue-Größe = 1**
**Datei:** `ui_main.py`, Zeile 932

**Problem:**
- `queue.Queue(maxsize=1)` ist extrem klein
- Wenn Inferenz länger dauert als ein Frame-Intervall (~33ms bei 30 FPS), werden Frames gedroppt
- Führt zu vielen Frame-Drops und ungleichmäßiger Verarbeitung

**Aktueller Code:**
```python
self._infer_queue = queue.Queue(maxsize=1)
```

**Impact:** Bei langsamer Inferenz (>33ms) werden viele Frames verworfen

**Lösung:**
- Erhöhe Queue-Größe auf 3-5 Frames (Puffer für Inferenz-Variabilität)
- Oder verwende eine Ring-Buffer-Strategie

---

### 🟡 **MITTEL: CPU/GPU Transfer Overhead**
**Datei:** `service_f1_yolo.py`, Zeile 231, 234

**Problem:**
- `.cpu().numpy()` wird für jede einzelne Detection aufgerufen
- Bei GPU-Inferenz bedeutet jeder Transfer Overhead
- Viele kleine Transfers sind ineffizienter als ein großer Batch-Transfer

**Aktueller Code:**
```python
x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
cls = int(box.cls[0].cpu().numpy())
conf = float(box.conf[0].cpu().numpy())
```

**Impact:** Bei vielen Detections summieren sich die Transfer-Zeiten

**Lösung:**
- Batch-Transfer: Alle Daten auf einmal von GPU zu CPU kopieren
- Verwende `boxes.xyxy.cpu().numpy()` statt einzelner Zugriffe

---

### 🟡 **MITTEL: Frame Copy für Annotationen**
**Datei:** `service_f1_yolo.py`, Zeile 310

**Problem:**
- `frame.copy()` wird erstellt, auch wenn Annotationen nicht angezeigt werden
- Bei großen Frames (z.B. 1920x1080) ist das Copy-Operation teuer

**Aktueller Code:**
```python
annotated_frame = self._draw_detections(frame.copy(), clustered_detections)
```

**Impact:** ~10-50ms Copy-Zeit bei großen Frames

**Lösung:**
- Nur kopieren wenn `anzeigen_in_ui_toggle` aktiv ist
- Oder in-place Annotationen (wenn möglich)

---

### 🟢 **NIEDRIG: YOLO Inference selbst**
**Datei:** `service_f1_yolo.py`, Zeile 217

**Problem:**
- YOLO-Inferenz ist rechenintensiv
- Kann nicht einfach optimiert werden ohne Modell-Änderungen

**Aktueller Code:**
```python
results = self.model.predict(frame, verbose=False)
```

**Impact:** Haupt-Engstelle, aber schwer zu optimieren

**Lösung:**
- GPU-Beschleunigung (bereits implementiert)
- Modell-Optimierung (TensorRT, ONNX)
- Frame-Skipping bei langsamer Inferenz

---

## Empfohlene Optimierungen (Priorität)

### 1. **Clustering optimieren** (Größter Impact)
- Ersetze O(n²) durch vektorisierte NumPy-Operationen
- Oder verwende `scipy.spatial.distance.cdist` für Batch-Distanzen

### 2. **Queue-Größe erhöhen** (Schnelle Lösung)
- Ändere `maxsize=1` zu `maxsize=3` oder `maxsize=5`
- Reduziert Frame-Drops erheblich

### 3. **CPU/GPU Transfer optimieren**
- Batch-Transfer aller Detection-Daten auf einmal
- Reduziert Transfer-Overhead

### 4. **Frame Copy optimieren**
- Nur kopieren wenn nötig (UI-Toggle prüfen)
- Oder in-place Annotationen

---

## Performance-Metriken

Die aktuelle Implementierung misst:
- `processed_fps`: Verarbeitete Frames pro Sekunde
- `dropped_fps`: Gedroppte Frames pro Sekunde  
- `avg_ms`: Durchschnittliche Inferenz-Zeit in Millisekunden

**Typische Werte bei CPU-Inferenz:**
- Inferenz: 50-200ms pro Frame
- Bei 30 FPS Input: Viele Drops erwartbar

**Typische Werte bei GPU-Inferenz:**
- Inferenz: 10-50ms pro Frame
- Bei 30 FPS Input: Weniger Drops, aber immer noch möglich
