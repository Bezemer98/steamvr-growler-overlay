"""Authenticated TLS client for the DCS server's Growler control bridge."""

from __future__ import annotations

import json
import hashlib
import hmac
import socket
import ssl
import re
import secrets
from urllib.parse import quote, unquote


class BridgeError(RuntimeError):
    pass


class BridgeClient:
    def __init__(self, host: str, port: int, token: str, ca_file: str = "",
                 cert_sha256: str = "", pair_code: str = "") -> None:
        self.host = host
        self.port = int(port)
        self.token = token.strip().lower()
        self.ca_file = ca_file
        self.cert_sha256 = cert_sha256.replace(":", "").strip().lower()
        self.pair_code = pair_code.strip().lower()
        self._socket: ssl.SSLSocket | None = None
        self._reader = None
        self._sequence = 0

    def connect(self, automatic_match=None) -> None:
        if len(self.token) != 32 or any(c not in "0123456789abcdef" for c in self.token):
            raise BridgeError("Pilot token must be 32 hexadecimal characters")
        if self.cert_sha256:
            if len(self.cert_sha256) != 64 or any(c not in "0123456789abcdef" for c in self.cert_sha256):
                raise BridgeError("Server certificate fingerprint must be 64 hexadecimal characters")
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        else:
            context = ssl.create_default_context(cafile=self.ca_file or None)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        raw = socket.create_connection((self.host, self.port), timeout=5)
        try:
            secure = context.wrap_socket(raw, server_hostname=self.host)
            self._socket = secure
            if self.cert_sha256:
                actual = hashlib.sha256(secure.getpeercert(binary_form=True)).hexdigest()
                if not hmac.compare_digest(actual, self.cert_sha256):
                    raise BridgeError("Server certificate fingerprint does not match")
            secure.settimeout(5)
            self._reader = secure.makefile("rb")
            if automatic_match is not None:
                tag, secret = secrets.token_hex(16), secrets.token_hex(16)
                secure.sendall(f"AUTO|1|{self.token}|{tag}|{secret}\n".encode("ascii"))
                try:
                    reply = self._read_fields()
                except BridgeError as exc:
                    raise BridgeError("Automatic matching unavailable: check or update the server hook") from exc
                if reply != ["AUTO_PENDING", "1"]:
                    raise BridgeError("Automatic matching unavailable: check or update the server hook")
                automatic_match(tag, secret)
                secure.sendall(f"AUTO_CONFIRM|1|{secret}\n".encode("ascii"))
                if self._read_fields() != ["AUTO_OK", "1"]:
                    raise BridgeError("Server rejected automatic pilot matching")
                return
            if self.pair_code:
                if len(self.pair_code) != 32 or any(c not in "0123456789abcdef" for c in self.pair_code):
                    raise BridgeError("Invalid pairing code")
                secure.sendall(f"PAIR|1|{self.token}|{self.pair_code}\n".encode("ascii"))
                pairing = self._read_fields()
                if pairing == ["PAIR_PENDING", "1"]:
                    raise BridgeError(f"In DCS chat type: /growler {self.pair_code}")
                if pairing != ["PAIR_OK", "1"]:
                    raise BridgeError("Server rejected pairing request")
            secure.sendall(f"AUTH|1|{self.token}\n".encode("ascii"))
            reply = self._read_fields()
            if reply[:2] != ["AUTH_OK", "1"]:
                raise BridgeError("Server rejected this pilot credential")
        except Exception:
            self.close()
            raw.close()
            raise

    def close(self) -> None:
        reader, secure = self._reader, self._socket
        self._reader = None
        self._socket = None
        if reader is not None:
            try:
                reader.close()
            except OSError:
                pass
        if secure is not None:
            try:
                secure.close()
            except OSError:
                pass

    def interrupt(self) -> None:
        """Unblock the worker's socket read without closing its buffered reader."""
        secure = self._socket
        if secure is not None:
            try:
                secure.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def request(self, kind: str, action: str = "", value: str = "", *, command_context: str = "") -> object:
        if self._socket is None:
            raise BridgeError("Not connected")
        self._sequence += 1
        sequence = self._sequence
        if kind == "SET":
            if command_context and not re.fullmatch(r"[0-9]+:[0-9]+:[0-9]+", command_context):
                raise BridgeError("Invalid aircraft context")
            context = f"|{command_context}" if command_context else ""
            line = f"REQ|{sequence}|SET|{quote(action, safe='')}|{quote(value, safe='')}{context}\n"
        elif kind == "MAP" and re.fullmatch(r"PAGE(?:_(?:EWR|SAM|SHORAD|SEA|OTHER))?(?:_R(?:20|40|60|80|100))?", action):
            if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= 1000:
                raise BridgeError("Invalid coordinate page")
            line = f"REQ|{sequence}|MAP|{action}|{int(value)}\n"
        elif kind == "DLINK" and action in ("FLIGHT", "GLOBAL") and not value:
            line = f"REQ|{sequence}|DLINK|{action}|\n"
        elif kind in ("STATUS", "TARGETS", "MAP") and not action and not value:
            line = f"REQ|{sequence}|{kind}\n"
        else:
            raise BridgeError("Unsupported request")
        self._socket.sendall(line.encode("utf-8"))
        reply = self._read_fields()
        if len(reply) != 4 or reply[0] != "RES" or reply[1] != str(sequence):
            raise BridgeError("Malformed or out-of-order server response")
        payload = unquote(reply[3])
        if reply[2] == "ERROR":
            raise BridgeError(payload)
        if reply[2] != "OK":
            raise BridgeError("Unknown server response")
        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise BridgeError("Server returned invalid JSON") from exc

    def _read_fields(self) -> list[str]:
        if self._reader is None:
            raise BridgeError("Not connected")
        raw = self._reader.readline(16385)
        if not raw or len(raw) >= 16385:
            raise BridgeError("Server closed the connection or sent an oversized record")
        try:
            return raw.decode("utf-8").rstrip("\r\n").split("|")
        except UnicodeDecodeError as exc:
            raise BridgeError("Server returned invalid UTF-8") from exc
