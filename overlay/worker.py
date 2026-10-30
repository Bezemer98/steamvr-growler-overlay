"""Background connection worker; the UI remains responsive during reconnects."""

from __future__ import annotations

import queue
import time

from PySide6.QtCore import QThread, Signal

from .protocol import BridgeClient, BridgeError


class NetworkWorker(QThread):
    link_changed = Signal(bool, str)
    status_received = Signal(dict)
    targets_received = Signal(list)
    command_finished = Signal(str, str, bool, str)

    def __init__(self, settings: dict) -> None:
        super().__init__()
        self.settings = settings
        self._commands: queue.Queue[tuple[str, str]] = queue.Queue(maxsize=32)
        self._stopping = False
        self._connected = False
        self._active_client: BridgeClient | None = None

    def submit(self, action: str, value: str = "") -> bool:
        if not self._connected:
            return False
        try:
            self._commands.put_nowait((action, value))
            return True
        except queue.Full:
            return False

    def stop(self) -> None:
        self._stopping = True
        if self._active_client is not None:
            self._active_client.close()
        self.wait(3000)

    def _discard_queued_commands(self) -> None:
        while True:
            try:
                self._commands.get_nowait()
            except queue.Empty:
                return

    def run(self) -> None:
        while not self._stopping:
            client = BridgeClient(
                host=self.settings["host"],
                port=self.settings.get("port", 44321),
                token=self.settings["token"],
                ca_file=self.settings.get("ca_file", ""),
                cert_sha256=self.settings.get("cert_sha256", ""),
                pair_code=self.settings.get("pair_code", ""),
            )
            self._active_client = client
            try:
                client.connect()
                self._connected = True
                self.link_changed.emit(True, "Authenticated")
                next_status = 0.0
                next_targets = 0.0
                while not self._stopping:
                    try:
                        action, value = self._commands.get_nowait()
                    except queue.Empty:
                        action = ""
                        value = ""
                    if action:
                        try:
                            result = client.request("SET", action, value)
                            ok = bool(result.get("ok", False)) if isinstance(result, dict) else False
                            message = str(result.get("message", "")) if isinstance(result, dict) else "Invalid command response"
                            self.command_finished.emit(action, value, ok, message)
                        except BridgeError as exc:
                            self.command_finished.emit(action, value, False, str(exc))
                            if "Rate limited" in str(exc):
                                pass
                            else:
                                raise

                    now = time.monotonic()
                    if now >= next_status:
                        state = client.request("STATUS")
                        if isinstance(state, dict):
                            self.status_received.emit(state)
                        next_status = now + 0.8
                    if now >= next_targets:
                        targets = client.request("TARGETS")
                        if isinstance(targets, list):
                            self.targets_received.emit(targets)
                        next_targets = now + 2.1
                    self.msleep(25)
            except Exception as exc:
                self.link_changed.emit(False, str(exc))
                self._discard_queued_commands()
                if not self._stopping:
                    for _ in range(20):
                        if self._stopping:
                            break
                        self.msleep(100)
            finally:
                self._connected = False
                client.close()
                self._active_client = None
