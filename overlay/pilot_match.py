"""Track the local DCS connection and correlate its RPC offer with TLS."""
import hmac
import ipaddress
import threading
import time

from .protocol import BridgeError


def normalize_endpoint(value):
    if not isinstance(value, str) or len(value) > 80:
        return ""
    host, sep, port = value.rpartition(":")
    try:
        if sep and port.isascii() and port.isdecimal() and 1 <= int(port) <= 65535:
            return f"{ipaddress.IPv4Address(host)}:{int(port)}"
    except ValueError:
        pass
    return ""


class PilotMatch:
    def __init__(self, endpoint):
        self.endpoint = normalize_endpoint(endpoint)
        if not self.endpoint:
            raise ValueError("Set dcs_endpoint to the DCS server IPv4 address and game port")
        self._condition = threading.Condition()
        self._identity = None
        self._seen = 0.0
        self._sequence = 0
        self._pending = None
        self._offer = None
        self._problem = "Waiting for the DCS multiplayer connection"
        self._stopping = False

    def observe(self, req, address):
        """Process a locally authenticated datagram; return an eligible RPC probe."""
        with self._condition:
            identity = (address, req["session"])
            if self._identity and address == self._identity[0] and req["id"] <= self._sequence:
                return None
            if req.get("dcs_endpoint") != self.endpoint:
                problem = ("Joined DCS server differs from the configured endpoint"
                           if req.get("dcs_endpoint") else "Join the configured DCS server")
            elif req.get("match_rpc") is not True:
                problem = "DCS pilot matching RPC unavailable"
            else:
                problem = ""
            self._identity, self._sequence = identity, req["id"]
            self._seen, self._problem = time.monotonic(), problem
            self._condition.notify_all()
            if problem or not self._pending or self._pending[0] != identity:
                return None
            offer = req.get("match_offer")
            tag = self._pending[1]
            if isinstance(offer, str) and offer.isascii() and len(offer) == 32 and req.get("match_id") == tag:
                self._offer = offer
            return tag

    def current(self):
        with self._condition:
            if self._stopping:
                raise BridgeError("Relay stopping")
            if time.monotonic() - self._seen > 3 and self._identity:
                raise BridgeError("Waiting for the DCS multiplayer connection")
            if self._problem:
                raise BridgeError(self._problem)
            return self._identity

    def check(self, identity):
        if self.current() != identity:
            raise BridgeError("DCS multiplayer session changed")

    def belongs_to(self, identity, req, address):
        with self._condition:
            return bool(identity and identity == self._identity == (address, req["session"])
                        and not self._problem and req.get("dcs_endpoint") == self.endpoint
                        and req.get("match_rpc") is True)

    def wait_for_offer(self, identity, tag, secret):
        with self._condition:
            self.check(identity)
            self._pending, self._offer = (identity, tag), None
            deadline = time.monotonic() + 5
            try:
                while True:
                    self.check(identity)
                    if self._offer and hmac.compare_digest(self._offer, secret):
                        return
                    if time.monotonic() >= deadline:
                        raise BridgeError("DCS pilot matching pending: no verified RPC offer from the configured server")
                    self._condition.wait(0.25)
            finally:
                self._pending = self._offer = None

    def stop(self):
        with self._condition:
            self._stopping = True
            self._condition.notify_all()
