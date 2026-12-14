"""Windowless relay between DCS native widgets and the EW worker.

This process neither creates a window nor installs input hooks. DCS owns all
mouse hit testing and drawing; the relay carries state and named actions only.
"""
import argparse
from collections import OrderedDict, deque
import hmac
import json
import logging
from pathlib import Path
import secrets
import socket
import signal
import sys
import threading
import time

from .settings import load_settings
from .hotas import Controllers, binding_path, load_binding
from .jet_transfer import JetTransfer
from .session_transport import SessionChannel
from .esm_notifications import ESMNotifications
from .local_frames import datagrams

LOG = logging.getLogger(__name__)


VALUES = {
    "xmit": {"ON", "OFF"}, "power": {"LOW", "NORM", "HIGH"},
    "preset": {"OFFENSIVE", "BALANCED", "DEFENSIVE"}, "targeting": {"MANUAL"},
    "f10_markers": {"ON", "OFF"}, "f10_debug": {"ON", "OFF"},
    "display": {"COMPACT", "FULL"},
    "loadout": {"1xALQ99", "2xALQ99", "3xALQ99", "2xALQ249", "2xALQ249_1xALQ99"},
    "band": {"BOTH", "S-BAND", "X-BAND"},
    "offensive_bias": {"AUTO", "FORWARD", "LEFT", "RIGHT", "AFT"},
    "defensive_sector": {"ANY", "FORWARD", "LEFT", "RIGHT", "AFT"},
    "messages": {"LOW", "NORM", "DEBUG"},
    "clear_targets": {""}, "reset_defaults": {""},
    "esm_task": {"WIDE", "BALANCED", "FOCUS"},
    "esm_plan": {"ALL", "EWR", "SAM", "SHORAD", "SEA", "OTHER", "CUSTOM"},
    "esm_focus": {"NEXT", "PREVIOUS", "CLEAR"}, "esm_goal": {"Q3", "Q4"},
    "esm_watch": {"ADD", "REMOVE", "CLEAR"}, "esm_share": {"OFF", "FLIGHT"},

    "esm_fix": {"REQUEST", "CANCEL"}, "esm_sector": {"ALL", "FORWARD", "SELECTED"},
    "esm_heading": {"LEFT", "RIGHT", "TRACK"}, "esm_memory": {"AUTO", "HOLD", "DROP"},
    "esm_reset": {""}, "esm_page": set("12345678"),
    "esm_alerts": {"OFF", "FOCUSED", "ALL"}, "esm_sound": {"OFF", "ON"},
    "esm_auto_release": {"OFF", "ON"}, "esm_events": set("012345678"),
}

POD_VALUES = {
    "pod_mode": {"BARRAGE", "DECEPTION"}, "pod_role": {"ATTACK", "PROTECT"},
    "pod_band": {"VHF_UHF", "L_S", "C", "X", "KU"},
    "pod_power": {"LOW", "NORM", "HIGH"}, "pod_type": {"ALQ99_LOW", "ALQ99_HIGH"},
}
POD_BANDS = {
    "ALQ99_LOW": {"VHF_UHF", "L_S"}, "ALQ99_HIGH": {"C", "X", "KU"},
    "ALQ249_MID": {"L_S", "C", "X"},
}


def valid_pod_action(status, action, value):
    """Validate a setting against the latest authoritative pod snapshot."""
    if status.get("jammingVersion") != 1 or status.get("jammingTransportVersion") != 1:
        return False
    pod_id, sep, choice = value.partition(":")
    if sep != ":" or choice not in POD_VALUES[action] or len(pod_id) != 2 or pod_id[0] != "P" or pod_id[1] not in "123456789":
        return False
    pods = status.get("jammingPods", [])
    if not isinstance(pods, list):
        return False
    pod = next((p for p in pods if isinstance(p, dict) and p.get("id") == pod_id), None)
    if pod is None:
        return False
    if action == "pod_band":
        return choice in POD_BANDS.get(pod.get("type"), set())
    if action == "pod_power":
        return pod.get("mode") == "BARRAGE"
    if action == "pod_role":
        return choice != "PROTECT" or pod.get("mode") == "DECEPTION"
    if action == "pod_mode":
        return choice != "BARRAGE" or pod.get("role") != "PROTECT"
    if action == "pod_type":
        return status.get("loadoutSource") == "MANUAL" and pod.get("type") in {"ALQ99_LOW", "ALQ99_HIGH"}
    return True


