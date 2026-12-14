"""Exercise the real EW RPC handlers and the authenticated loopback adapter."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import time
import unittest

from overlay.session_transport import DcsSessionClient, SessionChannel, TransportError
from overlay.settings import load_settings
from tests.dcs_hook_fixture import DcsHookFixture


class SessionHookTests(unittest.TestCase):
    def setUp(self):
        fixture = DcsHookFixture()
        self.lua = fixture.lua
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

    def test_faster_status_still_rate_limited(self):
        generation=self.negotiate(2,'a'*32)
        for seq,delay in enumerate((0,.05,.05),1):
            self.g.now+=delay
            self.request(2,1,generation,seq,'STATUS','','','')
            self.flush()
            self.assertEqual(len(self.g.calls),2 if seq==3 else 1)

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

    def test_esm_actions_are_validated_and_routed_with_current_slot_context(self):
        generation=self.negotiate(2,'a'*32)
        self.request(2,1,generation,1,'STATUS','','','')
        self.flush()
        status=json.loads(self.g.offers[2][5])
        self.assertEqual(status['esmSettingsTransportVersion'],4)
        context=status['commandContext']
        self.lua.execute('''sandbox.GROWLER_AEA_VR_API.command=function(player,action,value,unit)
          calls[#calls+1]={player=player,action=action,value=value,unit=unit}
          return '{"ok":true}'
        end''')
        operations=[('esm_task','FOCUS'),('esm_plan','CUSTOM'),('esm_focus','NEXT'),('esm_goal','Q3'),
                    ('esm_watch','ADD'),('esm_share','OFF'),('esm_focus1','CURRENT'),('esm_tdoa1','CURRENT'),
                    ('esm_fix','REQUEST'),('esm_sector','SELECTED'),('esm_heading','TRACK'),
                    ('esm_memory','HOLD'),('esm_accept','R7'),('esm_decline','R7'),('esm_reset',''),
                    ('esm_alerts','FOCUSED'),('esm_sound','ON'),('esm_auto_release','OFF'),
                    ('esm_events','8'),('esm_tdoa_finish','R7:HOLD'),('esm_tdoa_auto','R7:ON')]
        for sequence,(action,value) in enumerate(operations,2):
            self.g.now+=.25
            self.request(2,1,generation,sequence,'SET',action,value,context)
            self.flush()
            self.assertTrue(self.g.offers[len(self.g.offers)][4])
            call=self.g.calls[len(self.g.calls)]
            self.assertEqual((call.player,call.unit,call.action,call.value),('Alpha','Growler-123',action,value))
        before=len(self.g.calls)
        for sequence,(action,value) in enumerate([('esm_share','GLOBAL'),('esm_goal','Q5'),
                ('esm_accept','R7);error("injected")'),('esm_memory','DELETE_ALL'),
                ('esm_events','9'),('esm_tdoa_finish','R7:DELETE'),('esm_tdoa_auto','R7:HOLD')],40):
            self.g.now+=.25
            self.request(2,1,generation,sequence,'SET',action,value,context)
            self.flush()
            self.assertFalse(self.g.offers[len(self.g.offers)][4])
        self.assertEqual(len(self.g.calls),before)

    def test_pod_commands_follow_authenticated_slot_and_reject_malformed_values(self):
        generation = self.negotiate(2, 'a' * 32)
        self.request(2, 1, generation, 1, 'STATUS', '', '', '')
        self.flush()
        status = json.loads(self.g.offers[2][5])
        self.assertEqual(status['jammingTransportVersion'], 1)
        context = status['commandContext']
        self.lua.execute('''sandbox.GROWLER_AEA_VR_API.command=function(player,action,value,unit)
          calls[#calls+1]={player=player,action=action,value=value,unit=unit}
          return '{"ok":true}'
        end''')
        for sequence, (action, value) in enumerate([
                ('f10_debug','OFF'), ('pod_mode', 'P3:DECEPTION'), ('pod_role', 'P3:PROTECT'),
                ('pod_band', 'P6:VHF_UHF'), ('pod_power', 'P9:HIGH'),
                ('pod_type', 'P1:ALQ99_HIGH'),('pod_target','P3:2:T13'),('pod_target','P3:2:NONE')], 2):
            self.g.now += .25
            self.request(2, 1, generation, sequence, 'SET', action, value, context)
            self.flush()
            self.assertTrue(self.g.offers[len(self.g.offers)][4])
            call = self.g.calls[len(self.g.calls)]
            self.assertEqual((call.player, call.unit, call.action, call.value),
                             ('Alpha', 'Growler-123', action, value))
        before = len(self.g.calls)
        for sequence, (action, value) in enumerate([
                ('f10_debug','MAYBE'), ('pod_mode', 'P3:BARRAGE;error("bad")'), ('pod_role', 'P3:GUARD'),
                ('pod_band', 'P33:X'), ('pod_power', 'P0:HIGH'),
                ('pod_type', 'P1:ALQ249_MID'), ('pod_unknown', 'P3:LOW'),
                ('pod_target','P3:3:T13'),('pod_target','P3:2:T13;error()')], 10):
            self.g.now += .25
            self.request(2, 1, generation, sequence, 'SET', action, value, context)
            self.flush()
            self.assertFalse(self.g.offers[len(self.g.offers)][4])
        self.assertEqual(len(self.g.calls), before)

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

    def test_session_routes_tactical_queries_and_waypoint_to_current_aircraft(self):
        self.g.sandbox.GROWLER_AEA_VR_API.map = self.lua.eval(
            """function(player, page, filter, range, unit)
                 assert(page==2 and filter=="SAM" and range==40 and unit=="Growler-123")
                 return '{"available":true}'
               end""")
        self.g.sandbox.GROWLER_AEA_VR_API.dlink = self.lua.eval(
            """function(player, scope, unit)
                 assert(scope=="FLIGHT" and unit=="Growler-123")
                 return '{"available":true}'
               end""")
        gen = self.negotiate(2, "a" * 32)
        self.request(2, 1, gen, 1, "STATUS", "", "", "")
        self.flush()
        context = json.loads(self.g.offers[2][5])["commandContext"]
        operations = [("TARGETS", "", "", ""), ("MAP", "PAGE_SAM_R40", "2", ""),
                      ("DLINK", "FLIGHT", "", ""), ("SET", "waypoint", "Site α", context)]
        for sequence, operation in enumerate(operations, 2):
            self.request(2, 1, gen, sequence, *operation)
            self.flush()
            self.assertTrue(self.g.offers[sequence + 1][4])


    def test_radar_target_page_is_validated_and_bound_to_current_slot(self):
        self.g.sandbox.GROWLER_AEA_VR_API.targets=self.lua.eval('''function(player,unit,offset)
          assert(player=='Alpha' and unit=='Growler-123' and offset==7)
          return '{"version":1,"offset":7,"nextOffset":0,"items":[]}'
        end''')
        generation=self.negotiate(2,'a'*32)
        self.request(2,1,generation,1,'TARGETS','PAGE','7','')
        self.flush()
        self.assertTrue(self.g.offers[2][4])
        self.assertEqual(json.loads(self.g.offers[2][5])['offset'],7)
        for sequence,value in enumerate(('0','181','1.5','7); error("injected")'),2):
            self.g.now+=.21
            self.request(2,1,generation,sequence,'TARGETS','PAGE',value,'')
            self.flush()
            self.assertFalse(self.g.offers[len(self.g.offers)][4])
            self.assertEqual(self.g.offers[len(self.g.offers)][5],'Invalid radar target page')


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
            with self.assertRaisesRegex(TransportError, "No current multiplayer session"):
                operation.result(1)

    def test_session_profile_has_no_tls_or_pilot_credentials(self):
        settings = load_settings(Path("config/connection.session.json"))
        self.assertEqual(settings, {"transport": "dcs-session"})
