import json
import unittest
import test_esm_settings as fixture


class EmitterTrackTests(unittest.TestCase):
    setUp=fixture.ESMSettingsTests.setUp

    def located(self):
        self.lua.execute('''land.getHeight=function(p) terrainPoint=p; return 30.48 end
          local t=state.esm.tracks['Flap Lid']; t.positionReady=true; t.localSeconds=100
          t.lastObserved=now; t.fitTime=now
          t.estimate={n=50000,e=900,nn=10000,ne=0,ee=2500,geometry=40,looks=8}''')

    def test_target_page_hsd_and_waypoint_use_same_estimated_track(self):
        self.located()
        target=next(t for t in json.loads(self.api.targets('Alpha')) if t['name']=='Flap Lid')
        contact=next(t for t in json.loads(self.api.map('Alpha'))['contacts'] if t['name']=='Flap Lid')
        for key in ('id','quality','northM','eastM','ellipse','age'):
            self.assertEqual(target['track'][key],contact[key] if key in ('northM','eastM') else contact['track'][key])
        point=json.loads(self.api.command('Alpha','waypoint','Flap Lid'))
        self.assertTrue(point['ok'],point)
        self.assertAlmostEqual(point['latitude'],50000/1852)
        self.assertAlmostEqual(point['longitude'],900/1852)
        self.assertEqual(point['trackId'],contact['track']['id'])
        self.assertEqual(point['elevationFt'],100)
        self.assertEqual(self.lua.eval('terrainPoint.x'),50000)
        self.assertEqual(point['coordinateSource'],'ESM_ESTIMATE')
        self.assertNotEqual(point['latitude'],30)  # Actual radar position is 30 NM north.
        self.assertEqual(len(self.lua.globals().calls),0)

    def test_bearing_only_stale_replaced_and_missing_terrain_are_rejected(self):
        self.assertFalse(json.loads(self.api.command('Alpha','waypoint','Flap Lid'))['ok'])
        self.located(); self.lua.execute('now=120')
        self.assertFalse(json.loads(self.api.command('Alpha','waypoint','Flap Lid'))['ok'])
        self.lua.execute('now=100'); self.located(); self.lua.execute('a.id=999')
        self.assertFalse(json.loads(self.api.command('Alpha','waypoint','Flap Lid'))['ok'])
        self.lua.execute('a.id=11; land.getHeight=nil')
        self.assertFalse(json.loads(self.api.command('Alpha','waypoint','Flap Lid'))['ok'])

    def test_estimate_range_and_current_emitter_eligibility_still_enforced(self):
        self.located(); self.lua.execute("state.esm.tracks['Flap Lid'].estimate.n=200000")
        self.assertFalse(json.loads(self.api.command('Alpha','waypoint','Flap Lid'))['ok'])
        self.located(); self.lua.execute('a.exists=false')
        self.assertFalse(json.loads(self.api.command('Alpha','waypoint','Flap Lid'))['ok'])

    def test_numeric_aircraft_id_and_occupant_change(self):
        self.located(); self.lua.execute("jet.id='21'")
        point=json.loads(self.api.command('Alpha','waypoint','Flap Lid'))
        self.assertEqual(point['unitId'],21)
        self.lua.execute("jet.pilot='Replacement'")
        self.assertFalse(json.loads(self.api.command('Replacement','waypoint','Flap Lid'))['ok'])
        targets=json.loads(self.api.targets('Replacement'))
        self.assertTrue(all('track' not in t for t in targets))