def valid_pod_target(status, targets, value):
    if status.get('podAssignmentVersion') != 1 or status.get('podAssignmentTransportVersion') != 1:
        return False
    parts = value.split(':')
    if len(parts) != 3 or len(value) > 24 or parts[1] not in {'1', '2'}:
        return False
    pods = status.get('jammingPods', [])
    if not isinstance(pods, list):
        return False
    pod = next((p for p in pods if isinstance(p, dict) and p.get('id') == parts[0]), None)
    slot = int(parts[1])
    if not pod or pod.get('role') != 'ATTACK' or slot > pod.get('capacity', 0):
        return False
    track_id = parts[2]
    if track_id == 'NONE':
        return True
    for other in pods:
        if isinstance(other, dict) and other.get('role') == 'ATTACK':
            for index, channel in enumerate(other.get('channels', []), 1):
                if channel and channel[0] == track_id and (other['id'], index) != (pod['id'], slot):
                    return False
    return any(t.get('jamSupported') is True and t.get('band') == pod.get('band')
               and isinstance(t.get('track'), dict) and t['track'].get('id') == track_id
               and t['track'].get('state') == 'FRESH' and t['track'].get('age', 100) <= 6
               and t['track'].get('quality', 0) >= (4 if pod.get('mode') == 'DECEPTION' else status.get('barrageMinQuality', 3))
               for t in targets)


