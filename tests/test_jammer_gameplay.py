"""Run heat and CJS payload detection in the mission's Lua 5.1 code."""
from pathlib import Path
import unittest
from lupa.lua51 import LuaRuntime


class JammerGameplayTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        source = Path('dcs/Growler_AEA_Script.lua').read_text(encoding='utf-8')
        self.lua.execute('''
          EA_TICK_SEC=1; DEFAULTS={loadout='2xALQ99'}
          function clamp(v,a,b) return math.max(a,math.min(b,v)) end
          function msgToUnit() end
          function computeAllocation(st) end
          jet={getName=function() return 'Jet' end,getTypeName=function() return 'EA-18G' end}
          env={mission={coalition={blue={country={{plane={group={{units={
            {name='Jet',payload={pylons={}}}
          }}}}}}}}}}
          pylons=env.mission.coalition.blue.country[1].plane.group[1].units[1].payload.pylons
        ''')
        self.lua.execute(source[source.index('local function updateHeat('):
                                source.index('local function ensureJammerState(')] +
                         '\nheat=updateHeat; detect=detectJammerLoadout; refresh=refreshJammerLoadout')

    def test_sustained_low_and_medium_stop_at_caps(self):
        for power, cap in [('LOW', 60), ('NORM', 85)]:
            state = self.lua.table_from(dict(heat=cap-.01, xmit=True, power=power, loadout='1xALQ99'))
            for tick in range(100):
                self.lua.globals().heat(tick, None, state)
            self.assertEqual(state['heat'], cap)
            self.assertTrue(state['xmit'])
            self.assertEqual(state['power'], power)

    def test_high_keeps_climbing_through_90_then_overheats(self):
        state = self.lua.table_from(dict(heat=89.99, xmit=True, power='HIGH', loadout='1xALQ99'))
        self.lua.globals().heat(0, None, state)
        self.assertGreater(state['heat'], 90)
        self.assertEqual(state['power'], 'HIGH')
        for tick in range(1, 50):
            self.lua.globals().heat(tick, None, state)
            if not state['xmit']:
                break
        self.assertFalse(state['xmit'])
        self.assertEqual(state['heat'], 100)
        self.assertEqual(state['lockoutUntil'], tick+120)

    def test_lower_power_cools_excess_heat_gradually(self):
        state = self.lua.table_from(dict(heat=95, xmit=True, power='LOW', loadout='2xALQ99'))
        self.lua.globals().heat(0, None, state)
        self.assertAlmostEqual(state['heat'], 94.7)

    def payload(self, n99, n249):
        self.lua.execute('for k in pairs(pylons) do pylons[k]=nil end')
        ids = (['{SUPERHORNET_PYLON_03_MB_ALQ_99_HI_BAND}',
                '{SUPERHORNET_PYLON_09_MB_ALQ_99_HI_BAND}',
                '{SUPERHORNET_PYLON_06_CN_ANALQ_99_LO_BAND}'] * 2)[:n99]
        ids += (['{SUPERHORNET_PYLON_03_MB_ALQ_249_MID_BAND}',
                 '{SUPERHORNET_PYLON_09_MB_ALQ_249_MID_BAND}'] * 2)[:n249]
        for index, clsid in enumerate(ids, 1):
            self.lua.globals().pylons[index] = self.lua.table_from({'CLSID': clsid})

    def test_all_five_supported_combinations(self):
        for n99, n249, expected in [(1,0,'1xALQ99'), (2,0,'2xALQ99'), (3,0,'3xALQ99'),
                                    (0,2,'2xALQ249'), (1,2,'2xALQ249_1xALQ99')]:
            self.payload(n99, n249)
            state = self.lua.table()
            self.lua.globals().refresh(self.lua.globals().jet, state)
            self.assertTrue(state['loadoutAuto'])
            self.assertEqual(state['loadout'], expected)

    def test_live_cjs_arguments_override_mission_and_follow_rearming(self):
        self.payload(3,0)
        self.lua.execute("jet.getTypeName=function() return 'EA-18G' end; args={[1703]=.95,[1709]=.95,[1706]=0}; jet.getDrawArgumentValue=function(_,id) return args[id] end")
        state=self.lua.table()
        self.lua.globals().refresh(self.lua.globals().jet,state)
        self.assertEqual(state['loadout'],'2xALQ249')
        self.assertEqual(state['loadoutSource'],'LIVE')
        self.lua.execute('args[1703]=.5; args[1709]=.5; args[1706]=.85')
        self.lua.globals().refresh(self.lua.globals().jet,state)
        self.assertEqual(state['loadout'],'3xALQ99')
        self.lua.execute('args[1703]=0; args[1709]=0; args[1706]=0')
        self.lua.globals().refresh(self.lua.globals().jet,state)
        self.assertFalse(state['loadoutAuto'])
        state['loadout']='1xALQ99'
        self.lua.globals().refresh(self.lua.globals().jet,state)
        self.assertEqual(state['loadout'],'1xALQ99')

    def test_other_aircraft_keeps_manual_pod_selection_even_with_cjs_payload_metadata(self):
        self.payload(0,2)
        self.lua.execute("jet.getTypeName=function() return 'Su-25T' end; "
                         "jet.getDrawArgumentValue=function() error('CJS arguments read on Su-25T') end")
        state=self.lua.table_from({'loadout':'1xALQ99'})
        self.lua.globals().refresh(self.lua.globals().jet,state)
        self.assertFalse(state['loadoutAuto'])
        self.assertEqual(state['loadoutSource'],'MANUAL')
        self.assertEqual(state['loadout'],'1xALQ99')

    def test_unknown_missing_and_unsupported_payload_allow_manual_fallback(self):
        for n99, n249 in [(0,0), (1,1), (4,0), (2,2)]:
            self.payload(n99, n249)
            state = self.lua.table()
            self.lua.globals().refresh(self.lua.globals().jet, state)
            self.assertFalse(state['loadoutAuto'])
            self.assertIn('manually', state['loadoutMessage'])
        self.lua.execute('env.mission=nil')
        self.assertIsNone(self.lua.globals().detect(self.lua.globals().jet)[0])


if __name__ == '__main__':
    unittest.main()
