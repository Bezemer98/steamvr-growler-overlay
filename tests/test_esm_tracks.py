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
          for i=0,12 do jet.z=(i-6)*3000; sampleTracks(100+i*10) end
        ''')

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
            bias = rng.gauss(0, math.radians(math.sqrt(2)*.10))
            looks = [dict(n=0,e=(i-6)*3000,time=i*10,sigma=math.radians(.35),
                          angle=math.atan2(-(i-6)*3000,55000)+bias+rng.gauss(0,math.radians(.30)))
                     for i in range(13)]
            fit = self.fit(looks)
            self.assertIsNotNone(fit)
            dn,de=fit.n-55000,fit.e
            mahal=(fit.ee*dn*dn-2*fit.ne*dn*de+fit.nn*de*de)/(fit.nn*fit.ee-fit.ne**2)
            covered += mahal <= 5.991
        self.assertGreaterEqual(covered/160, .94)
        self.assertAlmostEqual(self.tracker.wrap(math.radians(1-359)), math.radians(2))


class ESMGeometryTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.map = self.lua.execute(Path('dcs/Growler_TacticalMap.lua').read_text())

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
