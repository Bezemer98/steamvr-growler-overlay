"""Opt-in AI receiver stays passive and never becomes an authenticated pilot."""
import importlib.util
import json
import math
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from lupa.lua51 import LuaRuntime
import test_radar_jamming as fixture

spec=importlib.util.spec_from_file_location('solo_builder',Path('scripts/build-solo-tdoa-mission.py'))
builder=importlib.util.module_from_spec(spec); spec.loader.exec_module(builder)


class SoloReceiverTests(unittest.TestCase):
    def setUp(self):
        test=fixture.RadarJammingTests(); test.setUp()
        self.lua=test.lua; self.api=self.lua.globals().GROWLER_AEA_VR_API
        self.lua.execute('''wing.pilot=nil; state.xmit=false; jet.z=-20000; wing.z=20000
          GROWLER_ESM_TEST={version=1,enabled=true,busy=false,unitName=wing.name,ownerName=jet.name}
          sampleTracks(100)''')
    def command(self,action,value):
        result=json.loads(self.api.command('Alpha',action,value))
        self.assertTrue(result['ok'],result)
    def step(self,t):
        self.lua.execute(f'jet.x={t*220}; wing.x={t*220}; sampleTracks({100+t})')
    def test_ai_auto_accepts_two_slots_and_produces_timing_with_one_human(self):
        for index,name in enumerate(['Flap Lid','Clam Shell'],1):
            track=self.lua.eval('state.esm.tracks['+json.dumps(name)+'].id')
            self.command('esm_tdoa'+str(index),track)
        for t in range(2,35,2): self.step(t)
        self.assertIsNone(self.lua.eval('wing:getPlayerName()'))
        self.assertFalse(self.lua.eval('peer.xmit'))
        self.assertEqual(self.lua.eval('peer.esm.jobs[1].kind'),'PARTNER')
        self.assertEqual(self.lua.eval('peer.esm.jobs[2].kind'),'PARTNER')
        contacts=json.loads(self.api.map('Alpha'))['contacts']
        for name in ['Flap Lid','Clam Shell']:
            track=next(c['track'] for c in contacts if c['name']==name)
            self.assertTrue(track['tdoa']); self.assertEqual(track['contributors'],2)
        self.assertEqual(len(self.lua.globals().calls),0)
        reply=json.loads(self.api.command('SIMULATED ESM RECEIVER','xmit','ON','[EA-18G]1-2'))
        self.assertFalse(reply['ok'])
    def test_busy_disable_and_owner_disconnect_cleanup(self):
        self.lua.execute('GROWLER_ESM_TEST.busy=true')
        self.command('esm_tdoa1',self.lua.eval('state.esm.tracks["Flap Lid"].id'))
        self.step(2)
        self.assertEqual(self.lua.eval('peer.esm.jobs[1].kind'),'BUSY')
        self.assertIn('2 / 2',self.lua.globals().GROWLER_ESM_TEST.status())
        self.lua.execute('GROWLER_ESM_TEST.busy=false'); self.step(4)
        self.assertEqual(self.lua.eval('peer.esm.jobs[1].kind'),'PARTNER')
        self.lua.execute('GROWLER_ESM_TEST.enabled=false'); self.step(12)
        self.assertIsNone(self.lua.eval('peer.esm'))
        self.assertEqual(json.loads(self.api.status('Alpha'))['esm']['available'],0)
        self.lua.execute('GROWLER_ESM_TEST.enabled=true'); self.step(14)
        self.assertIsNotNone(self.lua.eval('peer.esm'))
        self.lua.execute('jet.pilot=nil'); self.step(16)
        self.assertIsNone(self.lua.eval('peer.esm'))
    def test_reverse_request_shows_shared_by_on_human_slot(self):
        track=self.lua.eval('state.esm.tracks["Flap Lid"].id')
        self.command('esm_focus',track)
        self.lua.execute('GROWLER_ESM_TEST.requestSelected=true')
        self.step(2)
        report=json.loads(self.api.status('Alpha'))['esm']
        self.assertEqual(report['tdoaUsed'],1)
        self.assertEqual(report['tdoaSlots'][0]['kind'],'PARTNER')
        self.assertEqual(report['tdoaSlots'][0]['sharedBy'],'Springfield14 (SIM)')
        self.assertFalse(self.lua.eval('peer.xmit'))

    def test_feature_is_absent_without_explicit_test_configuration(self):
        self.lua.execute('GROWLER_ESM_TEST=nil'); self.step(2)
        self.assertIsNone(self.lua.eval('peer.esm'))

    def test_test_configuration_and_applied_slot_state_are_visible_to_owner(self):
        def report(): return json.loads(self.api.status('Alpha'))['esm']['testReceiver']
        self.assertTrue(report()['enabled']); self.assertTrue(report()['live'])
        self.lua.execute("GROWLER_ESM_TEST.busy=true; GROWLER_ESM_TEST.lastAction='Partner slots BUSY (2 of 2)'")
        self.assertTrue(report()['pending'])
        self.step(2)
        self.assertTrue(report()['busy']); self.assertFalse(report()['pending']); self.assertEqual(report()['used'],2)
        self.lua.execute('GROWLER_ESM_TEST.enabled=false'); self.step(4)
        self.assertFalse(report()['enabled']); self.assertFalse(report()['live']); self.assertEqual(report()['used'],0)
        self.lua.execute('GROWLER_ESM_TEST.enabled=true; GROWLER_ESM_TEST.busy=false'); self.step(6)
        self.assertTrue(report()['live']); self.assertFalse(report()['busy'])
        self.assertLessEqual(len(self.api.status('Alpha').encode()),3800)
        self.lua.execute('GROWLER_ESM_TEST=nil')
        self.assertNotIn('testReceiver',json.loads(self.api.status('Alpha'))['esm'])

    def test_disabled_reverse_request_reports_reason_in_ew_status(self):
        self.lua.execute("GROWLER_ESM_TEST.enabled=false; GROWLER_ESM_TEST.requestSelected=true")
        self.step(2)
        report=json.loads(self.api.status('Alpha'))['esm']['testReceiver']
        self.assertEqual(report['lastResult'],'Partner is disabled')

    def test_real_f10_helper_actions_reach_ew_status(self):
        self.lua.execute("trigger.action.outTextForGroup=function() end; timer.scheduleFunction=function(fn) testControls=fn end")
        self.lua.execute(Path('dcs/Growler_ESM_Test.lua').read_text())
        self.lua.execute('testControls(nil,100)')
        for at,label,enabled,busy in [(2,'Partner DISABLED',False,False),(4,'Partner ENABLED',True,False),
                                     (6,'Partner slots BUSY (2 of 2)',True,True),(8,'Partner slots FREE',True,False)]:
            self.lua.globals().menus[label]()
            self.step(at)
            state=json.loads(self.api.status('Alpha'))['esm']['testReceiver']
            self.assertEqual((state['enabled'],state['busy']),(enabled,busy))
            self.assertEqual(state['lastAction'],label)
            self.assertFalse(state['pending'])


