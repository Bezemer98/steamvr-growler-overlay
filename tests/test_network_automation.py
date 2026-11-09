import json
import threading
import unittest
from unittest.mock import Mock, patch

from overlay.native_panel import NativePanelRelay
from overlay.pilot_match import PilotMatch
from overlay.protocol import BridgeError
from overlay.supervisor import Supervisor
from overlay.windows_process import matches_profile


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.launch = Mock()
        self.port = Mock(return_value=True)
        self.supervisor = Supervisor("client", self.launch, self.port, lambda: self.now)

    def test_pid_reuse_replaces_only_the_owned_child_and_multiple_instances_suspend(self):
        first, second = Mock(), Mock()
        first.poll.return_value = second.poll.return_value = None
        self.launch.side_effect = [first, second]
        self.supervisor.step([(42, "creation-1")])
        self.supervisor.step([(42, "creation-1")])
        self.launch.assert_called_once()
        self.supervisor.step([(42, "creation-2")])
        first.stop.assert_called_once()
        self.supervisor.step([(42, "creation-2"), (43, "creation-3")])
        second.stop.assert_called_once()
        self.assertEqual(self.launch.call_count, 2)

    def test_external_listener_is_left_alone_and_crash_retries_back_off(self):
        child = self.launch.return_value
        child.poll.return_value = 1
        instance = [(42, "created")]
        self.port.return_value = False
        self.supervisor.step(instance)
        self.launch.assert_not_called()
        self.port.return_value = True
        self.now += 5
        self.supervisor.step(instance)
        self.supervisor.step(instance)
        self.launch.assert_called_once()
        self.assertEqual(self.supervisor.retry_at, 107)
        self.now = 107
        self.supervisor.step(instance)
        self.supervisor.step(instance)
        self.assertEqual(self.supervisor.retry_at, 111)

    def test_profile_selector_requires_a_unique_matching_w_switch(self):
        self.assertTrue(matches_profile(["--server"], ""))
        self.assertTrue(matches_profile(["-W", "DCS.test"], "dcs.test"))
        for args in (["-w"], ["-w", "other"], ["-w", "dcs.test", "-w", "dcs.test"]):
            self.assertFalse(matches_profile(args, "dcs.test"))
        self.assertFalse(matches_profile(["-w", "dcs.test"], ""))

    def test_client_accepts_default_launch_and_checks_explicit_profile(self):
        self.assertTrue(matches_profile(["--force_enable_VR"], "DCS.openbeta", allow_default=True))
        self.assertTrue(matches_profile(["-w", "DCS"], "", allow_default=True))
        self.assertFalse(matches_profile(["-w", "DCS"], "DCS.openbeta", allow_default=True))
        self.assertFalse(matches_profile(["-w"], "DCS.openbeta", allow_default=True))


class LocalMatchingTests(unittest.TestCase):
    def setUp(self):
        self.endpoint = "192.0.2.5:10308"
        self.match = PilotMatch(self.endpoint)
        self.worker = Mock()
        self.token = "a"*64
        self.relay = NativePanelRelay(self.worker, self.token, port=0, pilot_match=self.match)
        self.addCleanup(self.relay.close)
        self.address = ("127.0.0.1", 45678)
        self.seq = 0

    def request(self, **fields):
        self.seq += 1
        request = dict(v=1, session="test", id=self.seq, token=self.token, kind="poll",
                       dcs_endpoint=self.endpoint, match_rpc=True)
        request.update(fields)
        raw = self.relay.handle(json.dumps(request).encode(), self.address)
        return json.loads(raw) if raw else None

    def test_authenticated_relay_delivers_probe_and_validates_offer_for_same_session(self):
        self.assertIsNone(self.request(token="wrong"))
        self.request(dcs_endpoint="192.0.2.6:10308")
        with self.assertRaisesRegex(BridgeError, "differs"):
            self.match.current()
        self.request()
        identity = self.match.current()
        tag, secret = "b"*32, "c"*32
        pending = threading.Event()
        completed = threading.Event()
        original_wait = self.match._condition.wait

        def waiting(timeout):
            pending.set()
            return original_wait(timeout)

        def worker():
            self.match.wait_for_offer(identity, tag, secret)
            completed.set()

        with patch.object(self.match._condition, "wait", side_effect=waiting):
            thread = threading.Thread(target=worker, daemon=True)
            thread.start()
            self.assertTrue(pending.wait(2))
            response = self.request()
            self.assertEqual(response["match_id"], tag)
            self.assertNotIn(secret, json.dumps(response))
            self.request(match_id=tag, match_offer="d"*32)
            self.assertFalse(completed.is_set())
            self.request(match_id=tag, match_offer=secret)
            thread.join(2)
            self.assertTrue(completed.is_set())

        self.worker.match_identity = identity
        self.relay.link_changed(True, "Authenticated")
        self.relay.status_received(dict(ready=True, unit="Growler", commandContext="0:1:123",
                                        targetingMode="MANUAL"))
        self.assertFalse(self.request(kind="set", action="power", value="LOW", command_context="0:0:123")["accepted"])
        self.assertTrue(self.request(kind="set", action="power", value="LOW", command_context="0:1:123")["accepted"])
        self.worker.submit.assert_called_once_with("power", "LOW", "0:1:123")
        self.assertFalse(self.request(session="rejoined")["ready"])
        with self.assertRaisesRegex(BridgeError, "session changed"):
            self.match.check(identity)
