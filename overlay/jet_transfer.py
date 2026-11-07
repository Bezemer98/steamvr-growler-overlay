"""Bounded Hornet uploads through the bundled client export component."""
from __future__ import annotations

import json
import math
import queue
import re
import secrets
import socket
import threading
import time


class JetTransfer:
    MAX_TRANSFER_RANGE_NM = 100

    def __init__(self, worker, token):
        self.worker, self.token = worker, token
        self.busy = False
        self.message = ""
        self.health_message = "Checking waypoint export..."
        self._health_time = 0.0
        self._last_probe = 0.0
        self._probe_nonce = ""
        self.records = []
        self._socket = None
        self._events = queue.Queue()
        self._job = ""
        self._phase = "idle"
        self._last_heartbeat = 0.0

    def state(self):
        return {"busy": self.busy, "available": bool(self._health_time and time.monotonic()-self._health_time<=8),
                "message": self.message or self.health_message,
                "waypoints": [{"slot": r["slot"], "name": r["label"]} for r in self.records]}

    def start(self, names, start, unit, range_nm, player=None, *, command_context=""):
        # range_nm is the caller's display filter, not a transfer boundary.
        # Selected contacts are revalidated against the mission's 100 NM set.
        if self.busy or type(names) is not list or len(names) != 1 or type(start) is not int or not 51 <= start <= 58:
            return False
        if len(names) > 59-start or len(set(n for n in names if isinstance(n, str))) != len(names):
            return False
        if (any(not isinstance(n, str) or not n or len(n) > 256 for n in names)
                or not isinstance(unit,str) or not unit or len(unit.encode('utf-8'))>256):
            return False
        if player is not None and (not isinstance(player,str) or not player or len(player.encode('utf-8'))>256):
            return False
        self.busy = True
        self._job = secrets.token_hex(16)
        self._names, self._start, self._unit = names[:], start, unit
        self._player = player
        self._command_context = command_context
        self._phase, self.records = "gather", []
        self._deadline = time.monotonic()+15
        self._gathered_at = None
        self.message = "Checking fresh emitter coordinates..."
        if not self._request_snapshot(names[0]):
            self.fail("Waypoint request unavailable")
            return False
        return True

    def _request_snapshot(self, name):
        if self._command_context:
            return self.worker.submit("waypoint", name, self._command_context)
        return self.worker.submit("waypoint", name)

    def fail(self, message):
        self.message = message
        self.busy = False
        self._phase = "idle"

    def snapshot(self, name, data):
        if not self.busy or self._phase != "gather" or name != self._names[len(self.records)]:
            return
        try:
            if not data.get("ok") or data.get("unit") != self._unit or data.get("name") != name:
                raise ValueError(data.get("message") or "Aircraft or emitter changed")
            lat, lon, alt = (data.get(k) for k in ("latitude", "longitude", "elevationFt"))
            for label,value in (("latitude",lat),("longitude",lon),("elevation",alt)):
                if type(value) not in (int,float) or not math.isfinite(value):
                    raise ValueError(f"Emitter {label} missing or invalid")
            if not -90 <= lat <= 90:
                raise ValueError(f"Emitter latitude {lat:g} outside -90 to 90 degrees")
            if not -180 <= lon <= 180:
                raise ValueError(f"Emitter longitude {lon:g} outside -180 to 180 degrees")
            if not 0 <= alt <= 25000:
                raise ValueError(f"Emitter elevation {alt:g} FT MSL outside supported 0-25000 FT")
            unit_id = data.get("unitId")
            # Unit.getID() may return numeric text on DCS versions affected by
            # the reported API type bug. Also support older mission adapters.
            if isinstance(unit_id,str) and len(unit_id)<=32 and re.fullmatch(r"[0-9]+(?:\.0+)?",unit_id):
                unit_id=float(unit_id)
            if (type(unit_id) not in (int,float) or not math.isfinite(unit_id)
                    or not 1 <= unit_id <= 1e12 or int(unit_id) != unit_id):
                version=data.get("missionVersion") or "unversioned"
                raise ValueError(f"Aircraft ID missing or invalid in mission adapter {version}")
            unit_id = int(unit_id)
            distance = data.get("rangeNm")
            if type(distance) not in (int,float) or not math.isfinite(distance) or distance < 0:
                raise ValueError("Emitter range missing or invalid; update the server mission script")
            if distance > self.MAX_TRANSFER_RANGE_NM:
                raise ValueError(f"Emitter at {distance:.1f} NM exceeds the {self.MAX_TRANSFER_RANGE_NM} NM transfer limit")
            if self.records and unit_id != self.records[0]["unitId"]:
                raise ValueError("Aircraft changed")
            label = re.sub(r"[^A-Z0-9]", "", str(data.get("displayName", "EMITTER")).upper())[:12] or "EMITTER"
            self.records.append(dict(slot=self._start+len(self.records), label=label,
                                     latitude=lat, longitude=lon, elevationFt=int(alt), unitId=unit_id,
                                     unitName=self._unit))
            if self._player is not None:
                self.records[-1]['playerName'] = self._player
            if self._gathered_at is None:
                self._gathered_at = time.monotonic()
            if len(self.records) < len(self._names):
                if not self._request_snapshot(self._names[len(self.records)]):
                    raise ValueError("Waypoint request unavailable")
                return
            if time.monotonic()-self._gathered_at > 4:
                raise ValueError("Coordinates expired while gathering; select fewer emitters and send again")
            self._launch()
        except (ValueError, KeyError, TypeError) as exc:
            self.fail(str(exc))

    def _open_results(self):
        if self._socket is None:
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                self._socket.bind(("127.0.0.1", 44325))
                self._socket.setblocking(False)
            except OSError:
                self._socket.close()
                self._socket = None
                self.health_message = "Local waypoint result port 44325 unavailable"
                return False
        return True

    def _probe_status(self):
        if not self._open_results():
            return
        self._probe_nonce = secrets.token_hex(16)
        probe = self._probe_nonce
        packet = json.dumps({"token":self.token,"job":probe,"kind":"status"}).encode()+b"\n"
        def check_export():
            try:
                with socket.create_connection(("127.0.0.1",44327),timeout=1) as connection:
                    connection.sendall(packet)
                    connection.shutdown(socket.SHUT_WR)
            except OSError:
                self._events.put((probe,"Waypoint export offline; rerun the client installer for your DCS profile"))
        threading.Thread(target=check_export,daemon=True).start()

    def _launch(self):
        # The server has just revalidated every emitter. No UI coordinate strings
        # or caller-provided Lua are accepted by this interface.
        if not self._open_results():
            self.fail(self.health_message)
            return
        payload = {"token": self.token, "job": self._job, "points": self.records}
        packet = json.dumps(payload, separators=(",", ":")).encode("ascii")+b"\n"
        self._phase = "upload"
        self._deadline = time.monotonic()+15
        self._acknowledged = False
        self.message = "Connecting to jet; leave right DDI/UFC controls alone"
        job = self._job
        def upload():
            try:
                with socket.create_connection(("127.0.0.1", 44327), timeout=1) as connection:
                    connection.sendall(packet)
                    connection.shutdown(socket.SHUT_WR)
            except OSError:
                self._events.put((job, "Jet export unavailable: rerun install-native-panel.ps1 and restart DCS"))
        threading.Thread(target=upload, daemon=True).start()

    def cancel(self):
        if self.busy:
            if self._phase == "upload" and self._socket:
                self._heartbeat(False)
            self.fail("Transfer stopped; a waypoint may be partly entered. Check the jet.")

    def _heartbeat(self, active):
        try:
            self._socket.sendto(json.dumps({"token": self.token, "job": self._job, "active": active}).encode(),
                                ("127.0.0.1", 44326))
        except OSError:
            pass

    def poll(self, ready, unit, player=None):
        if self.busy and (not ready or unit != self._unit or (self._player is not None and player != self._player)):
            self.cancel()
        while not self._events.empty():
            job, error = self._events.get_nowait()
            if job == self._probe_nonce:
                self.health_message = error
                self._health_time = 0.0
            if job == self._job and self.busy:
                self.fail(error)
        if self._socket:
            for _ in range(16):
                try:
                    raw, address = self._socket.recvfrom(4097)
                except (BlockingIOError, ConnectionResetError):
                    break
                try:
                    data = json.loads(raw)
                    if (address[0] != "127.0.0.1" or len(raw) > 4096 or type(data) is not dict
                            or data.get("token") != self.token):
                        continue
                    if self._probe_nonce and data.get("probe") == self._probe_nonce:
                        compatible = data.get("identityMode") == "unit-or-pilot-runtime"
                        self._health_time = time.monotonic() if data.get("available") is True and compatible else 0.0
                        self.health_message = (str(data.get("message","Waypoint export not available"))[:200] if compatible else
                            "Waypoint export outdated; rerun the client installer and restart DCS")
                        continue
                    if data.get("job") != self._job or not self.busy:
                        continue
                    self.message = str(data.get("message", ""))[:500]
                    if not self._acknowledged:
                        self._acknowledged = True
                        self._deadline = time.monotonic()+240
                    if data.get("done") is True:
                        self.busy = False
                        self._phase = "idle"
                except (ValueError, TypeError):
                    continue
        now = time.monotonic()
        if ready and unit and not self.busy:
            if self._last_probe and not self._health_time and now-self._last_probe>2:
                if self.health_message == "Checking waypoint export...":
                    self.health_message = "Waypoint export not responding; check GrowlerJetExport in dcs.log"
            if now-self._last_probe>=3:
                self._last_probe=now
                self._probe_status()
        if self._health_time and now-self._health_time>8:
            self._health_time=0.0
            self.health_message="Waypoint export disconnected; restart DCS and the relay"
        if self.busy and self._phase == "upload" and now-self._last_heartbeat > .2:
            self._heartbeat(True)
            self._last_heartbeat = now
        if self.busy and now > self._deadline:
            self.cancel()
            self.message = "Transfer timed out; outcome unverified. Check waypoints in the jet."

    def close(self):
        self.cancel()
        if self._socket:
            self._socket.close()
