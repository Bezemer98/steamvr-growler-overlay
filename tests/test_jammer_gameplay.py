"""Per-pod thermal limits and CJS inventory against the full Lua 5.1 mission."""
import unittest
import test_radar_jamming as radar_fixture


class JammerGameplayTests(unittest.TestCase):
    def setUp(self):
        fixture = radar_fixture.RadarJammingTests()
        fixture.setUp()
        self.lua = fixture.lua
        self.lua.execute("state.loadout='1xALQ99'; state.loadoutSource='MANUAL'; attack.ensure(state)")

    def execute(self, code):
        return self.lua.execute(code)

    def value(self, code):
        return self.lua.eval(code)

    def test_sustained_low_and_medium_stop_at_caps(self):
        for power, cap in [('LOW',60),('NORM',85)]:
            with self.subTest(power=power):
                self.execute(f"state.xmit=true; state.jammingPods[1].power='{power}'; state.jammingPods[1].heat={cap-.01}; state._lastPodHeat=nil")
                self.execute("for i=1,100 do heat(i,jet,state) end")
                self.assertEqual(self.value('state.heat'),cap)
                self.assertTrue(self.value('state.xmit'))

    def test_high_overheats_only_affected_pod_and_keeps_other_pod_transmitting(self):
        self.execute("state.loadout='2xALQ99'; attack.ensure(state); state.jammingPods[1].power='HIGH'; state.jammingPods[1].heat=99.99; heat(now,jet,state)")
        self.assertEqual(self.value('state.jammingPods[1].heat'),100)
        self.assertEqual(self.value('state.jammingPods[1].coolingUntil'),220)
        self.assertTrue(self.value('state.xmit'))
        self.assertEqual(self.value('state.jammingPods[2].coolingUntil'),0)

    def test_only_pod_overheat_stops_transmission_for_120_seconds(self):
        self.execute("state.jammingPods[1].power='HIGH'; state.jammingPods[1].heat=99.99; heat(now,jet,state)")
        self.assertFalse(self.value('state.xmit'))
        self.assertEqual(self.value('state.lockoutUntil'),220)

    def test_lower_power_cools_excess_heat_gradually(self):
        self.execute("state.jammingPods[1].heat=95; state.jammingPods[1].power='LOW'; state._lastPodHeat=99; heat(100,jet,state)")
        self.assertAlmostEqual(self.value('state.heat'),94.7)

    def test_deception_heat_is_independent_of_selected_barrage_power(self):
        values=[]
        for power in ('LOW','NORM','HIGH'):
            self.execute(f"state.jammingPods[1].mode='DECEPTION'; state.jammingPods[1].power='{power}'; state.jammingPods[1].heat=10; state._lastPodHeat=99; heat(100,jet,state)")
            values.append(self.value('state.heat'))
        self.assertEqual(values,[10.08]*3)

    def test_live_cjs_inventory_follows_rearm_and_no_pods_never_restores_fallback(self):
        self.execute("args={[1703]=.95,[1709]=.95,[1706]=0}; jet.getDrawArgumentValue=function(_,id) return args[id] end; refresh(jet,state)")
        self.assertEqual(self.value('state.loadout'),'2xALQ249')
        self.assertEqual(self.value('state.jammingPods[1].type'),'ALQ249_MID')
        self.execute('args[1703]=.5; args[1709]=.5; args[1706]=.85; refresh(jet,state)')
        self.assertEqual(self.value('state.loadout'),'3xALQ99')
        self.assertEqual(self.value('state.jammingPods[2].type'),'ALQ99_LOW')
        self.assertIn('inferred by station',self.value('state.loadoutMessage'))
        self.execute('args[1703]=0; args[1709]=0; args[1706]=0; refresh(jet,state)')
        self.assertTrue(self.value('state.loadoutAuto'))
        self.assertEqual(self.value('state.loadout'),'NONE')
        self.assertEqual(self.value('#state.jammingPods'),0)
        self.execute("state.loadout='3xALQ99'; refresh(jet,state)")
        self.assertEqual(self.value('#state.jammingPods'),0)

    def test_mission_payload_preserves_station_and_subtype(self):
        self.execute("pylons={[3]={CLSID='{SUPERHORNET_PYLON_03_MB_ALQ_249_MID_BAND}'},[6]={CLSID='{SUPERHORNET_PYLON_06_CN_ANALQ_99_LO_BAND}'},[9]={CLSID='{SUPERHORNET_PYLON_09_MB_ALQ_249_MID_BAND}'}}; env.mission={}; env.mission.coalition={blue={country={{plane={group={{units={{name=jet.name,payload={pylons=pylons}}}}}}}}}}; refresh(jet,state)")
        self.assertEqual(self.value('state.loadoutSource'),'MISSION')
        self.assertEqual(self.value('state.loadout'),'2xALQ249_1xALQ99')
        self.assertEqual(self.value('state.jammingPods[2].id'),'P6')
        self.assertEqual(self.value('state.jammingPods[2].type'),'ALQ99_LOW')

    def test_manual_subtype_survives_refresh_but_loadout_downgrade_removes_249(self):
        self.execute("state.loadout='2xALQ249'; attack.ensure(state); state.loadout='2xALQ99'; attack.ensure(state)")
        self.assertEqual(self.value('state.jammingPods[1].type'),'ALQ99_HIGH')
        self.execute("assert(attack.command(state,'pod_type','P3:ALQ99_LOW',now)); refresh(jet,state)")
        self.assertEqual(self.value('state.jammingPods[1].type'),'ALQ99_LOW')

    def test_missing_telemetry_and_other_aircraft_keep_manual_simulation(self):
        self.execute("jet.kind='Su-25T'; jet.getDrawArgumentValue=function() error('must not inspect CJS args') end; state.loadout='1xALQ99'; refresh(jet,state)")
        self.assertFalse(self.value('state.loadoutAuto'))
        self.assertEqual(self.value('state.loadoutSource'),'MANUAL')
        self.assertEqual(self.value('#state.jammingPods'),1)

    def test_new_pods_inherit_current_protection_preset(self):
        self.execute("state.jamPreset='DEFENSIVE'; attack.ensure(state); state.loadout='2xALQ249'; attack.ensure(state)")
        self.assertTrue(self.value("state.jammingPods[1].role=='PROTECT' and state.jammingPods[2].role=='PROTECT'"))
        self.assertTrue(self.value("state.jammingPods[1].mode=='DECEPTION' and state.jammingPods[2].mode=='DECEPTION'"))


if __name__ == '__main__':
    unittest.main()
