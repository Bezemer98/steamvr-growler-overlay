"""Exercise the real server hook in Lua with simulated DCS/socket APIs."""
from pathlib import Path
import unittest

from lupa.lua51 import LuaRuntime


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute('''
          now = 100
          messages, calls, incomingClients, events = {}, {}, {}, {}
          players = { [2]={ucid="pilot-a",name="Alpha"}, [3]={ucid="pilot-b",name="Bravo"} }
          logs={}
          log = {ERROR=1, WARNING=2, INFO=3, write=function(tag,level,msg) logs[#logs+1]=msg end}
          lfs = {writedir=function() return "unused/" end}
          dofile = function() error("No manual credentials configured") end
          net = {
            get_player_info=function(id) return players[id] end,
            get_player_list=function() return {2,3} end,
            send_chat_to=function(msg,id) messages[#messages+1]={id=id,msg=msg} end,
            dostring_in=function(zone,code)
              assert(zone=="mission", "wrong Lua environment")
              local fn, err=loadstring(code)
              assert(fn,err)
              setfenv(fn,missionInterface)
              return fn(), true
            end
          }
          -- Separate globals reproduce DCS's interface/DO SCRIPT boundary.
          -- a_do_script deliberately discards every return value, as in the logs.
          sandbox={type=type,pcall=pcall,error=error,string=string,tostring=tostring}
          sandbox.env={info=function(msg) logs[#logs+1]=msg end}
          sandbox.trigger={action={userEvent=function(...)
            -- DCS's native event boundary coerces numeric-looking strings.
            local args={...}
            for i,value in ipairs(args) do
              if type(value)=="string" and tonumber(value) then args[i]=tonumber(value) end
            end
            events[#events+1]=args
          end}}
          sandbox.GROWLER_AEA_VR_API={
            status=function(player)
              calls[#calls+1]='status(' .. string.format('%q',player) .. ')'
              return '{"ready":true}'
            end,
            targets=function(player) return '[]' end,
            command=function(player,action,value)
              calls[#calls+1]='command(' .. string.format('%q',player) .. ')'
              return '{"ok":true}'
            end
          }
          missionInterface={type=type,a_do_script=function(code)
            local fn,err=loadstring(code)
            assert(fn,err)
            setfenv(fn,sandbox)
            fn()
            return ""
          end}
          function deliverEvents()
            while #events>0 do
              local event=table.remove(events,1)
              hook.onGameEvent('user_event',unpack(event))
            end
          end
          DCS = {setUserCallbacks=function(value) hook=value end, isServer=function() return true end}
          net.get_server_id=function() return 1 end
          net.send_rpc_request=function() end
          offers={}
          rpc={method={},sendEvent=function(to,method,id,secret)
            offers[#offers+1]={to=to,method=method,id=id,secret=secret}
          end}
          package.loaded.RPC=rpc
          local listener = {
            listen=function() return true end, settimeout=function() end,
            accept=function() return table.remove(incomingClients,1) end
          }
          package.preload.socket=function() return {
            bind=function() return listener end, gettime=function() return now end
          } end
          function newClient()
            local client={incoming="",out={},closed=false}
            function client:settimeout() end
            function client:send(line) self.out[#self.out+1]=line; return #line end
            function client:receive() local data=self.incoming; self.incoming=""; return nil,"timeout",data end
            function client:close() self.closed=true end
            incomingClients[#incomingClients+1]=client
            return client
          end
          function send(client,line)
            client.incoming=line .. "\\n"
            hook:onSimulationFrame()
            if not delayEvents then deliverEvents(); hook:onSimulationFrame() end
            return client.out[#client.out]
          end
        ''')
        self.load_hook()
        self.globals = self.lua.globals()

    def load_hook(self):
        self.lua.execute(Path("dcs/Growler_AEA_Hook.lua").read_text(encoding="utf-8"))

    def pair(self, player, token, code):
        client = self.globals.newClient()
        self.assertEqual(self.globals.send(client, f"PAIR|1|{token}|{code}"), "PAIR_PENDING|1\n")
        self.assertEqual(self.globals.hook.onPlayerTrySendChat(player, f"/growler {code}", -1), "")
        self.assertEqual(self.globals.send(client, f"AUTH|1|{token}"), "AUTH_OK|1\n")
        return client

    def start_match(self, token, tag, secret):
        client = self.globals.newClient()
        self.assertEqual(self.globals.send(client, f"AUTO|1|{token}|{tag}|{secret}"), "AUTO_PENDING|1\n")
        return client

    def test_automatic_match_isolates_duplicate_names_ucids_and_occupied_aircraft(self):
        self.lua.execute("""
          players[2]={ucid='',name='Same',side=0}
          players[3]={ucid='',name='Same',side=2,slot=123}
          DCS.UNIT_NAME=1
          DCS.getUnitProperty=function(slot) return '[EA-18G] '..slot end
          sandbox.GROWLER_AEA_VR_API.slotIdentityVersion=1
          sandbox.GROWLER_AEA_VR_API.status=function(player,slot)
            calls[#calls+1]=slot
            return '{"ready":true}'
          end
        """)
        first = self.start_match("a"*32, "c"*32, "e"*32)
        second = self.start_match("b"*32, "d"*32, "f"*32)
        probe = self.globals.rpc.method.GrowlerMatchProbeV1
        probe(2, "c"*32)
        probe(3, "d"*32)
        self.assertEqual(self.globals.offers[1].to, 2)
        self.assertEqual(self.globals.offers[2].to, 3)
        self.assertEqual(self.globals.send(first, "AUTO_CONFIRM|1|"+"e"*32), "AUTO_OK|1\n")
        self.assertEqual(self.globals.send(second, "AUTO_CONFIRM|1|"+"f"*32), "AUTO_OK|1\n")
        self.assertIn("Occupy", self.globals.send(first, "REQ|1|STATUS"))
        self.assertIn("commandContext", self.globals.send(second, "REQ|1|STATUS"))
        self.assertEqual(self.globals.calls[1], "[EA-18G] 123")
        self.globals.hook.onPlayerChangeSlot(3)
        self.assertIn("context", self.globals.send(second, "REQ|2|SET|power|HIGH|0:0:123"))
        self.assertIsNone(self.globals.calls[2])
        self.globals.now += 1
        self.assertIn("%22ok%22%3Atrue", self.globals.send(second, "REQ|3|SET|power|HIGH|0:1:123"))
        self.globals.hook.onPlayerDisconnect(3)
        self.assertTrue(second.closed)
        self.assertFalse(first.closed)
        self.assertIsNone(self.globals.messages[1])

    def test_automatic_match_rejects_competing_replayed_and_expired_proofs(self):
        probe = self.globals.rpc.method.GrowlerMatchProbeV1
        first = self.start_match("a"*32, "c"*32, "e"*32)
        probe(2, "malformed")
        probe(1, "c"*32)
        probe(2, "c"*32)
        probe(3, "c"*32)
        self.assertIsNone(self.globals.offers[2])
        self.assertEqual(self.globals.send(first, "AUTO_CONFIRM|1|"+"e"*32), "AUTO_OK|1\n")

        competing = self.start_match("b"*32, "d"*32, "f"*32)
        probe(2, "d"*32)
        self.globals.send(competing, "AUTO_CONFIRM|1|"+"f"*32)
        self.assertTrue(competing.closed)
        self.assertFalse(first.closed)

        replay = self.globals.newClient()
        self.globals.send(replay, "AUTO_CONFIRM|1|"+"e"*32)
        self.assertTrue(replay.closed)
        late = self.start_match("b"*32, "d"*32, "f"*32)
        probe(3, "d"*32)
        self.globals.now += 9
        self.globals.send(late, "AUTO_CONFIRM|1|"+"f"*32)
        self.assertTrue(late.closed)

    def test_player_id_reuse_discards_outstanding_match(self):
        client = self.start_match("a"*32, "c"*32, "e"*32)
        self.globals.rpc.method.GrowlerMatchProbeV1(2, "c"*32)
        self.globals.hook.onPlayerDisconnect(2)
        self.globals.hook.onPlayerConnect(2)
        self.assertTrue(client.closed)
        replacement = self.start_match("a"*32, "d"*32, "f"*32)
        self.globals.rpc.method.GrowlerMatchProbeV1(2, "d"*32)
        self.assertEqual(self.globals.send(replacement, "AUTO_CONFIRM|1|"+"f"*32), "AUTO_OK|1\n")

    def test_confirmed_slot_event_supplies_slot_when_player_info_omits_it(self):
        self.lua.execute("""
          DCS.UNIT_NAME=1
          DCS.getUnitProperty=function(slot,property)
            if slot==9011 and property==DCS.UNIT_NAME then return "[EA-18G] 1-2" end
          end
          sandbox.GROWLER_AEA_VR_API.status=function(player,slot)
            calls[#calls+1]={player=player,slot=slot}
            return '{"ready":true}'
          end
        """)
        client=self.pair(3,'b'*32,'d'*32)
        self.globals.hook.onGameEvent('change_slot',3,'9011',0)
        self.globals.send(client,'REQ|1|STATUS')
        self.assertEqual(self.globals.calls[1].player,'Bravo')
        self.assertEqual(self.globals.calls[1].slot,'[EA-18G] 1-2')
        self.globals.hook.onGameEvent('change_slot',3,'',2)
        self.globals.now+=1
        self.globals.send(client,'REQ|2|STATUS')
        self.assertIsNone(self.globals.calls[2].slot)

    def test_slot_change_callback_uses_only_confirmed_requests(self):
        self.lua.execute("""
          DCS.UNIT_NAME=1
          DCS.getUnitProperty=function(slot)
            if slot==9011 then return "[EA-18G] 1-2" end
          end
          sandbox.GROWLER_AEA_VR_API.status=function(player,slot)
            calls[#calls+1]={player=player,slot=slot}
            return '{"ready":true}'
          end
        """)
        client=self.pair(3,'b'*32,'d'*32)
        self.assertIsNone(self.globals.hook.onPlayerTryChangeSlot(3,2,'9011'))
        self.globals.send(client,'REQ|1|STATUS')
        self.assertIsNone(self.globals.calls[1].slot)
        self.globals.hook.onPlayerChangeSlot(3)
        self.globals.now+=1
        self.globals.send(client,'REQ|2|STATUS')
        self.assertEqual(self.globals.calls[2].slot,'[EA-18G] 1-2')
        self.globals.hook.onPlayerTryChangeSlot(3,0,'')
        self.globals.hook.onPlayerChangeSlot(3)
        self.globals.now+=1
        self.globals.send(client,'REQ|3|STATUS')
        self.assertIsNone(self.globals.calls[3].slot)

    def test_pairing_binds_each_relay_to_its_chat_sender_even_with_duplicate_ucids(self):
        self.lua.execute("players[2].ucid=''; players[3].ucid=''")
        first=self.pair(2,'a'*32,'c'*32)
        second=self.pair(3,'b'*32,'d'*32)
        self.globals.send(first,'REQ|1|STATUS')
        self.globals.send(second,'REQ|1|STATUS')
        self.assertEqual(self.globals.calls[1],'status("Alpha")')
        self.assertEqual(self.globals.calls[2],'status("Bravo")')
        self.globals.hook.onPlayerDisconnect(3)
        self.assertTrue(second.closed)
        self.assertFalse(first.closed)
        replacement=self.globals.newClient()
        self.assertEqual(self.globals.send(replacement,'AUTH|1|'+'b'*32),'ERROR|AUTH\n')

    def test_multiple_pilots_resolve_to_their_own_dcs_sessions(self):
        a = self.pair(2, "a" * 32, "c" * 32)
        b = self.pair(3, "b" * 32, "d" * 32)
        self.globals.send(a, "REQ|1|STATUS")
        self.globals.send(b, "REQ|1|STATUS")
        self.assertIn('status("Alpha")', self.globals.calls[1])
        self.assertIn('status("Bravo")', self.globals.calls[2])

    def test_expired_pairing_and_code_replay_fail(self):
        client = self.globals.newClient()
        self.globals.send(client, f'PAIR|1|{"a" * 32}|{"c" * 32}')
        self.globals.now = 221
        self.globals.hook.onPlayerTrySendChat(2, f'/growler {"c" * 32}', -1)
        self.assertIn("expired", self.globals.messages[1].msg)
        other = self.pair(2, "b" * 32, "d" * 32)
        self.globals.hook.onPlayerTrySendChat(3, f'/growler {"d" * 32}', -1)
        self.assertIn("expired", self.globals.messages[3].msg)
        self.globals.send(other, "REQ|1|STATUS")
        self.assertIn('status("Alpha")', self.globals.calls[1])

    def test_repair_revokes_previous_overlay(self):
        old = self.pair(2, "a" * 32, "c" * 32)
        self.pair(2, "b" * 32, "d" * 32)
        self.assertTrue(old.closed)
        unknown = self.globals.newClient()
        self.assertEqual(self.globals.send(unknown, f'AUTH|1|{"a" * 32}'), "ERROR|AUTH\n")

    def test_unrelated_chat_is_untouched(self):
        self.assertIsNone(self.globals.hook.onPlayerTrySendChat(2, "normal chat", -1))

    def test_mission_result_failure_is_not_forwarded_as_success(self):
        client = self.pair(2, "a" * 32, "c" * 32)
        self.lua.execute('net.dostring_in=function() return "permission denied", false end')
        self.assertIn("|ERROR|Mission%20dispatch%20unavailable", self.globals.send(client, "REQ|1|STATUS"))

    def test_empty_wrapper_return_still_delivers_mission_json(self):
        self.assertIsNone(self.globals.missionInterface.GROWLER_AEA_VR_API)
        client = self.pair(2, "a" * 32, "c" * 32)
        self.assertIn("RES|1|OK|%7B%22tacticalIntervalMs%22%3A500%2C%22ready%22%3Atrue%7D", self.globals.send(client, "REQ|1|STATUS"))

    def test_delayed_out_of_order_events_go_to_correct_clients(self):
        a = self.pair(2, "a" * 32, "c" * 32)
        b = self.pair(3, "b" * 32, "d" * 32)
        self.globals.delayEvents = True
        self.globals.send(a, "REQ|1|STATUS")
        self.globals.send(b, "REQ|1|TARGETS")
        self.assertEqual(a.out[len(a.out)], "AUTH_OK|1\n")
        self.lua.execute('events[1],events[2]=events[2],events[1]; deliverEvents(); hook:onSimulationFrame()')
        self.assertIn("RES|1|OK|%7B", a.out[len(a.out)])
        self.assertEqual(b.out[len(b.out)], "RES|1|OK|%5B%5D\n")

    def test_missing_reply_times_out_and_late_event_is_ignored(self):
        client = self.pair(2, "a" * 32, "c" * 32)
        self.globals.delayEvents = True
        self.globals.send(client, "REQ|1|STATUS")
        self.globals.now = 104
        self.lua.execute('hook:onSimulationFrame()')
        self.assertIn("RES|1|ERROR|Mission%20reply%20timed%20out", client.out[len(client.out)])
        count = len(client.out)
        self.lua.execute('deliverEvents(); hook:onSimulationFrame()')
        self.assertEqual(len(client.out), count)
        self.globals.delayEvents = False
        self.assertIn("RES|2|OK|", self.globals.send(client, "REQ|2|STATUS"))

    def test_missing_api_and_oversized_results_return_bounded_errors(self):
        client = self.pair(2, "a" * 32, "c" * 32)
        self.globals.sandbox.GROWLER_AEA_VR_API = None
        self.assertIn("|ERROR|Mission%20API%20unavailable", self.globals.send(client, "REQ|1|STATUS"))
        self.lua.execute('sandbox.GROWLER_AEA_VR_API={status=function() return "["..string.rep("x",5000).."]" end}; now=102')
        self.assertIn("|ERROR|Mission%20API%20response%20too%20large", self.globals.send(client, "REQ|2|STATUS"))

    def test_missing_executor_or_event_api_does_not_apply_commands(self):
        client = self.pair(2, "a" * 32, "c" * 32)
        self.globals.sandbox.trigger.action.userEvent = None
        self.globals.send(client, "REQ|1|SET|xmit|ON")
        self.assertEqual(len(self.globals.calls), 0)
        self.globals.now = 104
        self.lua.execute('hook:onSimulationFrame()')
        self.assertIn("|ERROR|Mission%20reply%20timed%20out", client.out[len(client.out)])
        self.globals.missionInterface.a_do_script = None
        self.assertIn("|ERROR|Mission%20dispatch%20unavailable", self.globals.send(client, "REQ|2|SET|xmit|ON"))
        self.assertEqual(len(self.globals.calls), 0)

    def test_malformed_or_unrelated_events_cannot_complete_request(self):
        client = self.pair(2, "a" * 32, "c" * 32)
        self.globals.delayEvents = True
        self.globals.send(client, "REQ|1|STATUS")
        self.lua.execute('''
          hook.onGameEvent('user_event','other','vr-1',true,'{}')
          hook.onGameEvent('user_event','GrowlerAEA.VR.reply.v1','vr-999',true,'{}')
          hook.onGameEvent('user_event','GrowlerAEA.VR.reply.v1','vr-1','true','{}')
          hook.onGameEvent('user_event','GrowlerAEA.VR.reply.v1','vr-1',true,'bad')
          hook.onGameEvent('user_event','GrowlerAEA.VR.reply.v1','vr-1',true,string.rep('x',5000))
          hook:onSimulationFrame()
        ''')
        self.assertEqual(client.out[len(client.out)], "AUTH_OK|1\n")
        self.lua.execute('deliverEvents(); hook:onSimulationFrame()')
        self.assertIn("RES|1|OK|", client.out[len(client.out)])

    def test_disconnect_discards_pending_reply(self):
        old = self.pair(2, "a" * 32, "c" * 32)
        self.globals.delayEvents = True
        self.globals.send(old, "REQ|1|STATUS")
        self.pair(2, "b" * 32, "d" * 32)
        self.assertTrue(old.closed)
        self.lua.execute('deliverEvents(); hook:onSimulationFrame()')
        self.assertEqual(old.out[len(old.out)], "AUTH_OK|1\n")

    def test_mission_stop_cancels_pending_request(self):
        client = self.pair(2, "a" * 32, "c" * 32)
        self.globals.delayEvents = True
        self.globals.send(client, "REQ|1|STATUS")
        self.lua.execute('hook.onSimulationStop(); deliverEvents(); hook:onSimulationFrame()')
        self.assertIn("RES|1|ERROR|Mission%20stopped", client.out[len(client.out)])

    def test_quoted_pilot_name_is_data_and_command_executes_once(self):
        name = 'Alpha"\\n; error("injected") --'
        self.globals.players[2].name = name
        client = self.pair(2, "a" * 32, "c" * 32)
        self.assertIn("RES|1|OK|", self.globals.send(client, "REQ|1|SET|xmit|ON"))
        self.assertEqual(len(self.globals.calls), 1)

    def test_synchronous_event_and_duplicate_reply(self):
        client = self.pair(2, "a" * 32, "c" * 32)
        self.lua.execute('''sandbox.trigger.action.userEvent=function(...)
          hook.onGameEvent('user_event',...)
          hook.onGameEvent('user_event',...)
        end''')
        before = len(client.out)
        self.assertIn("RES|1|OK|", self.globals.send(client, "REQ|1|STATUS"))
        self.assertEqual(len(client.out), before + 1)

    def test_startup_probe_verifies_mission_roundtrip_without_pilot(self):
        self.lua.execute('hook.onSimulationStart(); now=113; hook:onSimulationFrame(); deliverEvents(); hook:onSimulationFrame()')
        logs = [self.globals.logs[i] for i in range(1, len(self.globals.logs) + 1)]
        self.assertIn("Mission sandbox/API round trip verified", logs)

    def test_startup_diagnostics_identify_missing_user_event(self):
        self.lua.execute('sandbox.trigger.action.userEvent=nil; hook.onSimulationStart(); now=113; hook:onSimulationFrame()')
        logs = "\n".join(self.globals.logs[i] for i in range(1, len(self.globals.logs) + 1))
        self.assertIn("sandbox entered; trigger=table action=table userEvent=nil api=table status=function", logs)
        self.assertIn("userEvent unavailable; response cannot be emitted", logs)
        self.assertNotIn("fixed scalar userEvent call succeeded", logs)

    def test_native_numeric_string_coercion_preserves_prefixed_request_id(self):
        self.lua.execute('sandbox.trigger.action.userEvent("test","1"); numericProbe=events[1][2]; events={}')
        self.assertEqual(self.globals.numericProbe, 1)
        client = self.pair(2, "a" * 32, "c" * 32)
        self.globals.delayEvents = True
        self.globals.send(client, "REQ|1|STATUS")
        self.assertEqual(self.globals.events[1][2], "vr-1")
        self.lua.execute('deliverEvents(); hook:onSimulationFrame()')
        self.assertIn("RES|1|OK|", client.out[len(client.out)])

    def test_startup_diagnostics_distinguish_failed_event_call(self):
        self.lua.execute('''
          sandbox.trigger.action.userEvent=function() error('native failure') end
          hook.onSimulationStart(); now=113; hook:onSimulationFrame()
        ''')
        logs = "\n".join(self.globals.logs[i] for i in range(1, len(self.globals.logs) + 1))
        self.assertIn("fixed scalar userEvent call succeeded=false", logs)
        self.assertIn("API invocation ok=true", logs)
        self.assertIn("correlated userEvent call succeeded=false", logs)

    def test_startup_diagnostics_distinguish_success_without_delivery(self):
        self.lua.execute('''
          sandbox.trigger.action.userEvent=function() end
          hook.onSimulationStart(); now=113; hook:onSimulationFrame(); now=117; hook:onSimulationFrame()
        ''')
        logs = "\n".join(self.globals.logs[i] for i in range(1, len(self.globals.logs) + 1))
        self.assertIn("fixed scalar userEvent call succeeded=true", logs)
        self.assertIn("correlated userEvent call succeeded=true", logs)
        self.assertIn("Mission reply timed out", logs)
        self.assertNotIn("fixed scalar user event received by hook", logs)

    def test_startup_diagnostics_confirm_event_arrival_without_logging_payload(self):
        self.lua.execute('hook.onSimulationStart(); now=113; hook:onSimulationFrame(); deliverEvents(); hook:onSimulationFrame()')
        logs = "\n".join(self.globals.logs[i] for i in range(1, len(self.globals.logs) + 1))
        self.assertIn("fixed scalar user event received by hook", logs)
        self.assertIn("argumentTypes=string,string,string,boolean,string", logs)
        self.assertIn("replyTagMatches=true", logs)
        self.assertNotIn('{"ready":true}', logs)

    def test_adapter_follows_occupied_eligible_unit(self):
        source = Path("dcs/Growler_AEA_Script.lua").read_text(encoding="utf-8")
        finder = source[source.index("local function vrFindPlayer"):source.index("local function vrResult")]
        self.lua.execute('''
          NAME_PREFIX="[EA-18G]"
          AEA={jammers={ ["[EA-18G] One"]={id=1}, ["[EA-18G] Two"]={id=2}, ["Other"]={id=3} }}
          occupants={ ["[EA-18G] One"]="Alpha", ["[EA-18G] Two"]="Bravo", Other="Charlie" }
          Unit={getByName=function(unit) return {getPlayerName=function() return occupants[unit] end} end}
          safeExists=function(unit) return unit~=nil end
        ''' + finder + '\nfindPlayer=vrFindPlayer')
        self.assertEqual(self.globals.findPlayer("Alpha")[1].id, 1)
        self.assertEqual(self.globals.findPlayer("Bravo")[1].id, 2)
        self.assertIsNone(self.globals.findPlayer("Charlie"))
        self.globals.occupants["[EA-18G] One"] = None
        self.globals.occupants["[EA-18G] Two"] = "Alpha"
        self.assertEqual(self.globals.findPlayer("Alpha")[1].id, 2)
        self.assertIsNone(self.globals.findPlayer("Bravo"))

    def test_adapter_resolves_authenticated_slot_before_periodic_registration(self):
        source = Path("dcs/Growler_AEA_Script.lua").read_text(encoding="utf-8")
        finder = source[source.index("local function vrFindPlayer"):source.index("local function vrResult")]
        self.lua.execute("""
          NAME_PREFIX="[EA-18G]"
          AEA={jammers={}}
          local aircraft={getPlayerName=function() return "Player" end}
          Unit={getByName=function(name) if name=="[EA-18G] 1-2" then return aircraft end end}
          safeExists=function(unit) return unit~=nil end
          ensureJammerState=function(unit) return {loadoutAuto=false} end
        """ + finder + "\nfindPlayer=vrFindPlayer")
        self.assertIsNone(self.globals.findPlayer("Player"))
        self.assertFalse(self.globals.findPlayer("Player", "[EA-18G] 1-2")[1].loadoutAuto)
        self.assertIsNone(self.globals.findPlayer("Different pilot", "[EA-18G] 1-2")[0])
        self.assertIsNone(self.globals.findPlayer("Player", "Su-25T")[0])

    def test_map_request_uses_authenticated_pilot_and_its_own_rate_limit(self):
        self.lua.execute('''sandbox.GROWLER_AEA_VR_API.map=function(player)
          calls[#calls+1]='map('..player..')'; return '{"available":true}' end''')
        client=self.pair(2,'a'*32,'c'*32)
        self.assertIn('RES|1|OK|',self.globals.send(client,'REQ|1|MAP'))
        self.assertEqual(self.globals.calls[len(self.globals.calls)],'map(Alpha)')
        self.lua.execute('now=now+.2')
        self.assertIn('Rate%20limited',self.globals.send(client,'REQ|2|MAP'))
        self.assertIn('RES|3|OK|',self.globals.send(client,'REQ|3|STATUS'))

    def test_dlink_is_bound_to_authenticated_pilot_and_validated_separately(self):
        self.lua.execute("""sandbox.GROWLER_AEA_VR_API.dlink=function(player,scope)
          calls[#calls+1]=player..':'..scope; return '{"available":true}' end""")
        client=self.pair(2,'a'*32,'c'*32)
        self.assertIn('RES|1|OK|',self.globals.send(client,'REQ|1|MAP'))
        self.assertIn('RES|2|OK|',self.globals.send(client,'REQ|2|DLINK|FLIGHT|'))
        self.assertEqual(self.globals.calls[len(self.globals.calls)],'Alpha:FLIGHT')
        self.assertIn('Rate%20limited',self.globals.send(client,'REQ|3|DLINK|GLOBAL|'))
        self.lua.execute('now=now+1.1')
        self.assertIn('Invalid%20datalink%20scope',self.globals.send(client,'REQ|4|DLINK|GLOBAL|Bravo'))

    def test_missing_map_api_does_not_break_existing_controls(self):
        client=self.pair(2,'a'*32,'c'*32)
        reply=self.globals.send(client,'REQ|1|MAP')
        self.assertIn('RES|1|OK|',reply)
        self.assertIn('unsupported',reply)
        self.assertFalse(client.closed)
        self.assertIn('RES|2|OK|',self.globals.send(client,'REQ|2|STATUS'))

    def test_coordinate_page_is_numeric_and_scoped_to_authenticated_player(self):
        self.lua.execute("sandbox.GROWLER_AEA_VR_API.map=function(player,page) calls[#calls+1]=player..':'..tostring(page); return '{}' end")
        client=self.pair(2,'a'*32,'c'*32)
        self.assertIn('RES|1|OK|',self.globals.send(client,'REQ|1|MAP|PAGE|2'))
        self.assertEqual(self.globals.calls[len(self.globals.calls)],'Alpha:2')
        self.lua.execute('now=now+1.1')
        self.assertIn('Invalid%20coordinate%20page',self.globals.send(client,'REQ|2|MAP|PAGE|1.5'))

    def test_filtered_page_is_bound_to_pilot_and_enum_is_validated(self):
        self.lua.execute("sandbox.GROWLER_AEA_VR_API.map=function(player,page,filter) calls[#calls+1]=player..':'..tostring(page)..':'..filter; return '{}' end")
        client=self.pair(2,'a'*32,'c'*32)
        self.assertIn('RES|1|OK|',self.globals.send(client,'REQ|1|MAP|PAGE_EWR|2'))
        self.assertEqual(self.globals.calls[len(self.globals.calls)],'Alpha:2:EWR')
        self.lua.execute('now=now+1.1')
        self.assertIn('Invalid%20coordinate%20page',self.globals.send(client,'REQ|2|MAP|PAGE_INVALID|1'))

    def test_range_page_accepts_only_20_nm_steps(self):
        self.lua.execute("sandbox.GROWLER_AEA_VR_API.map=function(player,page,filter,limit) calls[#calls+1]=player..':'..page..':'..filter..':'..limit; return '{}' end")
        client=self.pair(2,'a'*32,'c'*32)
        self.assertIn('RES|1|OK|',self.globals.send(client,'REQ|1|MAP|PAGE_SAM_R40|2'))
        self.assertEqual(self.globals.calls[len(self.globals.calls)],'Alpha:2:SAM:40')
        self.lua.execute('now=now+1.1')
        self.assertIn('Invalid%20coordinate%20page',self.globals.send(client,'REQ|2|MAP|PAGE_R120|1'))
