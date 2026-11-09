"""DCS RPC carried by the authenticated native-panel loopback exchange."""

import json
import re
import secrets
import threading
import time
from collections import deque

class TransportError(RuntimeError):
    pass


class SessionChannel:
    def __init__(self):
        self.condition = threading.Condition()
        self.identity = None
        self.retired = deque(maxlen=32)
        self.sequence = 0
        self.active = False
        self.supported = False
        self.seen_at = 0.0
        self.probe_after = 0.0
        self.pending = None
        self.reply = None

    def observe(self, req, address):
        """Called only after the relay validates the datagram and local key."""
        identity = address, req["session"]
        with self.condition:
            if identity in self.retired:
                return False
            if identity != self.identity:
                if self.identity is not None:
                    self.retired.append(self.identity)
                self.identity, self.sequence = identity, 0
                self.probe_after = 0.0
            if req["id"] <= self.sequence:
                return False
            self.sequence = req["id"]
            self.active = req.get("ew_active") is True
            self.supported = req.get("ew_supported") is True
            self.seen_at = time.monotonic()
            reply = req.get("ew_reply")
            if (self.active and self.pending and self.pending[0] == identity and isinstance(reply, dict)
                    and reply.get("ticket") == self.pending[1]["ticket"] and type(reply.get("ok")) is bool
                    and isinstance(reply.get("payload"), str)):
                try:
                    if len(reply["payload"].encode("utf-8")) <= 4096:
                        self.reply = reply["ok"], reply["payload"]
                except UnicodeError:
                    pass
            self.condition.notify_all()
            return True

    def outbound(self, req, address):
        with self.condition:
            if self.active and self.pending and self.pending[0] == (address, req["session"]):
                return self.pending[1]
            return None

    def belongs_to(self, identity, req, address):
        with self.condition:
            return identity is not None and identity == self.identity == (address, req["session"]) and self.active


class DcsSessionClient:
    def __init__(self, channel):
        self.channel = channel
        self.identity = None
        self.generation = None
        self.sequence = 0
        self.stopped = False

    def _check(self):
        channel = self.channel
        if self.stopped or channel.identity != self.identity or not channel.active:
            raise TransportError("No current multiplayer session")
        if time.monotonic() - channel.seen_at > 2:
            raise TransportError("Native relay heartbeat stale")

    def check(self):
        with self.channel.condition:
            self._check()

    def connect(self):
        channel = self.channel
        with channel.condition:
            self.identity = channel.identity
            self._check()
            if not channel.supported:
                raise TransportError("UPDATE REQUIRED")
            if time.monotonic() < channel.probe_after:
                raise TransportError("EW NOT AVAILABLE")
        challenge = secrets.token_hex(16)
        ok, generation = self._exchange({"ticket": challenge, "id": 0}, "EW NOT AVAILABLE")
        if not ok or not re.fullmatch(r"g[0-9]{1,16}-" + challenge, generation):
            raise TransportError("UPDATE REQUIRED")
        self.generation = generation

    def _exchange(self, outbound, timeout_message):
        channel = self.channel
        with channel.condition:
            self._check()
            channel.pending, channel.reply = (self.identity, outbound), None
            deadline = time.monotonic() + 5
            try:
                while True:
                    self._check()
                    if channel.reply is not None:
                        return channel.reply
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        if outbound["id"] == 0:
                            channel.probe_after = time.monotonic() + 30
                        raise TransportError(timeout_message)
                    channel.condition.wait(min(remaining, 0.25))
            finally:
                channel.pending, channel.reply = None, None

    def request(self, kind, action="", value="", *, command_context=""):
        self.sequence += 1
        if kind == "SET" and not command_context:
            raise TransportError("Aircraft context changed")
        ok, payload = self._exchange({
            "ticket": secrets.token_hex(16), "generation": self.generation, "id": self.sequence,
            "kind": kind, "action": action, "value": value, "context": command_context,
        }, "Command outcome unknown; refreshing status" if kind == "SET" else "DCS EW reply timed out")
        if not ok:
            raise TransportError(payload)
        try:
            return json.loads(payload)
        except ValueError as exc:
            raise TransportError("Server returned invalid JSON") from exc

    def interrupt(self):
        with self.channel.condition:
            self.stopped = True
            self.channel.condition.notify_all()

    close = interrupt