class NativePanelRelay:
    PORT = 44324

    def __init__(self, worker, token, port=PORT, *, session_channel=None, hotas_path=None):
        if not isinstance(token, str) or len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
            raise ValueError("Invalid native-panel key; rerun scripts/install-native-panel.ps1")
        self.worker, self.token = worker, token
        self.esm_notifications = ESMNotifications()
        self.session_channel = session_channel
        self._controllers = None
        self._hotas_binding = None
        self._hotas_path = hotas_path
        self._hotas_revision = None
        self._next_hotas_check = 0.0
        self._hotas_epoch = secrets.token_hex(8)
        self._hotas_count = 0
        self.connected = False
        self.status, self.targets = {}, []
        self.message = "Waiting for authenticated server connection"
        self._state_time = 0.0
        self._status_expired = False
        self._manual_requested = False
        self._lock = threading.RLock()
        self._commands = OrderedDict()
        self._outgoing = OrderedDict()
        self._frames_logged = False
        self._ui_report = None
        self._map = {"available": False, "message": "Open MAP to request tactical positions"}
        self._map_time = 0.0
        self._dlink = {}
        self._dlink_time = 0.0
        self._locations = {}
        self._locations_time = 0.0
        self.jet = JetTransfer(worker, token)
        self._map_wanted_at = 0.0
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self._socket.bind(("127.0.0.1", port))
            self._socket.setblocking(False)
        except Exception:
            self._socket.close()
            raise
    def _refresh_hotas(self, now):
        if self._hotas_path is None or now < self._next_hotas_check:
            return
        self._next_hotas_check = now + 1.0
        try:
            try:
                stat = self._hotas_path.stat()
                revision = stat.st_ino, stat.st_mtime_ns, stat.st_size
            except FileNotFoundError:
                revision = None
            if revision == self._hotas_revision:
                return
            self._hotas_revision = revision
            binding = load_binding(self._hotas_path) if revision is not None else None
            if binding == self._hotas_binding:
                return
            if binding is not None and self._controllers is None:
                self._controllers = Controllers()
            elif binding is None and self._controllers is not None:
                self._controllers.close()
                self._controllers = None
            self._hotas_binding = binding
            if binding:
                LOG.info("Panel toggle assigned to %s", binding.label)
            else:
                LOG.info("Panel toggle cleared")
        except (ImportError, AttributeError, ValueError, TypeError, OSError, RuntimeError) as exc:
            LOG.warning("Could not reload controller binding: %s", exc)

    def link_changed(self, connected, detail):
        with self._lock:
            if (connected, detail) != (self.connected, self.message):
                LOG.info("Server link: %s", detail)
            self.connected = connected
            self.message = detail
            if not connected:
                self._status_expired = False
                self.esm_notifications.reset()
                self._manual_requested = False
                self.jet.cancel()
                self.status, self.targets = {}, []
                self._map = {"available": False, "message": "Server disconnected"}
                self._map_time = 0.0
                self._dlink = {}
                self._locations = {}
                self._locations_time = 0.0

    def status_received(self, status):
        with self._lock:
            if (status.get("unit") != self.status.get("unit") or status.get("player") != self.status.get("player")
                    or status.get("commandContext") != self.status.get("commandContext")
                    or not status.get("ready")):
                self._manual_requested = False
                if self.session_channel and self.status:
                    self.targets = []
                self.jet.cancel()
                self._map = {"available": False, "message": "Waiting for this aircraft's tactical positions"}
                self._map_time = 0.0
                self._dlink = {}
                self._locations = {}
                self._locations_time = 0.0
            if self._dlink_identity(status) != self._dlink_identity(self.status):
                self._map = {"available": False, "message": "Waiting for this aircraft's tactical positions"}
                self._map_time = 0.0
                self._dlink = {}
            elif status.get("ewDatalink") is not True or not status.get("ready"):
                self._dlink = {}
            self.status = status
            self.esm_notifications.update(status)
            self._state_time = time.monotonic()
            if status.get('targetingMode') == 'MANUAL':
                self._manual_requested = False
            elif self.connected and status.get('ready') and status.get('unit') and not self._manual_requested:
                # Existing missions start in AUTO. Set this pilot's occupied
                # aircraft to MANUAL once and wait for server confirmation.
                context = status.get("commandContext", "")
                self._manual_requested = (self.worker.submit("targeting", "MANUAL", context)
                                          if context else self.worker.submit("targeting", "MANUAL"))

    def targets_received(self, targets):
        with self._lock:
            self.targets = targets

    def command_finished(self, action, value, ok, detail):
        with self._lock:
            if action == "waypoint":
                return
            self.message = detail or ("Command applied" if ok else "Command rejected")

    def waypoint_received(self, name, snapshot):
        with self._lock:
            self.jet.snapshot(name, snapshot)

    def map_received(self, snapshot):
        with self._lock:
            if (snapshot.get("trackVersion") == 1 and snapshot.get("available") is True
                    and self._dlink_identity(snapshot) != self._dlink_identity(self.status)):
                self._map = {"available": False, "message": "Aircraft changed; waiting for fresh ESM tracks"}
                return
            if type(snapshot.get("page")) is int and snapshot["page"] > 0:
                if snapshot.get("unit") == self.status.get("unit") or not snapshot.get("available"):
                    self._locations = snapshot
                    self._locations_time = time.monotonic()
                return
            self._map = snapshot if not snapshot.get("available") or snapshot.get("unit") == self.status.get("unit") else {
                "available": False, "message": "Aircraft changed; waiting for tactical positions"}
            self._map_time = time.monotonic()

    @staticmethod
    def _dlink_identity(snapshot):
        return tuple(snapshot.get(key) for key in ("missionGeneration", "unit", "slotId", "coalition"))

    def dlink_received(self, snapshot):
        with self._lock:
            if (self.connected and self.status.get("ready") and snapshot.get("available") is True
                    and snapshot.get("version") == 1
                    and self._dlink_identity(snapshot) == self._dlink_identity(self.status)):
                self._dlink = snapshot
                self._dlink_time = time.monotonic()
            elif not snapshot.get("available"):
                self._dlink = {}

    def handle(self, raw, address):
        limit = 16384 if self.session_channel else 4096
        if address[0] != "127.0.0.1" or len(raw) > limit:
            return None
        try:
            req = json.loads(raw)
        except (ValueError, UnicodeError):
            return None
        if not isinstance(req, dict) or not isinstance(req.get("token"), str):
            return None
        if not req["token"].isascii() or not hmac.compare_digest(req["token"], self.token):
            return None
        seq, session = req.get("id"), req.get("session")
        if (type(req.get("v")) is not int or req["v"] != 1 or type(seq) is not int or not 1 <= seq <= 2**31 - 1
                or not isinstance(session, str) or not 1 <= len(session) <= 64):
            return None
        scope = req.get("dlink_scope")
        if scope not in ("FLIGHT", "GLOBAL") or req.get("map_visible") is not True:
            scope = "OFF"
        with self._lock:
            channel = self.session_channel
            if channel and not channel.observe(req, address):
                return None
            if "dlink_scope" in req:
                self.worker.set_dlink_scope(scope)
            if req.get("map_visible") is True:
                self._map_wanted_at = time.monotonic()
                page = req.get("map_page", 0)
                page = page if type(page) is int and 0 <= page <= 1000 else 0
                category=req.get("map_filter", "ALL")
                category=category if isinstance(category,str) and category in {"ALL","EWR","SAM","SHORAD","SEA","OTHER"} else "ALL"
                self.worker.set_map_page(page,category)
                range_nm=req.get("map_range",100)
                range_nm=range_nm if type(range_nm) is int and range_nm in (20,40,60,80,100) else 100
                self.worker.set_map_range(range_nm)
                self.worker.set_map_enabled(True)
            if type(req.get("ui_ready")) is bool:
                report = (req["ui_ready"], str(req.get("ui_error", ""))[:500])
                if report != self._ui_report:
                    self._ui_report = report
                    detail = "GUI ready; in DCS press Ctrl+Shift+J" if report[0] else (
                        "GUI creation failed: " + report[1] if report[1] else "GUI initializing")
                    LOG.info("DCS native hook: %s", detail)
            status_age = time.monotonic() - self._state_time
            expired = bool(self.connected and self.status.get("ready") and status_age > 4.0)
            if expired and not self._status_expired:
                LOG.warning("EW STATUS expired after %.2fs while transport remains connected", status_age)
            elif self._status_expired and self.connected and self.status.get("ready") and status_age <= 4.0:
                LOG.info("EW STATUS freshness recovered without a transport reconnect")
            self._status_expired = expired
            fresh = (self.connected and status_age <= 4.0
                     and (not channel or channel.belongs_to(self.worker.match_identity, req, address)))
            ready = bool(fresh and self.status.get("ready"))
            context = self.status.get("commandContext", "") if channel else ""
            command_ready = ready and (not channel or bool(context and req.get("command_context") == context))
            accepted = None
            if req.get("kind") in ("jet_send", "jet_cancel"):
                key = (address, session)
                previous = self._commands.get(key, 0)
                if seq > previous:
                    self._commands[key] = seq
                    self._commands.move_to_end(key)
                    if len(self._commands) > 32:
                        self._commands.popitem(last=False)
                    if req["kind"] == "jet_cancel":
                        self.jet.cancel()
                        accepted = True
                    else:
                        names = req.get("value")
                        known = {t.get("name") for t in self.targets}
                        eligible = type(names) is list and all(isinstance(n,str) and n in known for n in names)
                        limit=req.get("map_range",100)
                        limit=limit if type(limit) is int and limit in (20,40,60,80,100) else 100
                        accepted = bool(command_ready and self.status.get("waypointExport") is True and eligible and
                            self.jet.start(names, req.get("waypoint_start"), self.status.get("unit"), limit,
                                           self.status.get("player"), command_context=context))
                        if not accepted and not self.jet.busy:
                            self.jet.message = "Transfer rejected: update server or check slot, emitters and waypoint capacity"
                else:
                    accepted = False
            elif req.get("kind") == "set":
                # Never enqueue a repeated UDP command. Commands are sent once
                # by DCS and cannot be replayed by a duplicate datagram.
                key = (address, session)
                previous = self._commands.get(key, 0)
                if seq > previous:
                    self._commands[key] = seq
                    self._commands.move_to_end(key)
                    if len(self._commands) > 32:
                        self._commands.popitem(last=False)
                    action, value = req.get("action"), req.get("value")
                    valid = isinstance(action, str) and isinstance(value, str)
                    if valid:
                        valid = value in VALUES.get(action, set()) or (
                            action == "target" and self.status.get("targetingMode") == "MANUAL"
                            and any(t.get("name") == value for t in self.targets))
                        if action in POD_VALUES:
                            valid = valid_pod_action(self.status, action, value)
                        if action == 'pod_target':
                            valid = valid_pod_target(self.status, self.targets, value)
                        if action in {"esm_focus", "esm_focus1", "esm_focus2", "esm_tdoa1", "esm_tdoa2"}:
                            esm = self.status.get("esm", {})
                            choices = esm.get("options", []) if isinstance(esm, dict) else []
                            valid = valid or any(t.get("id") == value for t in choices)
                            if action == "esm_focus":
                                valid = valid or any(isinstance(e, list) and len(e) == 8 and e[3] == value
                                                     for e in esm.get("events", []))
                            if action != "esm_focus" and value in {"NONE", "CURRENT"}:
                                valid = True
                        if action == "esm_watch_set":
                            parts = value.split(",") if value else []
                            valid = len(value) <= 160 and len(parts) <= 8 and all(
                                p.startswith("T") and p[1:].isascii() and p[1:].isdigit() for p in parts)
                        if action in {"esm_tdoa_finish", "esm_tdoa_auto"}:
                            request_id, sep, choice = value.partition(":")
                            jobs = self.status.get("esm", {}).get("tdoaSlots", [])
                            valid = (len(value) <= 24 and sep == ":" and
                                     choice in ({"HOLD", "RELEASE"} if action == "esm_tdoa_finish" else {"ON", "OFF"}) and
                                     any(j.get("kind") == "OWN" and j.get("requestId") == request_id for j in jobs))
                        if action in {"esm_accept", "esm_decline"}:
                            esm = self.status.get("esm")
                            incoming = esm.get("incoming") if isinstance(esm, dict) else None
                            incoming = incoming if isinstance(incoming, dict) else {}
                            valid = bool(incoming.get("id") == value and value.startswith("R")
                                         and value[1:].isascii() and value[1:].isdigit() and len(value) <= 12)
                        if action.startswith("esm_"):
                            valid = bool(valid and self.status.get("esmSettingsVersion") == 4
                                         and self.status.get("esmSettingsTransportVersion") == 4)
                        if action == 'xmit' and value == 'ON' and self.status.get('targetingMode') != 'MANUAL':
                            valid = False
                    accepted = bool(command_ready and valid and (self.worker.submit(action, value, context)
                                    if context else self.worker.submit(action, value)))
                    self.message = "Command queued" if accepted else "Command rejected: link, slot or value unavailable"
                else:
                    accepted = False
            elif req.get("kind") != "poll":
                return None
            response = {"v": 1, "session": session, "id": seq, "connected": fresh,
                        "ready": ready, "status": self.status if fresh else {},
                        "targets": self.targets if fresh else [], "message": self.message,
                        "accepted": accepted,
                        "jet": self.jet.state(),
                        "dlink": self._dlink if ready and self._dlink.get("scope") == scope and
                            time.monotonic()-self._dlink_time <= 4.0 else {},
                        "locations": self._locations if fresh and self._locations.get("page") == req.get("map_page") and
                            self._locations.get("filter","ALL") == req.get("map_filter","ALL") and
                            self._locations.get("rangeNm",100) == req.get("map_range",100) and
                            (not self._locations.get("available") or self._locations.get("unit") == self.status.get("unit")) and
                            time.monotonic()-self._locations_time <= 4.0 else
                            {"available": False, "message": "Waiting for transmitter coordinates"},
                        "map": self._map if fresh and (not self._map.get("available") or time.monotonic()-self._map_time <= 4.0) else
                            {"available": False, "message": "Waiting for fresh tactical positions"}}
            if req.get("local_frames") == 1:
                response["local_frames"] = 1
                response["ew_token"] = self.token
            if channel:
                response["ew_token"] = self.token
                response["ew_request"] = channel.outbound(req, address)
                if self._controllers:
                    response["hotas_epoch"] = self._hotas_epoch
                    response["hotas_count"] = self._hotas_count
            encoded = json.dumps(response, ensure_ascii=True, separators=(",", ":")).encode("ascii")
            if len(encoded) > 60000 and response["dlink"]:
                response["dlink"] = {}
                encoded = json.dumps(response, ensure_ascii=True, separators=(",", ":")).encode("ascii")
            if len(encoded) > 60000:
                response.update(ready=False, targets=[], status={}, message="Native panel state exceeds datagram limit")
                encoded = json.dumps(response).encode("ascii")
            return encoded

    def poll(self):
        self._refresh_hotas(time.monotonic())
        if self._controllers:
            for button in self._controllers.presses():
                if self._controllers.matches(self._hotas_binding, button):
                    self._hotas_count += 1
        with self._lock:
            fresh=self.connected and time.monotonic()-self._state_time<=4.0 and self.status.get("ready")
            self.jet.poll(fresh, self.status.get("unit"), self.status.get("player"))
        if self._map_wanted_at and time.monotonic()-self._map_wanted_at > 1.0:
            self.worker.set_map_enabled(False)
            self._map_wanted_at = 0.0
        for _ in range(32):
            try:
                raw, address = self._socket.recvfrom(65535)
            except (BlockingIOError, ConnectionResetError):
                break
            response = self.handle(raw, address)
            # Process every input, including SET and RPC replies. Coalesce only
            # snapshots while the previous reply is still being transmitted.
            if response is not None and address not in self._outgoing:
                packets=datagrams(response)
                if len(packets)>1 and not self._frames_logged:
                    LOG.info("Local frames v1: splitting %d-byte snapshot into %d bounded packets",len(response),len(packets))
                    self._frames_logged=True
                self._outgoing[address]=(time.monotonic(),deque(packets))
                self._outgoing.move_to_end(address)
                if len(self._outgoing)>32: self._outgoing.popitem(last=False)
        # Pace bursts so an older socket's OS receive queue is not overwhelmed.
        for address,(created,packets) in list(self._outgoing.items()):
            if time.monotonic()-created>1:
                del self._outgoing[address]
                continue
            for _ in range(min(4,len(packets))):
                try:
                    self._socket.sendto(packets.popleft(), address)
                except OSError:
                    pass  # A closed DCS client must not stop the relay.
            if not packets: del self._outgoing[address]

    def close(self):
        if self._controllers:
            self._controllers.close()
        self.jet.close()
        self._socket.close()


