import contextlib
import io
import json
from pathlib import Path
import socket
import ssl
import tempfile
import threading
import unittest
from urllib.parse import quote

from overlay.protocol import BridgeClient, BridgeError
from server.setup_connection import prepare


class ConnectionTests(unittest.TestCase):
    def test_map_request_uses_existing_authenticated_tls_transport(self):
        port,thread=self.start_server()
        client=BridgeClient('127.0.0.1',port,self.settings['token'],cert_sha256=self.settings['cert_sha256'])
        self.addCleanup(client.close)
        client.connect()
        self.assertEqual(client.request('MAP'),{'ready':True})
        thread.join(6)
        self.assertEqual(self.received[1],b'REQ|1|MAP\n')

    def test_coordinate_page_uses_bounded_authenticated_map_request(self):
        port,thread=self.start_server()
        client=BridgeClient('127.0.0.1',port,self.settings['token'],cert_sha256=self.settings['cert_sha256'])
        self.addCleanup(client.close)
        client.connect()
        self.assertEqual(client.request('MAP','PAGE','3'),{'ready':True})
        thread.join(6)
        self.assertEqual(self.received[1],b'REQ|1|MAP|PAGE|3\n')

    def test_filtered_page_is_transmitted_as_an_allowlisted_map_action(self):
        port,thread=self.start_server()
        client=BridgeClient('127.0.0.1',port,self.settings['token'],cert_sha256=self.settings['cert_sha256'])
        self.addCleanup(client.close)
        client.connect()
        self.assertEqual(client.request('MAP','PAGE_EWR','3'),{'ready':True})
        thread.join(6)
        self.assertEqual(self.received[1],b'REQ|1|MAP|PAGE_EWR|3\n')

    def test_range_filter_is_transmitted_with_the_coordinate_page(self):
        port,thread=self.start_server()
        client=BridgeClient('127.0.0.1',port,self.settings['token'],cert_sha256=self.settings['cert_sha256'])
        self.addCleanup(client.close)
        client.connect()
        self.assertEqual(client.request('MAP','PAGE_SAM_R40','2'),{'ready':True})
        thread.join(6)
        self.assertEqual(self.received[1],b'REQ|1|MAP|PAGE_SAM_R40|2\n')
        for action in ('PAGE_R0','PAGE_R120','PAGE_SAM_R41','PAGE_INVALID_R40'):
            with self.assertRaises(BridgeError):
                client.request('MAP',action,'2')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.ucid = "a" * 32
        with contextlib.redirect_stdout(io.StringIO()):
            prepare(self.directory, "127.0.0.1", 44321, self.ucid)
        self.settings = json.loads((self.directory / f"pilot-{self.ucid}.local.json").read_text())

    def start_server(self, pairing="", automatic=False):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.directory / "server.crt", self.directory / "server.key")
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)
        self.received = []
        self.errors = []

        def run():
            try:
                with listener:
                    raw, _ = listener.accept()
                    with context.wrap_socket(raw, server_side=True) as secure:
                        secure.settimeout(5)
                        with secure.makefile("rb") as reader:
                            if pairing:
                                self.received.append(reader.readline())
                                secure.sendall(f"{pairing}|1\n".encode())
                                if pairing == "PAIR_PENDING":
                                    return
                            auth = reader.readline()
                            if not auth:
                                return
                            self.received.append(auth)
                            if automatic:
                                secure.sendall(b"AUTO_PENDING|1\n")
                                confirmation = reader.readline()
                                if not confirmation:
                                    return
                                self.received.append(confirmation)
                                secure.sendall(b"AUTO_OK|1\n")
                            else:
                                secure.sendall(b"AUTH_OK|1\n")
                            self.received.append(reader.readline())
                            payload = quote(json.dumps({"ready": True}), safe="")
                            secure.sendall(f"RES|1|OK|{payload}\n".encode())
            except Exception as exc:
                self.errors.append(exc)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 6)
        return listener.getsockname()[1], thread

    def test_automatic_matching_over_pinned_tls_uses_one_attempt_and_never_sends_pair(self):
        port, thread = self.start_server(automatic=True)
        client = BridgeClient("127.0.0.1", port, self.settings["token"],
                              cert_sha256=self.settings["cert_sha256"], pair_code="a"*32)
        self.addCleanup(client.close)
        offers = []
        client.connect(lambda tag, secret: offers.append((tag, secret)))
        tag, secret = offers[0]
        self.assertRegex(tag, r"^[a-f0-9]{32}$")
        self.assertRegex(secret, r"^[a-f0-9]{32}$")
        self.assertNotEqual(tag, secret)
        self.assertEqual(client.request("SET", "power", "LOW", command_context="0:1:123"), {"ready": True})
        thread.join(6)
        self.assertEqual(self.errors, [])
        self.assertEqual(self.received, [
            f"AUTO|1|{self.settings['token']}|{tag}|{secret}\n".encode(),
            f"AUTO_CONFIRM|1|{secret}\n".encode(),
            b"REQ|1|SET|power|LOW|0:1:123\n",
        ])

    def test_automatic_client_never_falls_back_to_pairing_with_old_hook(self):
        port, thread = self.start_server()
        client = BridgeClient("127.0.0.1", port, self.settings["token"],
                              cert_sha256=self.settings["cert_sha256"], pair_code="a"*32)
        with self.assertRaisesRegex(BridgeError, "check or update the server hook"):
            client.connect(lambda *_: self.fail("Old hook must not produce an RPC probe"))
        thread.join(6)
        self.assertEqual(len(self.received), 2)
        self.assertTrue(self.received[0].startswith(b"AUTO|1|"))
        self.assertEqual(self.received[1], b"")

    def test_pinned_certificate_allows_ip_connection(self):
        port, thread = self.start_server()
        client = BridgeClient("127.0.0.1", port, self.settings["token"],
                              cert_sha256=self.settings["cert_sha256"])
        try:
            client.connect()
            self.assertEqual(client.request("STATUS"), {"ready": True})
        finally:
            client.close()
        thread.join(6)
        self.assertFalse(thread.is_alive())
        self.assertFalse(self.errors)
        self.assertEqual(self.received[0], f'AUTH|1|{self.settings["token"]}\n'.encode())

    def test_wrong_fingerprint_rejected_before_token(self):
        port, thread = self.start_server()
        client = BridgeClient("127.0.0.1", port, self.settings["token"], cert_sha256="0" * 64)
        with self.assertRaisesRegex(BridgeError, "fingerprint does not match"):
            client.connect()
        thread.join(6)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.received, [])
        # Windows may report the deliberate TLS disconnect as an aborted socket.
        self.assertTrue(all(isinstance(exc, ConnectionError) for exc in self.errors))

    def test_existing_server_certificate_reused_for_second_pilot(self):
        original = (self.directory / "server.key").read_bytes()
        prepare(self.directory, "192.0.2.1", 44321, "b" * 32)
        second = json.loads((self.directory / f'pilot-{"b" * 32}.local.json').read_text())
        self.assertEqual(second["cert_sha256"], self.settings["cert_sha256"])
        self.assertEqual((self.directory / "server.key").read_bytes(), original)
        self.assertNotEqual(second["token"], self.settings["token"])
        with self.assertRaisesRegex(ValueError, "already exists"):
            prepare(self.directory, "127.0.0.1", 44321, self.ucid)

    def test_invalid_ucid_writes_nothing(self):
        path = self.directory / "invalid"
        with self.assertRaisesRegex(ValueError, "UCID"):
            prepare(path, "127.0.0.1", 44321, 'bad"ucid')
        self.assertFalse(path.exists())

    def test_shared_profile_needs_no_manual_pilot_identity(self):
        with contextlib.redirect_stdout(io.StringIO()):
            prepare(self.directory, "192.0.2.1", 44321)
        shared = json.loads((self.directory / "connection.local.json").read_text())
        self.assertNotIn("token", shared)
        self.assertNotIn("ucid", shared)
        self.assertEqual(shared["cert_sha256"], self.settings["cert_sha256"])

    def test_pending_pairing_shows_dcs_command_without_sending_auth(self):
        port, thread = self.start_server("PAIR_PENDING")
        client = BridgeClient("127.0.0.1", port, self.settings["token"],
                              cert_sha256=self.settings["cert_sha256"], pair_code="e" * 32)
        with self.assertRaisesRegex(BridgeError, "/growler " + "e" * 32):
            client.connect()
        thread.join(6)
        self.assertEqual(self.received, [f'PAIR|1|{self.settings["token"]}|{"e" * 32}\n'.encode()])

    def test_paired_client_authenticates_and_requests_status(self):
        port, thread = self.start_server("PAIR_OK")
        client = BridgeClient("127.0.0.1", port, self.settings["token"],
                              cert_sha256=self.settings["cert_sha256"], pair_code="e" * 32)
        try:
            client.connect()
            self.assertEqual(client.request("STATUS"), {"ready": True})
        finally:
            client.close()
        thread.join(6)
        self.assertFalse(thread.is_alive())
        self.assertFalse(self.errors)


if __name__ == "__main__":
    unittest.main()
