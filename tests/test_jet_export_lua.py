"""Bundled export listener + real uploader + bundled helpers; no DCS-DTC globals."""
import json
from pathlib import Path

from tests import test_jet_upload_lua as upload_tests


class BundledJetExportTests(upload_tests.JetUploadLuaTests):
    def setUp(self):
        super().setUp()
        lua=self.lua
        def to_lua(value):
            if isinstance(value,dict): return lua.table_from({k:to_lua(v) for k,v in value.items()})
            if isinstance(value,list): return lua.table_from([to_lua(v) for v in value])
            return value
        def to_python(value):
            if hasattr(value,'items'):
                items=dict(value.items())
                if items and set(items)==set(range(1,len(items)+1)):
                    return [to_python(items[k]) for k in range(1,len(items)+1)]
                return {k:to_python(v) for k,v in items.items()}
            return value
        lua.globals().encode_json=lambda v:json.dumps(to_python(v))
        lua.globals().decode_json=lambda v:lua.globals().heartbeat if v=='heartbeat' else to_lua(json.loads(v))
        lua.globals().uploadPath=str(Path('dcs/Growler_JetUpload.lua').resolve()).replace('\\','/')
        lua.execute('''
          local original=loadfile
          loadfile=function(path)
            if path=='Scripts/JSON.lua' then return function() return {
              encode=function(self,v) return encode_json(v) end,
              decode=function(self,v) return decode_json(v) end} end end
            if path:find('Growler_JetUpload.lua',1,true) then return original(uploadPath) end
            return original(path)
          end
          io.open=function() return {read=function() return string.rep('a',64) end,close=function() end} end
          heartbeat.token=string.rep('a',64); heartbeat.job=string.rep('b',32)
          inbox={}; starts=0; frames=0; stops=0; boundPort=nil; listenerClosed=false
          logs={}; log={INFO=1,ERROR=2,write=function(_,level,message) logs[#logs+1]=message end}
          LuaExportStart=function() starts=starts+1 end
          LuaExportBeforeNextFrame=function() frames=frames+1 end
          LuaExportStop=function() stops=stops+1 end
          package.loaded.socket.bind=function(ip,port,backlog)
            assert(ip=='127.0.0.1'); boundPort=port
            return {settimeout=function() end,close=function() listenerClosed=true end,
              accept=function()
                if #inbox==0 then return nil end
                local raw=table.remove(inbox,1)
                return {settimeout=function() end,close=function() end,
                  receive=function() return raw end}
              end}
          end
        ''')
        lua.execute(Path('dcs/Growler_JetExport.lua').read_text())
        lua.execute('LuaExportStart()')

    def point(self, **extra):
        result=dict(slot=51,label='SA10',unitId=123,unitName='Hornet',latitude=40.1,longitude=44.2,elevationFt=100)
        player=self.lua.globals().request.points[1].playerName
        if player is not None:
            result['playerName']=player
        result.update(extra)
        return result

    def submit(self, points=None, **extra):
        data=dict(token='a'*64,job='b'*32,points=points if points is not None else [self.point()])
        data.update(extra)
        self.lua.globals().inbox[len(self.lua.globals().inbox)+1]=json.dumps(data)

    def tick(self, count=2000):
        self.lua.execute(f'for i=1,{count} do LuaExportBeforeNextFrame() end')

    def begin_transfer(self):
        self.submit()

    def complete_transfer(self):
        self.tick()

    def advance_to_first_press(self):
        self.lua.execute('for i=1,100 do LuaExportBeforeNextFrame(); if #presses>0 then break end end')
        self.assertEqual(len(self.lua.globals().presses),1)

    # Parent cases use the standalone runner fixture. Here use the complete
    # export path instead, including its real request validator and JSON parser.
    def test_real_uploader_yields_enters_both_slots_and_releases_all_buttons(self):
        self.submit([self.point(),self.point(slot=52,label='SA6')])
        self.tick()
        reports=[json.loads(x) for x in self.lua.globals().reports.values()]
        self.assertTrue(reports[-1]['done'])
        self.assertIn('WPT 52 SA6',reports[-1]['message'])
        self.assertEqual(self.lua.eval('waypoint'),52)
        self.assertEqual(self.lua.eval('boundPort'),44327)
        self.assertIsNone(self.lua.globals().DTC_FA18C_GetCurrentWaypoint)
        self.lua.execute('LuaExportStop()')
        self.assertEqual(self.lua.eval('starts'),1)
        self.assertEqual(self.lua.eval('stops'),1)
        self.assertTrue(self.lua.eval('listenerClosed'))

    def test_all_eight_reserved_slots_are_entered_in_one_upload(self):
        self.submit([self.point(slot=slot) for slot in range(51,59)])
        self.tick(10000)
        self.assertEqual(self.lua.eval('waypoint'),58)
        message=self.last_message()
        self.assertIn('ENTERED',message)
        for slot in range(51,59): self.assertIn(f'WPT {slot} SA10',message)
        self.assertNotIn('WPT 59',message)

    def test_wrong_aircraft_identity_stops_before_any_cockpit_write(self):
        self.lua.execute("aircraftUnitName='Other Hornet'")
        self.submit(); self.tick(50)
        self.assertEqual(len(self.lua.globals().presses),0)
        self.assertIn('does not match paired unit',json.loads(list(self.lua.globals().reports.values())[-1])['message'])

    def identity_records(self):
        prefix='Identity diagnostic v1: '
        return [json.loads(line[len(prefix):]) for line in self.lua.globals().logs.values()
                if line.startswith(prefix)]

    def test_identity_diagnostic_captures_actual_names_and_ids_before_rejection(self):
        self.lua.execute('''
          aircraftModel='EA-18G'; aircraftId=16777242; aircraftUnitName='Pilot "Alpha"'
          function LoGetObjectById(id)
            assert(id==16777242)
            return {UnitName='Hornet',GroupName='Flight 1'}
          end
        ''')
        self.submit(); self.tick()
        self.assertEqual(len(self.lua.globals().presses),0)
        self.assertEqual(self.identity_records(),[dict(
            requestedUnitName='Hornet',requestedMissionId=123,requestedPlayerName=False,exportRuntimeId=16777242,
            exportModel='EA-18G',selfUnitName='Pilot "Alpha"',selfGroupName=False,
            objectUnitName='Hornet',objectGroupName='Flight 1',objectLookup='ok')])
        self.assertIn('does not match paired unit',self.last_message())
        logs='\n'.join(self.lua.globals().logs.values())
        self.assertNotIn('a'*64,logs)
        self.assertNotIn('b'*32,logs)

    def test_identity_diagnostic_is_once_per_transfer_and_handles_absent_object_api(self):
        self.submit(); self.tick()
        records=self.identity_records()
        self.assertEqual(len(records),1)
        self.assertEqual(records[0]['objectLookup'],'API unavailable')
        self.assertIs(records[0]['objectUnitName'],False)
        self.assertIn('ENTERED',self.last_message())

    def test_unavailable_own_object_lookup_does_not_change_existing_name_check(self):
        self.lua.execute("function LoGetObjectById() error('Not available') end")
        self.submit(); self.tick()
        self.assertEqual(self.identity_records()[0]['objectLookup'],'query failed')
        self.assertIn('ENTERED',self.last_message())

    def test_identity_diagnostic_logging_failure_does_not_interrupt_entry(self):
        self.lua.execute("log.write=function() error('Logging unavailable') end")
        self.submit(); self.tick()
        self.assertIn('ENTERED',self.last_message())

    def test_cancel_mid_press_releases_button_and_does_not_continue(self):
        self.submit()
        self.lua.execute('for i=1,100 do LuaExportBeforeNextFrame(); if #presses>0 then break end end; LuaExportStop()')
        presses=list(self.lua.globals().presses.values())
        self.assertEqual(len(presses),2)
        self.assertEqual(presses[-1][3],0)

    def test_invalid_data_cannot_start_a_cockpit_write(self):
        for points,extra in [([],{}),([self.point(slot=50)],{}),([self.point(slot=59)],{}),
                             ([self.point(slot=58),self.point(slot=59)],{}),([self.point(latitude=91)],{}),
                             ([self.point(unitName=None)],{}),([self.point(unitName='')],{}),
                             ([self.point(unitName='x'*257)],{}),
                             ([self.point(playerName=False)],{}),([self.point(playerName='')],{}),
                             ([self.point(playerName='x'*257)],{}),
                             ([self.point(playerName='Pilot Alpha'),self.point(slot=52,playerName='Pilot Bravo')],{}),
                             ([self.point(),self.point(slot=52,unitName='Other Hornet')],{}),
                             ([self.point(),self.point(slot=53)],{}),([self.point(label="os.execute('x')")],{}),
                             ([self.point()],{'token':'wrong'})]:
            self.submit(points,**extra)
            self.tick(2)
        self.lua.globals().inbox[1]="os.execute('unexpected')"
        self.tick(2)
        self.assertEqual(len(self.lua.globals().presses),0)

    def test_old_relay_request_returns_update_message_without_cockpit_write(self):
        old=self.point(); del old['unitName']
        self.submit([old]); self.tick(2)
        self.assertEqual(len(self.lua.globals().presses),0)
        self.assertIn('update client files and restart the relay',self.last_message())

    def test_bullseye_waypoint_cannot_be_written_even_by_direct_upload(self):
        self.submit([self.point(slot=58),self.point(slot=59)])
        self.tick(10)
        self.assertEqual(len(self.lua.globals().presses),0)

    def test_duplicate_upload_id_does_not_repeat_waypoint_entry(self):
        self.submit(); self.tick()
        count=len(self.lua.globals().presses)
        self.submit(); self.tick(10)
        self.assertEqual(len(self.lua.globals().presses),count)

    def test_status_probe_confirms_export_and_startup_is_logged_without_cockpit_writes(self):
        self.submit(kind='status')
        self.tick(2)
        result=json.loads(list(self.lua.globals().reports.values())[-1])
        self.assertEqual(result['probe'],'b'*32)
        self.assertTrue(result['available'])
        self.assertEqual(result['identityMode'],'unit-or-pilot-runtime')
        self.assertEqual(len(self.lua.globals().presses),0)
        logs='\n'.join(self.lua.globals().logs.values())
        self.assertIn('Bundled waypoint export loaded',logs)
        self.assertIn('Waypoint listener ready',logs)
        self.assertNotIn('a'*64,logs)

    def test_cjs_ea18g_alias_uses_identical_hornet_waypoint_entry(self):
        self.lua.execute("aircraftModel='EA-18G'")
        self.submit(); self.tick()
        self.assertEqual(self.lua.eval('waypoint'),51)
        self.assertIn('WPT 51 SA10',json.loads(list(self.lua.globals().reports.values())[-1])['message'])

    def test_numeric_string_export_identity_matches_normalized_mission_id(self):
        self.lua.execute("aircraftId='123'")
        self.submit(); self.tick()
        self.assertEqual(self.lua.eval('waypoint'),51)

    def test_unrelated_aircraft_is_rejected_without_cockpit_write(self):
        self.lua.execute("aircraftModel='F-16C_50'")
        self.submit(); self.tick(50)
        self.assertEqual(len(self.lua.globals().presses),0)
