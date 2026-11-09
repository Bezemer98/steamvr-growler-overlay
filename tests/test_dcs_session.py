"""Exercise the real EW RPC handlers and the authenticated loopback adapter."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import tempfile
import time
import unittest

from overlay.protocol import BridgeError
from overlay.session_transport import DcsSessionClient, SessionChannel
from overlay.settings import load_settings
from overlay.supervisor import server_bridge_enabled
from tests import test_dcs_pairing


class SessionHookTests(unittest.TestCase):
    def setUp(self):
        fixture = test_dcs_pairing.PairingTests()

        def load_hook():
            fixture.lua.execute("""
              io.open=function() return {read=function() return 'dcs-session' end,close=function() end} end
              local oldRequire=require
              require=function(name)
                assert(name~='socket','Session hook must not load LuaSocket')
                return oldRequire(name)
              end
              DCS.getRealTime=function() return now end
              DCS.UNIT_NAME=1
              DCS.getUnitProperty=function(slot) return 'Growler-'..slot end
              rpc.sendEvent=function(to, method, ...)
                assert(method=='GrowlerEWReplyV1')
                offers[#offers+1]={to=to, ...}
              end
              sandbox.GROWLER_AEA_VR_API.slotIdentityVersion=1
            """)
            fixture.lua.execute(Path("dcs/Growler_AEA_Hook.lua").read_text(encoding="utf-8"))

        fixture.load_hook = load_hook
        fixture.setUp()
        self.g = fixture.globals
        self.hello = self.g.rpc.method.GrowlerEWHelloV1
        self.request = self.g.rpc.method.GrowlerEWRequestV1
        self.g.players[2].slot = 123
        self.g.players[3].slot = 124
        self.g.players[3].name = self.g.players[2].name

    def negotiate(self, player, challenge):
        self.hello(player, 1, challenge)
        reply = self.g.offers[len(self.g.offers)]
        self.assertEqual((reply.to, reply[2], reply[3], reply[4]), (player, challenge, 0, True))
        return reply[5]

    def flush(self):
        self.g.deliverEvents()
        self.g.hook.onSimulationFrame()

    def test_isolation_dedup_validation_and_stale_command_context(self):
        gen_a = self.negotiate(2, "a" * 32)
        gen_b = self.negotiate(3, "b" * 32)
        self.request(3, 1, gen_a, 1, "STATUS", "", "", "")
        self.request(2, 1, gen_a, 1, {}, "", "", "")
        self.request(2, 1, gen_a, 1, "SET", "power", "x" * 257, "")
        self.assertEqual(len(self.g.calls), 0)
        self.request(2, 1, gen_a, 1, "STATUS", "", "", "")
        self.request(3, 1, gen_b, 1, "STATUS", "", "", "")
        self.flush()
        self.assertEqual(len(self.g.calls), 2)
        contexts = {reply.to: json.loads(reply[5])["commandContext"]
                    for reply in (self.g.offers[3], self.g.offers[4])}
        context_a, context_b = contexts[2], contexts[3]
        self.assertNotEqual(context_a, context_b)
        self.request(2, 1, gen_a, 2, "SET", "power", "HIGH", context_a)
        self.request(2, 1, gen_a, 2, "SET", "power", "HIGH", context_a)
        self.flush()
        self.request(2, 1, gen_a, 2, "SET", "power", "HIGH", context_a)
        self.assertEqual(len(self.g.calls), 3)
        self.request(2, 1, gen_a, 3, "SET", "power", "LOW", context_a)
        self.assertEqual(self.g.offers[len(self.g.offers)][5], "Rate limited")
        self.g.now += 1
        self.g.players[2].slot = 125
        self.g.hook.onPlayerChangeSlot(2)
        self.request(2, 1, gen_a, 4, "SET", "power", "LOW", context_a)
        self.assertEqual(self.g.offers[len(self.g.offers)][5], "Aircraft context changed")
        self.assertEqual(len(self.g.calls), 3)

    def test_spectator_late_reply_and_recycled_player(self):
        gen = self.negotiate(2, "a" * 32)
        self.g.players[2].side = 0
        self.request(2, 1, gen, 1, "STATUS", "", "", "")
        self.assertFalse(json.loads(self.g.offers[2][5])["ready"])
        self.g.players[2].side = 2
        self.g.now += 1
        self.request(2, 1, gen, 2, "STATUS", "", "", "")
        self.g.hook.onPlayerDisconnect(2)
        self.g.hook.onPlayerConnect(2)
        self.flush()
        self.assertEqual(len(self.g.offers), 2)
        new_gen = self.negotiate(2, "a" * 32)
        self.assertNotEqual(gen, new_gen)
        self.request(2, 1, gen, 3, "STATUS", "", "", "")
        self.assertEqual(len(self.g.calls), 1)
        self.g.hook.onSimulationStop()
        self.request(2, 1, new_gen, 3, "STATUS", "", "", "")
        self.assertEqual(len(self.g.calls), 1)


class SessionChannelTests(unittest.TestCase):
    address = ("127.0.0.1", 54321)

    def observe(self, seq, session="local-a", **fields):
        return self.channel.observe(dict(id=seq, session=session, ew_active=True, ew_supported=True, **fields), self.address)

    def outbound(self, session="local-a"):
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            data = self.channel.outbound({"session": session}, self.address)
            if data:
                return data
            time.sleep(0.005)
        self.fail("No loopback request queued")

    def test_loopback_loss_wrong_ticket_and_session_invalidation(self):
        self.channel = SessionChannel()
        client = DcsSessionClient(self.channel)
        self.observe(1)
        with ThreadPoolExecutor() as pool:
            connecting = pool.submit(client.connect)
            hello = self.outbound()
            self.assertEqual(hello, self.outbound(), "A dropped local poll must not lose the queued request")
            ticket = hello["ticket"]
            self.assertIsNotNone(re.fullmatch("[a-f0-9]{32}", ticket))
            self.observe(2, ew_reply=dict(ticket="bad", ok=True, payload="bad"))
            self.assertFalse(connecting.done())
            generation = "g1-" + ticket
            self.observe(3, ew_reply=dict(ticket=ticket, ok=True, payload=generation))
            connecting.result(1)
            operation = pool.submit(client.request, "STATUS")
            self.assertEqual(self.outbound()["generation"], generation)
            self.observe(1, session="local-b")
            self.assertFalse(self.observe(4), "Delayed prior-generation packets must not revive it")
            with self.assertRaisesRegex(BridgeError, "No current multiplayer session"):
                operation.result(1)

    def test_session_profile_has_no_tls_or_pilot_credentials(self):
        settings = load_settings(Path("config/connection.session.json"))
        self.assertEqual(settings, {"transport": "dcs-session"})
        with tempfile.TemporaryDirectory() as directory:
            hook_dir = Path(directory) / "Scripts" / "Hooks"
            hook_dir.mkdir(parents=True)
            config = {"dcs_profile": directory}
            self.assertTrue(server_bridge_enabled(config))
            (hook_dir / "Growler_EW.transport").write_text("dcs-session")
            self.assertFalse(server_bridge_enabled(config))
