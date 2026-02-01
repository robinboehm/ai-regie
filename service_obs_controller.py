# service_obs_controller.py - OBSController

# -------------------
# Imports
# -------------------
from obswebsocket import obsws, requests

# -------------------
# Programmstart
# -------------------
class OBSController:
    """Einfache Hülle um obs-websocket-py. Methoden sind robust gegen nicht verbundenes OBS."""
    def __init__(self, host="localhost", port=4455, password="", logger=None):
        self.host = host
        self.port = int(port)
        self.password = password
        self.ws = None
        self.connected = False
        self.connect()
        self.logger = logger



    def connect(self):
        if obsws is None:
            # print("OBS WebSocket lib nicht verfügbar (obs-websocket-py fehlt).")
            self.connected = False
            return

        try:
            # Verbindung aufbauen
            self.ws = obsws(self.host, self.port, self.password)
            self.ws.connect()

            # Verbindung testen (fordert OBS-Version an)
            try:
                version_info = self.ws.call(requests.GetVersion())
                if version_info.status:
                    self.connected = True
                    # print(f"✅ Erfolgreich mit OBS verbunden ({self.host}:{self.port})")
                    # print(f"OBS Version: {version_info.getObsVersion()}")
                else:
                    # print("⚠️ Keine gültige Antwort von OBS erhalten – Verbindung unsicher.")
                    self.connected = False
                    self.ws = None
            except Exception as e:
                # print(f"❌ OBS meldet Verbindungsfehler: {e}")
                self.connected = False
                self.ws = None

        except Exception as e:
            # print(f"❌ OBS-Verbindung fehlgeschlagen: {e}")
            self.ws = None
            self.connected = False

    def get_scenes(self):
        try:
            scenes = self.ws.call(requests.GetSceneList()).getScenes()
            scene_names = [scene["sceneName"] for scene in scenes]
            # print("OBS Szenen:", scene_names)
            return scene_names
        except Exception as e:
            # print(f"❌ Szenenliste konnte nicht geladen werden: {e}")
            return []

    def disconnect(self):
        try:
            if self.ws and self.connected:
                self.ws.disconnect()
        except Exception:
            pass
        self.ws = None
        self.connected = False

    def get_scene_list(self):
        """Return list of scene names (or empty list)."""
        if not self.connected:
            return []
        try:
            scenes = self.ws.call(requests.GetSceneList()).getScenes()
            return [s["sceneName"] for s in scenes]
        except Exception as e:
            # print(f"GetSceneList error: {e}")
            return []

    def set_current_scene(self, scene_name):
        """Schaltet in OBS auf die angegebene Szene um."""
        if not self.connected:
            raise RuntimeError("Nicht mit OBS verbunden.")
        try:
            self.ws.call(requests.SetCurrentProgramScene(sceneName=scene_name))
        except Exception as e:
            raise RuntimeError(f"Szenenwechsel fehlgeschlagen: {e}")

    def get_current_scene(self):
        """
        Gibt den Namen der aktuell aktiven Program-Szene zurück.
        OBS Websocket 5.x: request = GetCurrentProgramScene
        """
        try:
            resp = self.ws.call(requests.GetCurrentProgramScene())
            if resp and hasattr(resp, "sceneName"):
                return resp.sceneName
            return None
        except Exception as e:
            # print("OBS get_current_scene error:", e)
            return None

    def set_scene(self, scene_name: str):
        """Setzt eine Szene in OBS."""
        try:
            if not self.connected:
                # print("OBS ist nicht verbunden.")
                return False

            # Prüfen, ob Szene existiert
            scenes = [s["sceneName"] for s in self.ws.call(requests.GetSceneList()).getScenes()]
            if scene_name not in scenes:
                # print(f"Szenename '{scene_name}' nicht gefunden in OBS: {scenes}")
                return False

            # Szene setzen
            self.ws.call(requests.SetCurrentProgramScene(sceneName=scene_name))
            # print(f"✅ OBS Szene gesetzt: {scene_name}")
            return True

        except Exception as e:
            # print(f"❌ Fehler beim Setzen der Szene: {e}")
            return False

    def start_virtual_cam(self):
        """Startet die virtuelle Kamera in OBS."""
        try:
            if not self.connected:
                return False
            
            self.ws.call(requests.StartVirtualCam())
            return True
        except Exception as e:
            # print(f"❌ Fehler beim Starten der virtuellen Kamera: {e}")
            return False

    def stop_virtual_cam(self):
        """Stoppt die virtuelle Kamera in OBS."""
        try:
            if not self.connected:
                return False
            
            self.ws.call(requests.StopVirtualCam())
            return True
        except Exception as e:
            # print(f"❌ Fehler beim Stoppen der virtuellen Kamera: {e}")
            return False

    def start_stream(self):
        """Startet den Stream in OBS."""
        try:
            if not self.connected:
                return False
            
            self.ws.call(requests.StartStream())
            return True
        except Exception as e:
            # print(f"❌ Fehler beim Starten des Streams: {e}")
            return False

    def stop_stream(self):
        """Stoppt den Stream in OBS."""
        try:
            if not self.connected:
                return False
            
            self.ws.call(requests.StopStream())
            return True
        except Exception as e:
            # print(f"❌ Fehler beim Stoppen des Streams: {e}")
            return False

    def get_source_filter_settings(self, source_name: str, filter_name: str):
        """
        Liest die aktuellen Einstellungen eines Quellen-Filters aus OBS.
        Rückgabe: dict mit filterSettings oder None bei Fehler.
        Nützlich um den exakten Parameternamen (z. B. delay_ms) zu ermitteln.
        """
        if not self.connected:
            return None
        try:
            resp = self.ws.call(
                requests.GetSourceFilter(
                    sourceName=source_name,
                    filterName=filter_name,
                )
            )
            if resp and hasattr(resp, "filterSettings"):
                return getattr(resp, "filterSettings") or {}
            return {}
        except Exception:
            return None

    def set_render_delay_seconds(
        self,
        delay_seconds: float,
        input_name: str = "ManyCam_Buffer",
        filter_name: str = "delay-by-ai-regie",
    ) -> bool:
        """
        Setzt den Filter „Videoverzögerung (Asynchron)“ auf die angegebene Verzögerung in Sekunden.
        Verwendet sourceName (OBS-API: Filter hängen an einer „Source“).
        Parametername: zuerst wird aus OBS gelesen, welcher Key verwendet wird (delay_ms oder delay),
        sonst Fallback auf delay_ms.
        """
        if not self.connected:
            return False
        try:
            delay_ms = int(round(delay_seconds * 1000.0))
            if delay_ms < 0:
                delay_ms = 0

            # Parametername ermitteln: OBS liefert oft den echten Key in GetSourceFilter
            current = self.get_source_filter_settings(input_name, filter_name)
            delay_key = "delay_ms"
            if isinstance(current, dict):
                if "delay_ms" in current:
                    delay_key = "delay_ms"
                elif "delay" in current:
                    delay_key = "delay"

            filter_settings = {delay_key: delay_ms}
            self.ws.call(
                requests.SetSourceFilterSettings(
                    sourceName=input_name,
                    filterName=filter_name,
                    filterSettings=filter_settings,
                    overlay=True,
                )
            )
            return True
        except Exception:
            return False
# service_obs_controller.py - Ende 