class SoloMissionTests(unittest.TestCase):
    def test_existing_wingman_preserves_routes_and_rejects_second_client(self):
        source=Path('missions/Marianas Growler HSD Test.miz')
        lua=LuaRuntime()
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp, ZipFile(source) as original:
            template=Path(temp)/'carrier.miz'
            output=Path(temp)/'ai.miz'
            lua.execute(original.read('mission'))
            mission=builder.base.read_table(lua.globals().mission)
            with self.assertRaises(ValueError):
                builder.existing_pair(mission)
            mission['theatre']='Syria'
            for country in mission['coalition']['blue']['country'].values():
                for group in country.get('plane',{}).get('group',{}).values():
                    for unit in group['units'].values():
                        if unit['name']=='[EA-18G]1-2': unit['skill']='High'
                        if unit['name']=='[EA-18G]1-1': unit['skill']='Player'
            with ZipFile(template,'x') as fixture:
                for name in original.namelist():
                    fixture.writestr(name,'mission = '+builder.base.as_lua(mission)
                                     if name=='mission' else original.read(name))
            config=builder.build(template,output,existing_wingman=True)
            self.assertEqual(config['unitName'],'[EA-18G]1-2')
            with ZipFile(output) as archive:
                lua.execute(archive.read('mission'))
                result=builder.base.read_table(lua.globals().mission)
                self.assertEqual(result['coalition'],mission['coalition'])
                self.assertEqual(result['start_time'],mission['start_time'])
                self.assertEqual(result['trigrules'][1]['actions'][1]['file'],'ResKey_GrowlerSoloESMTest')
                self.assertIn(b'[EA-18G]1-2',archive.read('l10n/DEFAULT/Growler_ESM_Test.lua'))

    def test_generated_archive_geometry_resources_and_adapter(self):
        template=Path('missions/Marianas Growler HSD Test.miz')
        original=template.read_bytes()
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            output=Path(temp)/'solo.miz'
            config=builder.build(template,output)
            self.assertEqual(template.read_bytes(),original)
            with ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.read('l10n/DEFAULT/Growler_AEA_Script.lua'),Path('dcs/Growler_AEA_Script.lua').read_bytes())
                lua=LuaRuntime(); lua.execute(archive.read('mission').decode())
                mission=builder.base.read_table(lua.globals().mission)
                units={}
                for country in mission['coalition']['blue']['country'].values():
                    for group in country.get('plane',{}).get('group',{}).values():
                        for unit in group['units'].values(): units[unit['name']]=unit
                owner,peer=units[config['ownerName']],units[config['unitName']]
                self.assertEqual((owner['skill'],peer['skill']),('Client','High'))
                self.assertAlmostEqual(math.hypot(peer['x']-owner['x'],peer['y']-owner['y']),40000)
                self.assertEqual(owner['alt'],peer['alt'])
                self.assertEqual(peer['type'],'F-16C_50')
                action=mission['trig']['actions'][1]
                self.assertLess(action.index('ResKey_GrowlerSoloESMTest'),action.index('ResKey_Action_10'))
                lua.execute(archive.read('l10n/DEFAULT/mapResource').decode())
                self.assertEqual(lua.globals().mapResource['ResKey_GrowlerSoloESMTest'],'Growler_ESM_Test.lua')
                helper=archive.read('l10n/DEFAULT/Growler_ESM_Test.lua').decode()
                self.assertIn('GROWLER_ESM_TEST =',helper)
            with self.assertRaises(ValueError): builder.build(template,output)


if __name__=='__main__': unittest.main()
