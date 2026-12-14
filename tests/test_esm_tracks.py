"""Passive bearings, stationary fitting and HSD uncertainty in Lua 5.1."""
import json
import math
from pathlib import Path
import unittest

from lupa.lua51 import LuaRuntime
import test_radar_jamming as radar_fixture


class ESMTrackTests(unittest.TestCase):
    def setUp(self):
        fixture = radar_fixture.RadarJammingTests()
        fixture.setUp()
        self.lua = fixture.lua
        self.tracker = self.lua.globals().tracker

    def contacts(self):
        return {c['name']: c for c in json.loads(self.lua.globals().snapshot())['contacts']}

    def fly_baseline(self):
        self.lua.execute('''
          state.xmit=false
          for t=0,120,2 do jet.z=-18000+t*300; sampleTracks(100+t) end
        ''')

    def fly_radial(self, direction, speed=100):
        self.lua.globals().speed=speed
        self.lua.globals().direction=direction
        self.lua.execute("""
          state.xmit=false
          for t=0,200,2 do jet.z=(t-200)*220; sampleTracks(100+t) end
          function jet:getVelocity() return {x=direction*speed,z=0} end
          tracked=state.esm.tracks['Flap Lid']
          initial=tracker.summary(tracked,now).quality
          minimum=initial
          for t=2,220,2 do
            jet.x=direction*t*speed; sampleTracks(300+t)
            minimum=math.min(minimum,tracker.summary(tracked,now).quality)
          end
        """)
        self.assertGreaterEqual(self.lua.eval('initial'),4)
        self.assertEqual(self.lua.eval('minimum'),self.lua.eval('initial'))
        self.assertLess(self.lua.eval('tracker.measured(tracked,now).quality'),4)
        self.assertEqual(self.contacts()['Flap Lid']['track']['quality'],self.lua.eval('initial'))

    def check_radial_jam(self,direction):
        self.fly_radial(direction,80)
        self.lua.execute("""
          attack.summary=realJamSummary
          state.loadout='2xALQ249'; state.dir='AUTO'; state.xmit=true
          attack.ensure(state); pick(state,a.name)
          assert(attack.command(state,'pod_mode','P3:DECEPTION',now))
          run()
        """)
        self.assertFalse(self.lua.eval('a.radar'))
        self.lua.execute("""
          for t=522,546,2 do
            jet.x=jet.x+direction*160; sampleTracks(t); run()
          end
        """)
        contact=self.contacts()['Flap Lid']['track']
        self.assertEqual((contact['age'],contact['state']),(26,'STALE'))
        self.assertEqual(contact['quality'],4)
        self.assertEqual(self.lua.eval('attack.report(state)[1].channels[1][4]'),4)
        self.assertIsNone(self.lua.eval('attack.summary(state,a.name,now)'))
        self.lua.execute('service(548); sampleTracks(548)')
        self.assertTrue(self.lua.eval('a.radar'))
        self.assertEqual(self.contacts()['Flap Lid']['track']['quality'],4)

    def test_inbound_q4_survives_own_jam(self):
        self.check_radial_jam(1)

    def test_outbound_q4_survives_own_jam(self):
        self.check_radial_jam(-1)

    def test_single_noisy_radial_bearing_does_not_replace_q4_with_q3(self):
        self.fly_radial(1)
        self.lua.execute("""
          local fix=tracked.lastFix
          local sample=tracked.localObservation
          sample.angle=math.atan2(fix.eastM-sample.e,fix.northM-sample.n)+math.rad(0.9)
          tracked.estimate={n=fix.northM,e=fix.eastM,nn=200000,ne=0,ee=200000,geometry=10,looks=8}
          tracked.fitTime=now
          function noisySample()
            now=now+2; tracked.lastObserved=now; sample.time=now
            tracker.updateRadial(tracked,state,now,tracker.measured(tracked,now))
          end
          noisySample()
        """)
        self.assertEqual(self.lua.eval('tracker.measured(tracked,now).quality'),3)
        self.assertEqual(self.contacts()['Flap Lid']['track']['quality'],4)
        self.lua.execute('noisySample(); noisySample()')
        self.assertEqual(self.contacts()['Flap Lid']['track']['quality'],3)

    def test_steady_quality_across_course_jitter_and_brief_dropout(self):
        self.fly_radial(1)
        self.lua.execute('''
          function jet:getVelocity() return {x=100,z=100*math.tan(math.rad(course))} end
          course=26; sampleTracks(522); course=36; sampleTracks(524)
          a.radar=false; sampleTracks(526)
        ''')
        self.assertEqual(self.contacts()['Flap Lid']['track']['quality'],4)
        self.lua.execute('a.radar=true; course=39; sampleTracks(528)')
        self.assertEqual(self.contacts()['Flap Lid']['track']['quality'],4)
        self.lua.execute('course=45; sampleTracks(530)')
        self.assertLess(self.contacts()['Flap Lid']['track']['quality'],4)

    def test_forward_retains_quality_until_turn(self):
        self.fly_radial(1)
        self.lua.execute("jet.getVelocity=function() return {x=0,z=100} end; sampleTracks(522)")
        self.assertLess(self.contacts()['Flap Lid']['track']['quality'],4)

    def test_aft_retains_quality_until_signal_loss(self):
        self.fly_radial(-1)
        self.lua.execute('a.radar=false; sampleTracks(540)')
        self.assertLess(self.contacts()['Flap Lid']['track']['quality'],4)
        self.lua.execute('a.radar=true; sampleTracks(542)')
        self.assertEqual(self.contacts()['Flap Lid']['track']['quality'],self.lua.eval('initial'))
        self.lua.execute('a.z=15000; sampleTracks(544)')
        self.assertIsNone(self.lua.eval('tracked.radialFix'))

    def test_radial_memory_cannot_authorize_waypoint_or_survive_rebuild(self):
        self.fly_radial(1)
        self.lua.execute('attack.summary=realJamSummary; tracked.estimate=nil; land.getHeight=function() return 0 end')
        self.assertEqual(self.lua.eval('attack.summary(state,a.name,now).quality'),4)
        point=json.loads(self.lua.globals().command('waypoint','Flap Lid'))
        self.assertFalse(point['ok'])
        self.assertIn('unresolved',point['message'])
        self.lua.execute('tracked.rebuildEpoch=1')
        self.assertLess(self.lua.eval('tracker.summary(tracked,now).quality'),2)

    def test_one_look_and_stationary_repetition_have_no_position_or_ellipse(self):
        self.lua.execute('state.xmit=false; sampleTracks(100)')
        first = self.contacts()['Flap Lid']
        self.assertNotIn('northM', first)
        self.assertNotIn('ellipse', first['track'])
        self.lua.execute('for t=102,220,2 do sampleTracks(t) end')
        contact = self.contacts()['Flap Lid']
        self.assertNotIn('northM', contact)
        self.assertEqual(contact['track']['looks'], 1)
        self.assertEqual(len(self.lua.globals().calls), 0)

    def test_polling_never_creates_observations_and_rng_is_independent(self):
        self.lua.execute("sampleTracks(100); math.random=function() error('gameplay RNG consumed') end")
        for _ in range(50):
            self.contacts()
        self.assertEqual(self.contacts()['Flap Lid']['track']['looks'], 1)
        self.lua.execute('jet.z=5000; sampleTracks(110)')
        self.assertEqual(self.contacts()['Flap Lid']['track']['looks'], 2)

    def test_crossing_baseline_builds_estimate_and_ages_during_silence(self):
        self.fly_baseline()
        fresh = self.contacts()['Flap Lid']
        self.assertGreaterEqual(fresh['track']['quality'], 2)
        self.assertLess(math.hypot(fresh['northM']-30*1852, fresh['eastM']), 3000)
        self.assertNotEqual((fresh['northM'], fresh['eastM']), (30*1852, 0))
        ellipse = fresh['track']['ellipse']
        self.assertGreater(ellipse['majorM'], ellipse['minorM'])
        self.lua.execute('a.radar=false; a.x=90000; a.z=40000; sampleTracks(300)')
        stale = self.contacts()['Flap Lid']
        self.assertEqual((fresh['northM'], fresh['eastM']), (stale['northM'], stale['eastM']))
        self.assertEqual(stale['track']['state'], 'STALE')
        self.assertGreater(stale['track']['ellipse']['majorM'], ellipse['majorM'])
        self.lua.execute('sampleTracks(410)')
        self.assertEqual(self.contacts()['Flap Lid']['track']['state'], 'DORMANT')
        self.lua.execute('sampleTracks(830)')
        self.assertNotIn('Flap Lid', self.contacts())

    def test_dwell_resumes_after_silence_without_counting_missing_samples(self):
        self.fly_baseline()
        track=self.lua.globals().state.esm.tracks['Flap Lid']
        before=track.localSeconds
        track.cooperativeSeconds=75
        self.lua.execute('a.radar=false; sampleTracks(300); a.radar=true; sampleTracks(400)')
        self.assertEqual(track.lastObserved,400)
        self.assertEqual((track.localSeconds,track.cooperativeSeconds),(before,75))
        self.lua.execute('sampleTracks(402)')
        self.assertGreater(track.localSeconds,before)
        self.lua.execute('sampleTracks(584)')
        self.assertEqual((track.localSeconds,track.localWallSeconds,track.cooperativeSeconds),(0,0,0))

    def test_jammer_silence_is_no_new_evidence_and_effects_are_unchanged(self):
        self.lua.execute("sampleTracks(100); pick(state,'Flap Lid'); run(); sampleTracks(110)")
        self.assertFalse(self.lua.eval('a.radar'))
        contact = self.contacts()['Flap Lid']
        self.assertEqual(contact['track']['age'], 10)
        self.assertEqual(contact['track']['looks'], 1)

    def test_sustained_inconsistent_bearings_rebuild_even_without_receiver_motion(self):
        self.fly_baseline()
        self.assertIn('northM', self.contacts()['Flap Lid'])
        self.lua.execute('a.z=40000; for t=222,226,2 do sampleTracks(t) end')
        contact = self.contacts()['Flap Lid']
        self.assertNotIn('northM', contact)
        self.assertEqual(contact['track']['looks'], 1)

    def test_continued_emission_without_new_baseline_cannot_hold_precision(self):
        self.fly_baseline()
        self.lua.execute('for t=222,422,2 do sampleTracks(t) end')
        self.assertEqual(self.contacts()['Flap Lid']['track']['quality'], 1)

    def test_slot_coalition_pilot_replacement_and_disconnect_reset_receiver(self):
        for change in ("jet.id=99", "jet.pilot='Replacement'", "jets.side=1"):
            with self.subTest(change=change):
                self.setUp()
                self.lua.execute('sampleTracks(100)')
                old = self.lua.eval("state.esm.tracks['Flap Lid'].id")
                self.lua.execute(change+'; sampleTracks(110)')
                self.assertNotEqual(self.lua.eval("state.esm.tracks['Flap Lid'] and state.esm.tracks['Flap Lid'].id"), old)
                self.assertEqual(self.lua.eval('next(state.esm.tracks)==nil or #state.esm.tracks["Flap Lid"].looks==1'), True)
        self.lua.execute("jet.pilot=nil; sampleTracks(112)")
        self.assertIsNone(self.lua.eval('state.esm'))

    def test_same_name_respawn_has_new_track_and_other_player_has_own_history(self):
        self.lua.execute('sampleTracks(100)')
        old = self.contacts()['Flap Lid']['track']['id']
        self.lua.execute("a.id=999; jet.z=1000; sampleTracks(110)")
        self.assertNotEqual(old, self.contacts()['Flap Lid']['track']['id'])
        self.assertEqual(self.contacts()['Flap Lid']['track']['looks'], 1)
        self.assertEqual(self.lua.eval("#peer.esm.tracks['Flap Lid'].looks"), 1)

    def test_receiver_storage_and_wire_size_are_bounded(self):
        self.lua.execute('''
          state.xmit=false
          for i=1,100 do local u=unit('Radar '..i,100+i,battery); u.z=i*100 end
          sampleTracks(100)
        ''')
        self.assertLessEqual(len(self.lua.eval('state.esm.tracks')), 32)
        raw = self.lua.globals().snapshot()
        self.assertLessEqual(len(raw.encode()), 3800)
        result = json.loads(raw)
        self.assertLessEqual(len(result['contacts']), 12)
        self.assertEqual(result['total'], 32)
        self.assertEqual(result['omitted'], 32-len(result['contacts']))

    def fit(self, observations):
        return self.tracker.fit(self.lua.table_from(observations, recursive=True))

    def timed_route(self, seed, mission=False, radial=False, duration=100):
        self.tracker.seed = seed
        tuning = self.tracker.tuning
        bias = math.radians(tuning.biasDeg)*(self.tracker.noise()+self.tracker.noise())
        track = self.lua.table_from(dict(id='T1',category='SAM',firstSeen=0,looks=[]),recursive=True)
        for elapsed in range(0,duration+1,2):
            north,east = (473447.77737524+220.97222222222*elapsed,202514.26340074) if mission else (
                220*elapsed if radial else 0,0 if radial else 220*elapsed)
            target_north,target_east = (512377.24042164,107388.74066074) if mission else (30*1852,0)
            noise,sigma = self.tracker.measurementSigma(track)
            angle = math.atan2(target_east-east,target_north-north)+bias+math.radians(noise)*self.tracker.noise()
            self.tracker.observe(track,self.lua.table_from(dict(n=north,e=east,time=elapsed,angle=angle,
                                                               sigma=math.radians(sigma))))
            yield elapsed,track,self.tracker.summary(track,elapsed),(target_north,target_east)

    def test_user_single_receiver_timing_envelopes_and_radial_plateau(self):
        for mission in (False,True):
            reached = {1:(4,10),2:(15,30),3:(60,150),4:(120,180)}
            for seed in range(6):
                first = {}
                for elapsed,_,summary,_ in self.timed_route(17321+seed*7919,mission=mission,duration=360):
                    for quality in reached:
                        if summary.quality>=quality:
                            first.setdefault(quality,elapsed)
                    self.assertLess(summary.quality,5)
                for quality,(minimum,maximum) in reached.items():
                    self.assertIn(quality,first)
                    self.assertGreaterEqual(first[quality],minimum)
                    self.assertLessEqual(first[quality],maximum)
        for elapsed,_,summary,_ in self.timed_route(17321,radial=True,duration=180):
            self.assertIsNone(summary.northM)
            self.assertLessEqual(summary.quality,1)

    def test_fast_sampling_retains_long_baseline_and_bounded_history(self):
        for elapsed,track,_,_ in self.timed_route(17321,duration=180):
            self.assertLessEqual(len(track.looks),24)
        self.assertEqual(track.looks[1].time,0)
        self.assertEqual(track.looks[len(track.looks)].time,180)

    def test_sensor_provenance_registry_is_bounded(self):
        track=self.lua.table_from(dict(id='T1',category='SAM',looks=[]),recursive=True)
        for index in range(10):
            self.tracker.observe(track,self.lua.table_from(dict(n=0,e=index*2000,time=index*2,
                angle=0,sigma=.01,sensor=f'peer-{index}',source='REMOTE')))
            self.assertLessEqual(len(list(track.sensors.items())),4)

    def test_single_receiver_q5_requires_prolonged_excellent_geometry(self):
        track=self.lua.table_from(dict(id='T1',category='SAM',firstSeen=0,looks=[]),recursive=True)
        for elapsed in range(0,903,2):
            angle=elapsed*.011
            north,east=20000*math.cos(angle),20000*math.sin(angle)
            self.tracker.observe(track,self.lua.table_from(dict(n=north,e=east,time=elapsed,
                angle=math.atan2(-east,-north),sigma=math.radians(.04))))
            summary=self.tracker.summary(track,elapsed)
            if elapsed<900:
                self.assertLess(summary.quality,5)
        self.assertEqual(summary.quality,5)
        self.assertGreaterEqual(summary.geometry,60)
        self.assertLess(summary.ellipse.majorM,100)

    def test_early_fast_fixes_keep_covariance_coverage(self):
        covered = total = 0
        for seed in range(80):
            for _,track,summary,truth in self.timed_route(17321+seed*7919,mission=True,duration=100):
                if summary.quality<3:
                    continue
                fit = track.estimate
                dn,de=fit.n-truth[0],fit.e-truth[1]
                mahal=(fit.ee*dn*dn-2*fit.ne*dn*de+fit.nn*de*de)/(fit.nn*fit.ee-fit.ne**2)
                covered += mahal<=5.991
                total += 1
                break
        self.assertEqual(total,80)
        self.assertGreaterEqual(covered/total,.94)

    def test_parallel_backward_and_outlier_bearings_cannot_create_precision(self):
        parallel = [dict(n=0, e=i*2000, angle=0, sigma=math.radians(.35), time=i*10) for i in range(5)]
        self.assertIsNone(self.fit(parallel))
        backward = [dict(n=0,e=0,angle=math.radians(225),sigma=.006,time=0),
                    dict(n=0,e=10000,angle=math.radians(135),sigma=.006,time=10)]
        self.assertIsNone(self.fit(backward))
        looks = [dict(n=0,e=i*5000,angle=math.atan2(-i*5000,50000),sigma=.006,time=i*10) for i in range(6)]
        looks[2]['angle'] += .7
        estimate = self.fit(looks)
        self.assertIsNotNone(estimate)
        self.assertLess(math.hypot(estimate.n-50000,estimate.e), 1)

    def test_seeded_covariance_coverage_and_poor_geometry(self):
        # Check the displayed 95% construction against simulated receiver/path
        # bias and independent noise. This calibrates this model, not hardware.
        import random
        rng = random.Random(901)
        covered = 0
        for _ in range(160):
            tuning = self.tracker.tuning
            bias = rng.gauss(0, math.radians(math.sqrt(2)*tuning.biasDeg))
            looks = [dict(n=0,e=(i-6)*3000,time=i*10,sigma=math.radians(tuning.sigmaDeg),
                          angle=math.atan2(-(i-6)*3000,55000)+bias+rng.gauss(0,math.radians(tuning.noiseDeg)))
                     for i in range(13)]
            fit = self.fit(looks)
            self.assertIsNotNone(fit)
            dn,de=fit.n-55000,fit.e
            mahal=(fit.ee*dn*dn-2*fit.ne*dn*de+fit.nn*de*de)/(fit.nn*fit.ee-fit.ne**2)
            covered += mahal <= 5.991
        self.assertGreaterEqual(covered/160, .94)
        self.assertAlmostEqual(self.tracker.wrap(math.radians(1-359)), math.radians(2))


