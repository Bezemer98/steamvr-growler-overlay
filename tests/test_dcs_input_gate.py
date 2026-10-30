import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from overlay.dcs_input_gate import DcsInputGate


class InputGateTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "input-gate.local.json"
        self.path.write_text(json.dumps({"token": "a" * 64}))
        self.socket = Mock()
        self.incoming = []
        def receive(_):
            if not self.incoming:
                raise BlockingIOError
            return self.incoming.pop(0)
        self.socket.recvfrom.side_effect = receive
        factory = patch("overlay.dcs_input_gate.socket.socket", return_value=self.socket)
        factory.start()
        self.addCleanup(factory.stop)
        self.gate = DcsInputGate(self.path)
        self.addCleanup(self.gate.close)

    def ack(self, sequence, status="CAPTURED", address=("127.0.0.1", 44323)):
        self.incoming.append((f"GROWLER_MOUSE|1|{sequence}|{status}".encode(), address))

    def test_capture_requires_ack_and_expires_without_dcs(self):
        self.assertFalse(self.gate.update(True, now=10))
        self.ack(1)
        self.assertTrue(self.gate.update(True, now=10.02))
        self.assertFalse(self.gate.update(True, now=10.5))

    def test_release_ignores_delayed_capture_ack(self):
        self.gate.update(True, now=10)
        self.ack(1)
        self.assertFalse(self.gate.update(False, now=10.02))
        self.assertTrue(self.socket.sendto.call_args.args[0].endswith(b"|RELEASE"))

    def test_invalid_sources_and_unsent_sequence_are_ignored(self):
        self.gate.update(True, now=10)
        self.ack(1, address=("127.0.0.1", 9999))
        self.ack(900)
        self.assertFalse(self.gate.update(True, now=10.02))

    def test_quick_recapture_requires_a_new_capture_ack(self):
        self.gate.update(True, now=10)
        self.ack(1)
        self.assertTrue(self.gate.update(True, now=10.02))
        self.assertFalse(self.gate.update(False, now=10.03))
        self.assertFalse(self.gate.update(True, now=10.04))
        self.ack(2, "RELEASED")
        self.assertFalse(self.gate.update(True, now=10.05))
        self.ack(3)
        self.assertTrue(self.gate.update(True, now=10.06))

    def test_capture_reply_delayed_across_release_is_ignored(self):
        self.gate.update(True, now=10)
        self.gate.update(False, now=10.01)
        self.gate.update(True, now=10.02)
        self.ack(1)
        self.assertFalse(self.gate.update(True, now=10.03))

    def test_reply_for_an_expired_request_cannot_renew_capture(self):
        self.gate.update(True, now=10)
        self.ack(1)
        self.assertFalse(self.gate.update(True, now=10.5))
        self.ack(2)
        self.assertTrue(self.gate.update(True, now=10.52))

    def test_reply_freshness_is_measured_from_request_time(self):
        self.gate.update(True, now=10)
        self.ack(1)
        self.assertTrue(self.gate.update(True, now=10.3))
        self.assertFalse(self.gate.update(True, now=10.41))

    def test_paused_dcs_does_not_allow_capture(self):
        self.gate.update(True, now=10)
        self.ack(1, "PAUSED")
        self.assertFalse(self.gate.update(True, now=10.02))

    def test_missing_installation_never_captures(self):
        gate = DcsInputGate(self.path.with_name("missing.json"))
        self.assertFalse(gate.update(True))
        self.assertEqual(gate.status, "INSTALL DCS HELPER")

    def test_close_sends_release_and_is_idempotent(self):
        self.gate.close()
        self.gate.close()
        self.assertTrue(self.socket.sendto.call_args.args[0].endswith(b"|RELEASE"))
        self.socket.close.assert_called_once()
