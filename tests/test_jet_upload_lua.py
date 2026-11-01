from pathlib import Path
import json
import unittest
from lupa.lua51 import LuaRuntime


class JetUploadLuaTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime(unpack_returned_tuples=True)
        self.lua.globals().helpersPath=str(Path('dcs/vendor/dcs-dtc/HornetWaypointHelpers.lua').resolve()).replace('\\','/')
        self.lua.execute('''
          now=100; waypoint=50; aircraftId=123; aircraftUnitName='Hornet'; aircraftModel='FA-18C_hornet'; active=true; presses={}; reports={}; closed=0
          heartbeat={token='key',job='job',active=true}
          package.loaded.socket={gettime=function() now=now+.03; return now end,udp=function() return {
            settimeout=function() end,setsockname=function() return true end,
            sendto=function(self,data) reports[#reports+1]=data end,
            receivefrom=function() heartbeat.active=active; return 'heartbeat','127.0.0.1',1 end,
            close=function() closed=closed+1 end} end}
          local original=loadfile
          lfs={writedir=function() return 'unused/' end}
          loadfile=function(path)
            if path:find('HornetWaypointHelpers.lua',1,true) then return original(helpersPath) end
            if path=='Scripts/JSON.lua' then return function() return {
              encode=function(self,v) return v end,decode=function() return heartbeat end} end end
            return original(path)
          end
          function LoGetSelfData() return {Name=aircraftModel,UnitName=aircraftUnitName} end
          function LoGetPlayerPlaneId() return aircraftId end
          function GetDevice(id) return {performClickableAction=function(self,cmd,value)
            presses[#presses+1]={id,cmd,value}
            if id==36 and cmd==3022 and value==1 then waypoint=(waypoint+1)%70 end
          end} end
          function list_indication(id)
            assert(id==3)
            local sep='-----------------------------------------'..string.char(10)
            local n=string.char(10)
            return sep..'SUPT_id:13'..n..'SUPT'..n
              ..sep..'WYPT_Page_Number'..n..tostring(waypoint)..n
              ..sep..'PRECISE_1_box__id:26'..n..n
              ..sep..'_1__id:17'..n..'D'..n
          end
          request={token='key',job='job',points={
            {slot=51,label='SA10',unitId=123,unitName='Hornet',latitude=-12.999999999,longitude=-145.5,elevationFt=123},
            {slot=52,label='SA6',unitId=123,unitName='Hornet',latitude=40.1,longitude=44.2,elevationFt=456}}}
        ''')
        self.lua.globals().runner=self.lua.execute(Path('dcs/Growler_JetUpload.lua').read_text())
        self.lua.execute('task=coroutine.create(function() runner(request) end)')

    def finish(self):
        self.lua.execute('''
          for i=1,20000 do
            if coroutine.status(task)=='dead' then break end
            local ok,err=coroutine.resume(task); assert(ok,err)
          end
          assert(coroutine.status(task)=='dead','Uploader did not terminate')
        ''')

    def test_real_uploader_yields_enters_both_slots_and_releases_all_buttons(self):
        self.finish()
        self.assertEqual(self.lua.eval('waypoint'),52)
        self.assertEqual(self.lua.eval('closed'),2)
        reports=list(self.lua.globals().reports.values())
        self.assertTrue(reports[-1]['done'])
        self.assertIn('not read-back verified',reports[-1]['message'])
        self.assertIn('WPT 51 SA10',reports[-1]['message'])
        self.assertIn('WPT 52 SA6',reports[-1]['message'])
        presses=list(self.lua.globals().presses.values())
        self.assertTrue(presses)
        for down,up in zip(presses[::2],presses[1::2]):
            self.assertEqual((down[1],down[2],down[3]),(up[1],up[2],1))
            self.assertEqual(up[3],0)

    def test_all_eight_reserved_slots_are_entered_in_one_upload(self):
        self.lua.execute('''
          request.points={}
          for slot=51,58 do request.points[#request.points+1]={slot=slot,label='SA10',
            unitId=123,unitName='Hornet',latitude=40.1,longitude=44.2,elevationFt=100} end
        ''')
        self.finish()
        self.assertEqual(self.lua.eval('waypoint'),58)
        message=self.last_message()
        self.assertIn('ENTERED',message)
        for slot in range(51,59): self.assertIn(f'WPT {slot} SA10',message)
        self.assertNotIn('WPT 59',message)

    def test_wrong_aircraft_identity_stops_before_any_cockpit_write(self):
        self.lua.execute("aircraftUnitName='Other Hornet'")
        self.finish()
        self.assertEqual(len(self.lua.globals().presses),0)
        self.assertIn('does not match paired unit',list(self.lua.globals().reports.values())[-1]['message'])

    def begin_transfer(self):
        pass  # The standalone coroutine was created in setUp.

    def complete_transfer(self):
        self.finish()

    def advance_to_first_press(self):
        self.lua.execute('for i=1,100 do coroutine.resume(task); if #presses>0 then break end end')
        self.assertEqual(len(self.lua.globals().presses),1)

    def last_message(self):
        value=list(self.lua.globals().reports.values())[-1]
        return (json.loads(value) if isinstance(value,str) else value)['message']

    def test_mission_id_and_export_runtime_id_may_differ_for_same_unit(self):
        self.lua.execute("aircraftId='16777242'")
        self.begin_transfer(); self.complete_transfer()
        self.assertIn('ENTERED',self.last_message())
        self.assertTrue(len(self.lua.globals().presses))

    def test_multiplayer_export_pilot_name_matches_authenticated_pilot(self):
        self.lua.execute('''
          aircraftModel='EA-18G'; aircraftId=16777242; aircraftUnitName='Pilot Alpha'
          for _,point in ipairs(request.points) do point.playerName='Pilot Alpha' end
        ''')
        self.begin_transfer(); self.complete_transfer()
        self.assertIn('ENTERED',self.last_message())

    def test_other_pilot_name_is_rejected_before_cockpit_entry(self):
        self.lua.execute('''
          aircraftUnitName='Pilot Bravo'
          for _,point in ipairs(request.points) do point.playerName='Pilot Alpha' end
        ''')
        self.begin_transfer(); self.complete_transfer()
        self.assertEqual(len(self.lua.globals().presses),0)
        self.assertIn('does not match paired unit',self.last_message())

    def test_respawn_with_same_pilot_name_still_stops_and_releases_button(self):
        self.lua.execute('''
          aircraftUnitName='Pilot Alpha'
          for _,point in ipairs(request.points) do point.playerName='Pilot Alpha' end
        ''')
        self.begin_transfer(); self.advance_to_first_press()
        self.lua.execute('aircraftId=16777243')
        self.complete_transfer()
        self.assertEqual(len(self.lua.globals().presses),2)
        self.assertEqual(list(self.lua.globals().presses.values())[-1][3],0)
        self.assertIn('Aircraft changed during transfer',self.last_message())

    def test_runtime_id_change_mid_press_stops_and_releases_button(self):
        self.begin_transfer(); self.advance_to_first_press()
        self.lua.execute('aircraftId=124')
        self.complete_transfer()
        presses=list(self.lua.globals().presses.values())
        self.assertEqual(len(presses),2)
        self.assertEqual(presses[-1][3],0)
        self.assertEqual(self.last_message(),'Transfer stopped; check waypoint: Aircraft changed during transfer')

    def test_missing_unit_name_stops_before_write_with_short_status(self):
        self.lua.execute('aircraftUnitName=nil')
        self.begin_transfer(); self.complete_transfer()
        self.assertEqual(len(self.lua.globals().presses),0)
        self.assertEqual(self.last_message(),'Transfer not started: Aircraft unit name unavailable')

    def test_own_export_object_can_supply_missing_selfdata_unit_name(self):
        self.lua.execute("aircraftUnitName=nil; aircraftId=16777242; function LoGetObjectById(id) assert(id==16777242); return {UnitName='Hornet'} end")
        self.begin_transfer(); self.complete_transfer()
        self.assertIn('ENTERED',self.last_message())

    def test_model_change_to_other_allowed_model_stops_mid_press(self):
        self.begin_transfer(); self.advance_to_first_press()
        self.lua.execute("aircraftModel='EA-18G'")
        self.complete_transfer()
        self.assertEqual(len(self.lua.globals().presses),2)
        self.assertIn('Aircraft changed during transfer',self.last_message())

    def test_bullseye_waypoint_cannot_be_written_even_by_direct_upload(self):
        self.lua.execute('request.points[1].slot=58; request.points[2].slot=59')
        self.finish()
        self.assertEqual(len(self.lua.globals().presses),0)
        self.assertIn('reserved for bullseye',list(self.lua.globals().reports.values())[-1]['message'])

    def test_cjs_ea18g_alias_uses_identical_hornet_waypoint_entry(self):
        self.lua.execute("aircraftModel='EA-18G'")
        self.finish()
        self.assertEqual(self.lua.eval('waypoint'),52)
        self.assertIn('WPT 52 SA6',list(self.lua.globals().reports.values())[-1]['message'])

    def test_numeric_string_export_identity_matches_normalized_mission_id(self):
        self.lua.execute("aircraftId='123'")
        self.finish()
        self.assertEqual(self.lua.eval('waypoint'),52)

    def test_unrelated_aircraft_is_rejected_without_cockpit_write(self):
        self.lua.execute("aircraftModel='F-16C_50'")
        self.finish()
        self.assertEqual(len(self.lua.globals().presses),0)

    def test_cancel_mid_press_releases_button_and_does_not_continue(self):
        self.lua.execute('''
          for i=1,100 do coroutine.resume(task); if #presses>0 then break end end
          active=false
        ''')
        self.finish()
        presses=list(self.lua.globals().presses.values())
        self.assertEqual(len(presses),2)
        self.assertEqual(presses[-1][3],0)
        self.assertIn('cancelled',list(self.lua.globals().reports.values())[-1]['message'])