class CooperativeESMTests(unittest.TestCase):
    def setUp(self):
        fixture=radar_fixture.RadarJammingTests()
        fixture.setUp()
        self.lua=fixture.lua
        self.tracker=self.lua.globals().tracker
        self.lua.execute('state.xmit=false; peer.xmit=false; jet.z=-20000; wing.z=20000')
        self.lua.execute("sampleTracks(100); state.esm.settings.focus='Flap Lid'; command('esm_fix','REQUEST')")

    def step(self, elapsed):
        self.lua.execute(f'jet.x={elapsed*220}; wing.x={elapsed*220}; sampleTracks({100+elapsed})')
        return next(c for c in json.loads(self.lua.globals().snapshot())['contacts'] if c['name']=='Flap Lid')

    def test_two_receivers_meet_user_envelopes_with_geometry_and_accuracy_gates(self):
        windows={1:(3,6),2:(5,12),3:(15,35),4:(45,120),5:(90,240)}
        first={}
        for elapsed in range(0,181,2):
            contact=self.step(elapsed)
            summary=contact['track']
            self.assertEqual(summary['source'],'FUSED')
            self.assertEqual(summary['contributors'],2)
            for quality in windows:
                if summary['quality']>=quality:
                    first.setdefault(quality,elapsed)
            if summary['quality']<2:
                self.assertNotIn('northM',contact)
            if summary['quality']==5:
                self.assertLess(summary['ellipse']['majorM'],100)
        for quality,(minimum,maximum) in windows.items():
            self.assertGreaterEqual(first[quality],minimum)
            self.assertLessEqual(first[quality],maximum)
        self.assertEqual(len(self.lua.globals().calls),0)

    def test_close_receivers_poor_angles_and_other_flights_get_no_cooperative_boost(self):
        for setup in ('jet.z=-2000; wing.z=2000',
                      'a.x=150000; b.x=150000; c.x=150000',
                      "wing.name='[EA-18G]2-1'; units[wing.name]=wing; testJammers[wing.name]=peer; testJammers['[EA-18G]1-2']=nil; peer.unitName=wing.name"):
            with self.subTest(setup=setup):
                self.setUp()
                self.lua.execute(setup)
                for elapsed in range(0,31,2):
                    contact=self.step(elapsed)
                self.assertEqual(contact['track']['source'],'LOCAL')
                self.assertFalse(contact['track']['tdoa'])
                self.assertLess(contact['track']['quality'],3)

    def test_tdoa_refines_covariance_and_deduplication_preserves_counts(self):
        for elapsed in range(0,31,2):
            self.step(elapsed)
        track=self.lua.eval("state.esm.tracks['Flap Lid']")
        aoa=self.tracker.fit(track.looks)
        fused=self.tracker.fit(track.looks,track.differences)
        self.assertGreater(fused.tdoaCount,0)
        self.assertLess(fused.nn+fused.ee,aoa.nn+aoa.ee)
        count=len(track.looks)
        seconds=track.cooperativeSeconds
        timings=len(track.differences)
        self.tracker.fuse(130)
        self.assertEqual((len(track.looks),track.cooperativeSeconds,len(track.differences)),(count,seconds,timings))
        self.assertLessEqual(timings,8)
        for measurement in track.differences.values():
            baseline=math.hypot(measurement.a.n-measurement.b.n,measurement.a.e-measurement.b.e)
            self.assertLessEqual(abs(measurement.difference),baseline+3*measurement.sigma)

    def test_lost_contributor_drops_precision_and_stale_timing_is_removed(self):
        for elapsed in range(0,153,2):
            self.step(elapsed)
        self.assertEqual(self.step(154)['track']['quality'],5)
        self.lua.execute('wing.pilot=nil')
        for elapsed in range(156,193,2):
            contact=self.step(elapsed)
        self.assertEqual(contact['track']['source'],'LOCAL')
        self.assertLessEqual(contact['track']['quality'],4)
        self.assertFalse(contact['track']['tdoa'])
        self.assertEqual(len(self.lua.eval("state.esm.tracks['Flap Lid'].differences")),0)

    def test_cooperative_covariance_covers_seeded_position_and_clock_errors(self):
        import random
        rng=random.Random(310)
        covered=0
        for _ in range(160):
            biases=[rng.gauss(0,math.radians(math.sqrt(2)*.005)) for _ in range(2)]
            looks=[]
            for north in range(20000,32001,1200):
                for sensor,east in enumerate((-20000,20000)):
                    looks.append(dict(n=north,e=east,angle=math.atan2(-east,55560-north)+biases[sensor]+
                        rng.gauss(0,math.radians(.03)),sigma=math.radians(.04),time=north/220))
            clock_bias=rng.gauss(0,10)
            differences=[dict(a=dict(n=north,e=-20000),b=dict(n=north,e=20000),
                              difference=clock_bias+rng.gauss(0,50),sigma=50) for north in range(29000,32200,400)]
            fit=self.tracker.fit(self.lua.table_from(looks,recursive=True),self.lua.table_from(differences,recursive=True))
            self.assertIsNotNone(fit)
            dn,de=fit.n-55560,fit.e
            mahal=(fit.ee*dn*dn-2*fit.ne*dn*de+fit.nn*de*de)/(fit.nn*fit.ee-fit.ne**2)
            covered+=mahal<=5.991
        self.assertGreaterEqual(covered/160,.94)


class ESMGeometryTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.map = self.lua.execute(Path('dcs/Growler_TacticalMap.lua').read_text())

    def test_guide_chooses_lateral_baseline_and_hides_for_stale_tracks(self):
        own=self.lua.table_from(dict(northM=0,eastM=0,headingDeg=90))
        contact=self.lua.table_from(dict(name='Radar',northM=18520,eastM=0,
            track=dict(state='FRESH',age=0)),recursive=True)
        self.assertAlmostEqual(self.map.triangulationGuide(own,contact).headingDeg,90)
        own.headingDeg=270
        self.assertAlmostEqual(self.map.triangulationGuide(own,contact).headingDeg,270)
        contact.track.state='STALE'
        self.assertIsNone(self.map.triangulationGuide(own,contact))
        contact.track.state='FRESH'; contact.northM=None; contact.eastM=None
        contact.track.bearing=self.lua.table_from(dict(deg=90))
        own.headingDeg=0
        self.assertAlmostEqual(self.map.triangulationGuide(own,contact).headingDeg,0)

    def test_guide_projection_toggle_clipping_and_budget(self):
        contact=dict(name='Radar',northM=18520,eastM=0,selected=True,
            track=dict(id='T1',quality=2,state='FRESH',age=0,ellipse=dict(majorM=9000,minorM=1000,headingDeg=0)))
        snapshot=self.snapshot([contact])
        disabled=self.map.scene(snapshot,5,'Radar')
        self.assertFalse(any(l.role=='guide' for l in disabled.lines.values()))
        for heading_up in (False,True):
            scene=self.map.scene(snapshot,5,'Radar',None,0,None,None,None,'ALL',heading_up,True)
            self.assertIsNotNone(scene.guide)
            self.assertLessEqual(len(scene.lines),320)
            lines=[l for l in scene.lines.values() if l.role=='guide']
            self.assertGreater(len(lines),0)
            for line in lines:
                self.assertTrue(all(16-1e-6<=x<=604+1e-6 for x in (line.x1,line.x2)))
                self.assertTrue(all(18-1e-6<=y<=444+1e-6 for y in (line.y1,line.y2)))
        expanded=self.map.scene(snapshot,5,'Radar','Radar',0,None,None,None,'ALL',False,True)
        self.assertTrue(expanded.ownOutside)
        self.assertFalse(any(l.role=='guide' for l in expanded.lines.values()))

    def snapshot(self, contacts):
        return self.lua.table_from(dict(available=True,trackVersion=1,version=2,
            ownship=dict(northM=0,eastM=0,headingDeg=90),contacts=contacts), recursive=True)

    def test_bearing_only_has_click_target_and_no_range_or_expand_position(self):
        snapshot=self.snapshot([dict(name='Radar',track=dict(id='T1',quality=1,state='FRESH',age=0,
            bearing=dict(northM=2000,eastM=3000,deg=45)))])
        scene=self.map.scene(snapshot,50,'Radar','Radar')
        self.assertFalse(scene.expanded)
        marker=scene.markers[1]
        self.assertTrue(marker.bearingOnly)
        self.assertIsNone(marker.rangeNm)
        self.assertIsNone(marker.northM)
        self.assertIn('RANGE UNKNOWN',scene.detail)
        self.assertTrue(any(l.role=='uncertainty' for l in scene.lines.values()))

    def test_rotated_ellipse_is_clipped_and_dense_scene_keeps_widget_budget(self):
        contacts=[dict(name=f'Radar {i}',northM=20000+i*400,eastM=10000+i*400,selected=True,
            track=dict(id=f'T{i}',quality=2,state='FRESH',age=0,
                       ellipse=dict(majorM=18000,minorM=3000,headingDeg=35))) for i in range(12)]
        for decentered in (False,True):
            scene=self.map.scene(self.snapshot(contacts),25,'Radar 0',None,0,None,None,None,'ALL',decentered)
            self.assertLessEqual(len(scene.lines),320)
            self.assertLessEqual(len(scene.labels),32)
            self.assertGreater(scene.hiddenEllipses,0)
            lines=[l for l in scene.lines.values() if l.role=='uncertainty']
            self.assertGreater(len(lines),0)
            for line in lines:
                self.assertTrue(16-1e-6 <= line.x1 <= 604+1e-6)
                self.assertTrue(16-1e-6 <= line.x2 <= 604+1e-6)
            self.assertIn('95%',scene.detail)

    def test_ellipse_axes_follow_grid_heading_and_expanded_projection(self):
        snap=self.snapshot([dict(name='Radar',northM=0,eastM=0,
            track=dict(id='T1',quality=2,state='FRESH',age=0,
                       ellipse=dict(majorM=10000,minorM=1000,headingDeg=30)))])
        for heading_up, expand in ((False,None),(True,None),(False,'Radar')):
            scene=self.map.scene(snap,50,'Radar',expand,0,None,None,None,'ALL',heading_up)
            line=next(l for l in scene.lines.values() if l.role=='uncertainty')
            projection=scene.projection
            bearing=math.radians(30-projection.heading)
            self.assertAlmostEqual(line.x1,projection.x+math.sin(bearing)*10000/projection.metresPerPixel)
            self.assertAlmostEqual(line.y1,projection.y-math.cos(bearing)*10000/projection.metresPerPixel)

    def test_unknown_schema_requests_client_update(self):
        snap=self.snapshot([])
        snap['trackVersion']=2
        scene=self.map.scene(snap,50,None)
        self.assertFalse(scene.available)
        self.assertIn('Update',scene.message)

    def test_datalink_never_plots_truth_target_over_a_local_bearing(self):
        snap=self.snapshot([dict(name='Radar',track=dict(id='T1',quality=1,state='FRESH',age=0,
             bearing=dict(northM=0,eastM=0,deg=0)))])
        dl=self.lua.table_from(dict(available=True,wingmen=[dict(id='peer',label='1-2',northM=0,eastM=5000)],
            targets=[dict(name='Radar',northM=10000,eastM=0),dict(name='Remote',northM=20000,eastM=5000)],
            associations=[dict(wingman=1,target=1),dict(wingman=1,target=2)]),recursive=True)
        scene=self.map.scene(snap,50,None,None,0,dl)
        # Only the friendly aircraft arrow can use the DL color.
        self.assertLessEqual(sum(l.role=='dlink' for l in scene.lines.values()),4)


if __name__ == '__main__':
    unittest.main()
