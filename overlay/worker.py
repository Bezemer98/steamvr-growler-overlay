"""Background connection worker; the UI remains responsive during reconnects."""

from __future__ import annotations

import queue
import threading
import time

from PySide6.QtCore import QThread, Signal

from .protocol import BridgeClient, BridgeError
from .session_transport import DcsSessionClient


class NetworkWorker(QThread):
    # The DCS hook requires >=0.15 s between SET requests. Pace all queued
    # commands, including read-only waypoint snapshots, without replaying any.
    COMMAND_INTERVAL = 0.20
    link_changed = Signal(bool, str)
    status_received = Signal(dict)
    targets_received = Signal(list)
    map_received = Signal(dict)
    dlink_received = Signal(dict)
    command_finished = Signal(str, str, bool, str)
    waypoint_received = Signal(str, dict)

    def __init__(self, settings: dict) -> None:
        super().__init__()
        self.settings = settings
        self._commands: queue.Queue[tuple[str, str, str]] = queue.Queue(maxsize=32)
        self._stopping = False
        self._connected = False
        self._command_lock = threading.Lock()
        self.pilot_match = None
        self.session_channel = None
        self.match_identity = None
        self._active_client: BridgeClient | DcsSessionClient | None = None
        self._map_enabled = False
        self._map_request = (0, "ALL")
        self._map_range = 100
        self._dlink_scope = "OFF"

    def set_dlink_scope(self, scope: str) -> None:
        self._dlink_scope = scope

    def set_map_range(self, range_nm: int) -> None:
        self._map_range = range_nm if type(range_nm) is int and range_nm in (20,40,60,80,100) else 100

    def set_map_enabled(self, enabled: bool) -> None:
        self._map_enabled = enabled

    def set_map_page(self, page: int, category: str = "ALL") -> None:
        page = page if type(page) is int and 0 <= page <= 1000 else 0
        category = category if category in {"ALL", "EWR", "SAM", "SHORAD", "SEA", "OTHER"} else "ALL"
        self._map_request = (page, category)

    def submit(self, action: str, value: str = "", command_context: str = "") -> bool:
        with self._command_lock:
            if not self._connected or ((self.pilot_match or self.session_channel) and not command_context):
                return False
            try:
                self._commands.put_nowait((action, value, command_context))
                return True
            except queue.Full:
                return False

    def stop(self) -> None:
        self._stopping = True
        if self.pilot_match:
            self.pilot_match.stop()
        client = self._active_client
        if client is not None:
            client.interrupt()
        self.wait()

    def _discard_queued_commands(self) -> None:
        while True:
            try:
                self._commands.get_nowait()
            except queue.Empty:
                return

    def run(self) -> None:
        while not self._stopping:
            client = DcsSessionClient(self.session_channel) if self.session_channel else BridgeClient(
                host=self.settings["host"],
                port=self.settings.get("port", 44321),
                token=self.settings["token"],
                ca_file=self.settings.get("ca_file", ""),
                cert_sha256=self.settings.get("cert_sha256", ""),
                pair_code=self.settings.get("pair_code", ""),
            )
            self._active_client = client
            try:
                if self.pilot_match:
                    identity = self.pilot_match.current()
                    client.connect(lambda tag, secret: self.pilot_match.wait_for_offer(identity, tag, secret))
                    self.pilot_match.check(identity)
                    self.match_identity = identity
                else:
                    client.connect()
                    if self.session_channel:
                        self.match_identity = client.identity
                self._connected = True
                self.link_changed.emit(True, "DCS EW session connected" if self.session_channel else "Authenticated")
                next_status = 0.0
                next_targets = 0.0
                next_map = 0.0
                tactical_interval = 1.1
                next_command = 0.0
                map_unsupported = False
                dlink_unsupported = False
                dlink_supported = False
                next_dlink = 0.0
                locations_unsupported = False
                locations_supported = False
                filters_supported = False
                range_supported = False
                while not self._stopping:
                    if self.pilot_match:
                        self.pilot_match.check(identity)
                    elif self.session_channel:
                        client.check()
                    action, value, context = "", "", ""
                    if time.monotonic() >= next_command:
                        try:
                            action, value, context = self._commands.get_nowait()
                        except queue.Empty:
                            pass
                    if action:
                        try:
                            result = (client.request("SET", action, value, command_context=context)
                                      if context else client.request("SET", action, value))
                            if action == "waypoint":
                                self.waypoint_received.emit(value, result if isinstance(result, dict) else {})
                            ok = bool(result.get("ok", False)) if isinstance(result, dict) else False
                            message = str(result.get("message", "")) if isinstance(result, dict) else "Invalid command response"
                            self.command_finished.emit(action, value, ok, message)
                        except BridgeError as exc:
                            if action == "waypoint":
                                self.waypoint_received.emit(value, {"ok":False,"message":str(exc)})
                            self.command_finished.emit(action, value, False, str(exc))
                            if str(exc) in {"Rate limited", "Aircraft context changed", "No server-confirmed aircraft"}:
                                pass
                            else:
                                raise
                        finally:
                            next_command = time.monotonic() + self.COMMAND_INTERVAL

                    now = time.monotonic()
                    if now >= next_status:
                        try:
                            state = client.request("STATUS")
                        except BridgeError as exc:
                            if str(exc) != "Rate limited":
                                raise
                            state = None
                        if isinstance(state, dict):
                            interval_ms = state.get("tacticalIntervalMs")
                            tactical_interval = interval_ms / 1000 + 0.025 if type(interval_ms) is int and 500 <= interval_ms <= 1000 else 1.1
                            dlink_supported = (state.get("ready") is True and state.get("ewDatalink") is True
                                               and state.get("ewDatalinkVersion") == 1)
                            locations_supported = state.get("transmitterLocations") is True
                            filters_supported = state.get("transmitterFilters") is True
                            range_supported = state.get("transmitterRange") is True
                            self.status_received.emit(state)
                        next_status = time.monotonic() + 0.8
                    if now >= next_targets:
                        try:
                            targets = client.request("TARGETS")
                        except BridgeError as exc:
                            if str(exc) != "Rate limited":
                                raise
                            targets = None
                        if isinstance(targets, list):
                            self.targets_received.emit(targets)
                        next_targets = time.monotonic() + 2.1
                    if self._map_enabled and not map_unsupported and self._commands.empty() and now >= next_map:
                        page, category = self._map_request
                        try:
                            if page and (not locations_supported or locations_unsupported or (category!="ALL" and not filters_supported)):
                                snapshot = {"available": False, "page": page, "filter": category,
                                    "message": "Update server hook and mission adapter for transmitter coordinates"}
                            else:
                                map_action = "PAGE" if category=="ALL" else "PAGE_"+category
                                if range_supported:
                                    map_action += "_R"+str(self._map_range)
                                snapshot = client.request("MAP", map_action, str(page)) if page else client.request("MAP")
                            if isinstance(snapshot, dict):
                                map_unsupported = snapshot.get("unsupported") is True
                                self.map_received.emit(snapshot)
                        except BridgeError as exc:
                            if str(exc) == "Rate limited":
                                next_map = time.monotonic() + 1.1
                                continue
                            # An old hook/mission must not break the working
                            # controls when only the optional map is unavailable.
                            if page:
                                locations_unsupported = "Unsupported request" in str(exc)
                            else:
                                map_unsupported = "Unsupported request" in str(exc)
                            self.map_received.emit({"available": False, "page": page, "filter": category,
                                "message": ("Update server hook and mission adapter for tactical MAP. " if map_unsupported else
                                            "Tactical positions temporarily unavailable. ") + str(exc)})
                        next_map = time.monotonic() + (1.1 if page else tactical_interval)
                    scope = self._dlink_scope
                    if (self._map_enabled and scope != "OFF" and dlink_supported and not dlink_unsupported
                            and self._commands.empty() and time.monotonic() >= next_dlink):
                        retry_interval = tactical_interval
                        try:
                            snapshot = client.request("DLINK", scope)
                            if isinstance(snapshot, dict):
                                dlink_unsupported = snapshot.get("unsupported") is True
                                self.dlink_received.emit(snapshot)
                        except BridgeError as exc:
                            if str(exc) not in {"Unsupported request", "Rate limited", "Pilot is not connected",
                                                "Mission API unavailable or command failed"}:
                                raise
                            dlink_unsupported = str(exc) == "Unsupported request"
                            if str(exc) == "Rate limited":
                                retry_interval = 1.1
                            else:
                                self.dlink_received.emit({"available": False})
                        next_dlink = time.monotonic() + retry_interval
                    self.msleep(25)
            except Exception as exc:
                with self._command_lock:
                    self._connected = False
                    self.match_identity = None
                    self._discard_queued_commands()
                client.close()
                self.link_changed.emit(False, str(exc))
                if not self._stopping:
                    for _ in range(20):
                        if self._stopping:
                            break
                        self.msleep(100)
            finally:
                self._connected = False
                client.close()
                self._active_client = None