def run(settings, config, *, stop_event=None):
    # QCoreApplication provides timers/signals, with no desktop/SteamVR window.
    from PySide6.QtCore import QCoreApplication, QTimer
    from .worker import NetworkWorker

    key_file = config.with_name("native-panel.local.json")
    if not key_file.exists():
        LOG.error("Native panel key missing. Run scripts/install-native-panel.ps1 with DCS closed.")
        return 2
    app = QCoreApplication(sys.argv[:1])
    channel = SessionChannel()
    worker = NetworkWorker(channel)
    try:
        relay = NativePanelRelay(worker, json.loads(key_file.read_text(encoding="utf-8-sig"))["token"],
                                 session_channel=channel, hotas_path=binding_path(config))
    except (ValueError, KeyError, OSError) as exc:
        LOG.error("Native panel setup: %s", exc)
        return 2
    worker.link_changed.connect(relay.link_changed)
    worker.status_received.connect(relay.status_received)
    worker.targets_received.connect(relay.targets_received)
    worker.command_finished.connect(relay.command_finished)
    worker.map_received.connect(relay.map_received)
    worker.dlink_received.connect(relay.dlink_received)
    worker.waypoint_received.connect(relay.waypoint_received)
    timer = QTimer()
    timer.timeout.connect(relay.poll)
    if stop_event is not None:
        timer.timeout.connect(lambda: app.quit() if stop_event.is_set() else None)
    timer.start(15)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    worker.start()
    LOG.info("Native DCS panel relay listening on loopback")
    try:
        return app.exec()
    finally:
        worker.stop()
        relay.close()


def main():
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Growler native DCS panel, without a desktop window")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    return run(load_settings(args.config), args.config)


if __name__ == "__main__":
    raise SystemExit(main())
