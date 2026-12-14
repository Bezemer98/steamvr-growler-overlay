"""Track-driven jamming through the full mission's Lua 5.1 implementation.

The DCS world is a fixture. Qualified tracks below are estimator outputs, so
these checks exercise action eligibility without pretending to prove DCS APIs.
"""
import json
import unittest

import test_radar_jamming as radar_fixture


class NewJammingTests(unittest.TestCase):
    def setUp(self):
        fixture = radar_fixture.RadarJammingTests()
        fixture.setUp()
        self.lua = fixture.lua
        self.lua.execute('''
          attack.summary=realJamSummary
          state.loadout='1xALQ99'; state.loadoutSource='MANUAL'; attack.ensure(state)
          function qualify(u,q,st)
            st=st or state
            local receiver=esmService.ensure(st==state and jet or wing,st,now)
            local radius=q>=5 and 50 or q>=4 and 100 or q>=3 and 1000 or 5000
            local duration=q>=5 and 1000 or q>=4 and 200 or q>=3 and 100 or 30
            local track={id='T'..u.id,name=u.name,object=u,unitId=tostring(u.id),typeName=u.kind,
              displayName=u.name,category='SAM',firstSeen=now-duration,lastObserved=now,
              localSeconds=duration,localWallSeconds=duration,positionReady=true,
              bearing={n=0,e=0,angle=0},sensors={LOCAL={time=now}},looks={},fitTime=now,
              estimate={n=u.x,e=u.z,nn=radius^2/5.991,ne=0,ee=radius^2/5.991,
                geometry=70,looks=12}}
            for i=1,12 do track.looks[i]={} end
            receiver.tracks[u.name]=track
            return track
          end
          function advance(t)
            now=t
            for _,track in pairs(state.esm and state.esm.tracks or {}) do
              track.lastObserved=t; track.fitTime=t; track.sensors.LOCAL.time=t
            end
          end
          function attackTick() attack.run(now,jet,state) end
          function score(pod,u,count) return attack.score(now,jet,state,pod,u or a,count or 1,false) end
          function arm(pod,u,seconds)
            local track=state.esm.tracks[u.name]
            pod.analysisTracks[u.name]={key=attack.analysisKey(u,track,pod),seconds=seconds,last=now,sample=track.lastObserved}
          end
          function protectMissile(guidance,targetUnit)
            Weapon={Category={MISSILE=1},GuidanceType={RADAR_ACTIVE=1,RADAR_SEMI_ACTIVE=2,IR=3}}
            weapon={exists=true,removed=0,x=jet.x+9*1852}
            function weapon:isExist() return self.exists end
            function weapon:getDesc() return {category=1,guidance=guidance} end
            function weapon:getTarget() return targetUnit or jet end
            function weapon:getPoint() return {x=self.x,y=5000,z=0} end
            function weapon:getVelocity() return {x=-1000,y=0,z=0} end
            function weapon:destroy() self.removed=self.removed+1; self.exists=false end
            missiles()[1]={missile=weapon,created=now,coal=1,def={}}
            return weapon
          end
        ''')

    def execute(self, code):
        return self.lua.execute(code)

    def value(self, code):
        return self.lua.eval(code)

    def test_barrage_requires_fresh_q3_estimator_output(self):
        self.execute("qualify(a,2); pick(state,a.name); attackTick()")
        self.assertTrue(self.value('a.radar'))
        self.assertEqual(self.value('state.jammingPods[1].state'),'Q3 REQUIRED')
        self.execute('qualify(a,3); attackTick()')
        self.assertFalse(self.value('a.radar'))
        self.execute('advance(110); state.esm.tracks[a.name].lastObserved=100; attackTick()')
        self.assertTrue(self.value('a.radar'))

    def test_track_for_replaced_radar_never_authorizes_effects(self):
        self.execute("qualify(a,4); old=a; a=unit('Flap Lid',99,battery); pick(state,a.name); attackTick()")
        self.assertTrue(self.value('a.radar'))
        self.assertEqual(self.value('#calls'),0)

    def test_two_barrage_targets_share_one_pod_power(self):
        self.execute("qualify(a,3); qualify(b,3); p=state.jammingPods[1]; one=score(p,a,1).score; two=score(p,a,2).score")
        self.assertAlmostEqual(self.value('two'),self.value('one')/2)
        self.execute("pick(state,a.name); pick(state,b.name); roll=one*.75; attackTick()")
        self.assertTrue(self.value('a.radar and b.radar'))
        self.assertEqual(self.value('state.jammingPods[1].used'),2)

    def test_barrage_quality_and_power_improve_probability_monotonically(self):
        values=[]
        for quality in (3,4,5):
            self.execute(f'qualify(a,{quality}); p=state.jammingPods[1]')
            values.append(self.value('score(p,a).score'))
        self.assertEqual(values,sorted(values))
        self.assertLess(values[0],values[1]); self.assertEqual(values[1],values[2])
        self.execute("p.power='LOW'; low=score(p,a).score; p.power='HIGH'; high=score(p,a).score")
        self.assertLess(self.value('low'),self.value('high'))

    def test_deception_requires_q4_and_usable_analysis(self):
        self.execute("qualify(a,3); pick(state,a.name); assert(attack.command(state,'pod_mode','P3:DECEPTION',now)); attackTick()")
        self.assertTrue(self.value('a.radar'))
        self.assertEqual(self.value('state.jammingPods[1].state'),'Q4 REQUIRED')
        self.execute('qualify(a,4); attackTick(); advance(102); attackTick()')
        self.assertTrue(self.value('a.radar'))
        self.assertEqual(self.value('state.jammingPods[1].analysis'),6)
        self.execute('for t=104,130,2 do advance(t); attackTick() end')
        self.assertFalse(self.value('a.radar'))

    def test_repeated_polling_of_one_observation_cannot_finish_analysis(self):
        self.execute("qualify(a,4); pick(state,a.name); attack.command(state,'pod_mode','P3:DECEPTION',now); attackTick(); for i=1,100 do attackTick() end")
        self.assertEqual(self.value('state.jammingPods[1].analysis'),0)
        self.assertTrue(self.value('a.radar'))

    def test_partial_channel_dropout_pauses_analysis_until_dwell_expires(self):
        self.execute("""
          state.loadout='2xALQ249'; attack.ensure(state)
          qualify(a,4); qualify(c,4); pick(state,a.name); pick(state,c.name)
          assert(attack.command(state,'pod_mode','P3:DECEPTION',now))
          p=state.jammingPods[1]; attackTick(); advance(102); attackTick()
          now=220; state.esm.tracks[c.name].lastObserved=now
          state.esm.tracks[c.name].fitTime=now; attackTick()
        """)
        self.assertEqual(self.value('p.used'),1)
        self.assertEqual(self.value('p.analysisTracks[a.name].seconds'),2)
        self.execute('advance(222); attackTick()')
        self.assertEqual(self.value('p.analysisTracks[a.name].seconds'),2)
        self.execute('advance(404); attackTick()')
        self.assertEqual(self.value('p.analysisTracks[a.name].seconds'),0)

    def test_silence_never_accumulates_deception_analysis(self):
        self.execute("qualify(a,4); pick(state,a.name); attack.command(state,'pod_mode','P3:DECEPTION',now); attackTick(); a.radar=false; for t=102,140,2 do advance(t); attackTick() end")
        self.assertEqual(self.value('#calls'),0)
        self.assertEqual(self.value('state.jammingPods[1].analysis'),0)

    def test_alq249_deception_uses_fixed_power_and_sa10_plateau(self):
        self.execute("state.loadout='2xALQ249'; attack.ensure(state); p=state.jammingPods[1]; p.mode='DECEPTION'; qualify(a,4); arm(p,a,30); a.x=60*1852")
        scores=[]
        for power in ('LOW','NORM','HIGH'):
            self.execute(f"p.power='{power}'; t=score(p,a)")
            scores.append(self.value('t.score'))
        self.assertEqual(scores,[scores[0]]*3)
        self.assertGreater(scores[0],.85)
        self.execute('a.x=18.01*1852; t=score(p,a)')
        self.assertEqual(self.value('t.score'),scores[0])
        self.execute('a.x=18*1852; t=score(p,a)')
        self.assertIsNone(self.value('t'))

    def test_pod_channel_counts_and_incompatible_settings_are_authoritative(self):
        self.execute("assert(attack.command(state,'pod_mode','P3:DECEPTION',now))")
        self.assertEqual(self.value('state.jammingPods[1].capacity'),1)
        self.assertFalse(json.loads(self.lua.globals().command('pod_band','P3:L_S'))['ok'])
        self.assertFalse(json.loads(self.lua.globals().command('pod_power','P3:HIGH'))['ok'])
        self.execute("state.loadout='2xALQ249'; attack.ensure(state); attack.command(state,'pod_mode','P3:DECEPTION',now)")
        self.assertEqual(self.value('state.jammingPods[1].capacity'),2)

    def test_band_los_and_aspect_are_hard_gates(self):
        self.execute("state.loadout='2xALQ249'; attack.ensure(state); qualify(a,4); p=state.jammingPods[1]")
        for change in ("p.band='C'",'los=false','a.x=0; a.z=30*1852'):
            with self.subTest(change=change):
                self.execute("p.band='X'; los=true; a.x=30*1852; a.z=0; "+change+'; t=score(p,a)')
                self.assertIsNone(self.value('t'))

    def test_shot_event_without_radar_track_protects_flight_at_boundary(self):
        self.execute("""
          esmService.ensure(jet,state,now); state.jamPreset='DEFENSIVE'
          protectMissile(1,wing); missiles()[1]=nil
          function weapon:getCoalition() return 1 end
          shotHandler:onEvent({id=world.event.S_EVENT_SHOT,weapon=weapon})
          weapon.x=10*1852+1; attack.defend(now,jet,state)
        """)
        self.assertEqual(self.value('weapon.removed'),0)
        self.execute('weapon.x=10*1852; attack.defend(now,jet,state)')
        self.assertEqual(self.value('weapon.removed'),1)
        self.assertEqual(self.value('#calls'),0)

    def test_probability_once_and_independent_channel_countdowns(self):
        self.execute("""
          esmService.ensure(jet,state,now); state.loadout='2xALQ249'; state.jamPreset='DEFENSIVE'
          roll=.95; protectMissile(2); attack.defend(now,jet,state)
          roll=0; attack.defend(now,jet,state)
        """)
        self.assertEqual(self.value('weapon.removed'),0)
        self.execute('now=103; roll=.94; protectMissile(1); attack.defend(now,jet,state)')
        self.assertEqual(self.value('weapon.removed'),1)
        self.execute('report=attack.report(state)[1]')
        self.assertEqual(self.value('report.used'),2)
        self.assertEqual(self.value('report.channels[1][3]'),'RECHARGE 7s')
        self.assertEqual(self.value('report.channels[2][3]'),'RECHARGE 10s')
        self.execute('now=110; report=attack.report(state)[1]')
        self.assertEqual(self.value('report.used'),1)
        self.assertEqual(self.value('report.channels[1][3]'),'READY')
        self.assertEqual(self.value('report.channels[2][3]'),'RECHARGE 3s')

    def test_guard_rejects_ineligible_shots(self):
        self.execute("esmService.ensure(jet,state,now); state.jamPreset='DEFENSIVE'")
        for change in ('missiles()[1].coal=2','weapon.getTarget=function() return nil end',
                       'weapon.getVelocity=function() return {x=100,y=0,z=0} end',
                       'weapon.getDesc=function() return {} end', 'state.jammingPods[1].coolingUntil=150'):
            with self.subTest(change=change):
                self.execute('protectMissile(2); '+change+'; attack.defend(now,jet,state)')
                self.assertEqual(self.value('weapon.removed'),0)
                self.assertIsNone(self.value('state.jammingPods[1].busy[1]'))

    def test_ir_missile_or_unprotected_target_never_deleted(self):
        self.execute("esmService.ensure(jet,state,now); state.jamPreset='DEFENSIVE'; now=130; protectMissile(3); attack.defend(now,jet,state)")
        self.assertEqual(self.value('weapon.removed'),0)
        self.execute("stranger=unit('Other',99,group('Other flight',0,2),'EA-18G','NONE'); protectMissile(2,stranger); attack.defend(now,jet,state)")
        self.assertEqual(self.value('weapon.removed'),0)

    def test_pilot_replacement_clears_analysis_and_transmission(self):
        self.execute("qualify(a,4); state.jamPreset='DEFENSIVE'; attackTick(); for t=102,130,2 do advance(t); attackTick() end; jet.pilot='Replacement'; GROWLER_AEA_VR_API.status('Replacement',jet.name)")
        self.assertFalse(self.value('state.xmit'))
        self.assertEqual(self.value('state.jammingPods[1].analysis'),None)
        self.assertIsNone(self.value('next(state.jammingPods[1].analysisTracks)'))

    def test_owned_dark_radar_keeps_accepted_hold_without_synthetic_observations(self):
        self.execute("state.loadout='2xALQ249'; attack.ensure(state); qualify(a,4); pick(state,a.name); attack.command(state,'pod_mode','P3:DECEPTION',now); attackTick(); for t=102,130,2 do advance(t); attackTick() end")
        self.assertFalse(self.value('a.radar'))
        self.execute('heldUntil=target(a.name).jamUntil; lastSample=state.esm.tracks[a.name].lastObserved; now=heldUntil-1; attackTick()')
        self.assertFalse(self.value('a.radar'))
        self.assertEqual(self.value('state.esm.tracks[a.name].lastObserved'),self.value('lastSample'))
        self.execute('service(heldUntil); attackTick()')
        self.assertTrue(self.value('a.radar'))
        self.assertEqual(self.value('#calls'),2)

    def test_ready_deception_outperforms_barrage_at_all_power_settings(self):
        self.execute("a.kind='Hawk tr'; qualify(a,4)")
        for loadout in ('1xALQ99','2xALQ249'):
            for quality in (4,5):
                for power in ('LOW','NORM','HIGH'):
                    with self.subTest(loadout=loadout,quality=quality,power=power):
                        self.execute(f"state.loadout='{loadout}'; attack.ensure(state); qualify(a,{quality}); p=state.jammingPods[1]; p.mode='BARRAGE'; p.power='{power}'; barrage=score(p,a).score; p.mode='DECEPTION'; arm(p,a,15); deception=score(p,a).score")
                        self.assertGreater(self.value('deception'),self.value('barrage'))

    def test_alq99_failed_roll_spends_channel_without_retry(self):
        self.execute("""
          esmService.ensure(jet,state,now); state.jamPreset='DEFENSIVE'
          roll=.65; protectMissile(2); attack.defend(now,jet,state)
          now=111; roll=0; attack.defend(now,jet,state)
        """)
        self.assertEqual(self.value('weapon.removed'),0)
        self.assertEqual(self.value('state.jammingPods[1].busy[1]'),110)
        self.execute('roll=.64; protectMissile(2); attack.defend(now,jet,state)')
        self.assertEqual(self.value('weapon.removed'),1)

    def test_saturated_defensive_channel_does_not_retry_the_same_missile(self):
        self.execute("esmService.ensure(jet,state,now); state.jamPreset='DEFENSIVE'; now=130; protectMissile(2); attack.defend(now,jet,state); protectMissile(2); attack.defend(now,jet,state)")
        self.assertEqual(self.value('weapon.removed'),0)
        self.assertTrue(self.value('missiles()[1].def[state.unitName].resolved'))
        self.execute('advance(142); attack.defend(now,jet,state)')
        self.assertEqual(self.value('weapon.removed'),0)

    def test_defense_uses_later_pod_when_first_two_channels_are_busy(self):
        self.execute("state.loadout='2xALQ249'; attack.ensure(state); esmService.ensure(jet,state,now); state.jamPreset='DEFENSIVE'; now=130; defeated=0; for i=1,3 do protectMissile(2); attack.defend(now,jet,state); defeated=defeated+weapon.removed end")
        self.assertEqual(self.value('defeated'),3)
        self.assertEqual(self.value('state.jammingPods[2].busy[1]'),140)

    def test_lost_pod_releases_its_effect_on_inventory_refresh(self):
        self.execute("qualify(a,3); pick(state,a.name); attackTick(); args={[1703]=0,[1709]=0,[1706]=0}; jet.getDrawArgumentValue=function(_,id) return args[id] end; refresh(jet,state)")
        self.assertTrue(self.value('a.radar'))
        self.assertEqual(self.value('#state.jammingPods'),0)

    def test_rearm_and_manual_subtype_invalidate_f10_controls(self):
        self.execute("args={[1703]=0,[1709]=0,[1706]=0}; jet.getDrawArgumentValue=function(_,id) return args[id] end; refresh(jet,state); buildAllMenus(); args[1703]=.95; refresh(jet,state)")
        self.assertFalse(self.value('state.menusBuilt'))
        self.execute('buildAllMenus()')
        self.assertEqual(self.value("state.jammingPods[1].type"),"ALQ249_MID")
        self.assertIsNotNone(self.value("menus['L_S']"))
        self.execute("jet.getDrawArgumentValue=nil; state.loadout='1xALQ99'; refresh(jet,state); buildAllMenus(); attack.command(state,'pod_type','P3:ALQ99_LOW',now)")
        self.assertFalse(self.value('state.menusBuilt'))

    def test_mode_change_cannot_clear_a_defensive_channel_cooldown(self):
        self.execute("state.jammingPods[1].busy[1]=now+10; attack.command(state,'pod_mode','P3:DECEPTION',now); attack.command(state,'pod_role','P3:PROTECT',now)")
        self.assertEqual(self.value('state.jammingPods[1].busy[1]'),110)

    def test_defense_rejects_departed_pilot_before_housekeeping(self):
        self.execute("esmService.ensure(jet,state,now); state.jamPreset='DEFENSIVE'; now=130; protectMissile(2); jet.pilot=nil; attack.defend(now,jet,state)")
        self.assertEqual(self.value('weapon.removed'),0)
        self.assertFalse(self.value('state.xmit'))


if __name__ == '__main__':
    unittest.main()
