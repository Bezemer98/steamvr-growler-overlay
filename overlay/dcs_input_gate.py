"""Authenticated local handshake with DCS before taking the physical mouse."""
import json
from pathlib import Path
import socket
import time


class DcsInputGate:
    def __init__(self, path):
        self.configured = path is not None and Path(path).exists()
        self.status = "INSTALL DCS HELPER"
        self._socket = None
        self._sequence = 0
        self._sent = 0.0
        self._ack = 0.0
        self._ack_sequence = 0
        self._wanted = False
        if self.configured:
            config = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            self._token = config["token"]
            if len(self._token) != 64 or any(c not in "0123456789abcdef" for c in self._token):
                raise ValueError("Invalid local DCS mouse-gate token; rerun the client helper installer")
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._socket.bind(("127.0.0.1", 0))
            self._socket.setblocking(False)
            self.status = "WAITING FOR DCS"

    def update(self, wanted, now=None):
        now = time.monotonic() if now is None else now
        if self._socket is None:
            return False
        while True:
            try:
                raw, address = self._socket.recvfrom(256)
            except (BlockingIOError, ConnectionResetError):
                break
            fields = raw.decode("ascii", errors="replace").split("|")
            if address != ("127.0.0.1", 44323) or len(fields) != 4 or fields[:2] != ["GROWLER_MOUSE", "1"]:
                continue
            if not fields[2].isdigit():
                continue
            sequence = int(fields[2])
            if not self._ack_sequence < sequence <= self._sequence:
                continue
            if fields[3] not in ("CAPTURED", "RELEASED", "PAUSED", "NOT_READY"):
                continue
            self._ack_sequence, self._ack, self.status = sequence, now, fields[3]
        changed = wanted != self._wanted
        self._wanted = wanted
        if changed or now - self._sent >= 0.1:
            self._sequence += 1
            action = "CAPTURE" if wanted else "RELEASE"
            try:
                self._socket.sendto(f"GROWLER_MOUSE|1|{self._token}|{self._sequence}|{action}".encode(), ("127.0.0.1", 44323))
            except OSError:
                self.status = "WAITING FOR DCS"
                return False
            self._sent = now
        if now - self._ack > 0.4:
            self.status = "WAITING FOR DCS"
            return False
        return bool(wanted and self.status == "CAPTURED")

    def close(self):
        if self._socket is not None:
            try:
                self._sequence += 1
                self._socket.sendto(f"GROWLER_MOUSE|1|{self._token}|{self._sequence}|RELEASE".encode(), ("127.0.0.1", 44323))
            except OSError:
                pass  # DCS's independent lease also expires after 750ms.
            finally:
                self._socket.close()
                self._socket = None
