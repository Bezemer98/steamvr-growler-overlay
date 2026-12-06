"""Collection capacities, dropdown IDs and shared manual TDOA slots."""
import json
import unittest
import test_radar_jamming as radar_fixture

class ESMSettingsTests(unittest.TestCase):
    def setUp(self):
        fixture=radar_fixture.RadarJammingTests(); fixture.setUp()
        self.lua=fixture.lua; self.api=self.lua.globals().GROWLER_AEA_VR_API
        self.lua.execute('state.xmit=false; peer.xmit=false; sampleTracks(100)')
    def cmd(self,action,value='',pilot='Alpha',ok=True):
        result=json.loads(self.api.command(pilot,action,value))
        self.assertEqual(result['ok'],ok,result)
        return result
    def report(self,pilot='Alpha'):
        return json.loads(self.api.status(pilot))['esm']
    def tid(self,name='Flap Lid',state='state'):
        return self.lua.eval(state+'.esm.tracks['+json.dumps(name)+'].id')
    def test_exact_capacity_and_speed_for_each_mode(self):
        for mode,limit,rate in [('WIDE',10,.75),('BALANCED',5,1),('FOCUS',2,2)]:
            with self.subTest(mode=mode):
                self.setUp()
                self.lua.execute("for i=1,20 do unit('Radar '..i,100+i,battery) end; sampleTracks(102)")
                self.cmd('esm_focus1',self.tid()); self.cmd('esm_focus2',self.tid('Clam Shell'))
                before=self.lua.eval('state.esm.tracks["Flap Lid"].localSeconds')
                self.cmd('esm_task',mode)
                self.lua.execute('for t=104,110,2 do jet.z=(t-102)*300; sampleTracks(t) end')
                tracks=list(self.lua.eval('state.esm.tracks').values())
                active=[t for t in tracks if t.effort>0]
                self.assertEqual(len(active),limit)
                self.assertTrue(all(t.effort==rate for t in active))
                self.assertEqual(self.report()['activeCount'],limit)
                self.assertEqual(self.lua.eval('state.esm.tracks["Flap Lid"].localSeconds')-before,8*rate)
                self.assertTrue(all(t.lastObserved==110 for t in tracks))
    def test_focus_requires_explicit_slots_and_does_not_invent_geometry(self):
        self.cmd('esm_task','FOCUS'); self.lua.execute('sampleTracks(102)')
        self.assertEqual(self.report()['activeCount'],0)
        self.cmd('esm_focus1',self.tid()); self.cmd('esm_focus2',self.tid(),ok=False)
        self.lua.execute('for t=104,130,2 do sampleTracks(t) end')
        self.assertEqual(self.report()['activeCount'],1)
        self.assertIsNone(self.lua.eval('state.esm.tracks["Flap Lid"].estimate'))
    def test_no_automatic_tdoa_without_manual_selection(self):
        self.lua.execute('jet.z=-20000; wing.z=20000; for t=102,140,2 do jet.x=(t-100)*220; wing.x=jet.x; sampleTracks(t) end')
        self.assertFalse(any(c['track']['tdoa'] for c in json.loads(self.api.map('Alpha'))['contacts']))
        self.assertEqual(self.report()['tdoaUsed'],0)
    def test_requester_selects_partner_auto_accepts_and_consumes_one_slot(self):
        self.lua.execute('jet.z=-20000; wing.z=20000; sampleTracks(102)')
        self.cmd('esm_tdoa1',self.tid())
        self.lua.execute('for t=104,132,2 do jet.x=(t-100)*220; wing.x=jet.x; sampleTracks(t) end')
        self.assertEqual(self.report()['tdoaUsed'],1)
        partner=self.report('Bravo')
        self.assertEqual(partner['tdoaUsed'],1)
        self.assertEqual(partner['tdoaSlots'][0]['kind'],'PARTNER')
        self.assertTrue(any(c['track']['tdoa'] for c in json.loads(self.api.map('Alpha'))['contacts']))
    def test_two_slot_limit_and_full_partner_does_not_steal_a_slot(self):
        for pilot,state in [('Alpha','state'),('Bravo','peer')]:
            for i,name in enumerate(['Clam Shell','Control radar'],1):
                self.cmd('esm_tdoa'+str(i),self.tid(name,state),pilot)
        self.cmd('esm_focus',self.tid())
        self.cmd('esm_fix','REQUEST',ok=False)
        self.cmd('esm_tdoa1',self.tid())
        self.lua.execute('sampleTracks(102)')
        partner=self.report('Bravo')
        self.assertEqual(partner['tdoaUsed'],2)
        self.assertTrue(all(t['kind']=='OWN' for t in partner['tdoaSlots']))
        self.assertEqual(self.report()['tdoaSlots'][0]['status'],'WAITING FOR PARTNER')
    def test_releasing_partner_slot_auto_accepts_waiting_request(self):
        self.cmd('esm_tdoa1',self.tid())
        self.cmd('esm_tdoa1',self.tid('Clam Shell','peer'),'Bravo')
        self.cmd('esm_tdoa2',self.tid('Control radar','peer'),'Bravo')
        self.lua.execute('sampleTracks(102)')
        self.cmd('esm_tdoa2','NONE','Bravo')
        self.lua.execute('sampleTracks(104)')
        self.assertTrue(any(j['kind']=='PARTNER' for j in self.report('Bravo')['tdoaSlots']))
    def test_only_two_selected_emitters_get_timing_measurements(self):
        self.lua.execute('jet.z=-20000; wing.z=20000; sampleTracks(102)')
        for i,name in enumerate(['Flap Lid','Clam Shell'],1):
            self.cmd('esm_tdoa'+str(i),self.tid(name))
        self.lua.execute('for t=104,160,2 do jet.x=(t-100)*220; wing.x=jet.x; sampleTracks(t) end')
        for state in ['state','peer']:
            self.assertEqual(self.lua.eval('state.esm.jobs[1]~=nil and state.esm.jobs[2]~=nil'),True)
            for name in ['Flap Lid','Clam Shell']:
                self.assertGreater(self.lua.eval('#'+state+'.esm.tracks['+json.dumps(name)+'].differences'),0)
            self.assertIsNone(self.lua.eval(state+'.esm.tracks["Control radar"].differences'))
        self.assertEqual(self.report('Bravo')['tdoaUsed'],2)
    def test_mutual_requests_use_one_slot_each_and_release_removes_timing_flag(self):
        self.lua.execute('jet.z=-20000; wing.z=20000; sampleTracks(102)')
        self.cmd('esm_tdoa1',self.tid())
        self.cmd('esm_tdoa1',self.tid(state='peer'),'Bravo')
        self.lua.execute('for t=104,132,2 do jet.x=(t-100)*220; wing.x=jet.x; sampleTracks(t) end')
        self.assertEqual(self.report()['tdoaUsed'],1)
        self.assertEqual(self.report('Bravo')['tdoaUsed'],1)
        self.cmd('esm_focus',self.tid())
        self.cmd('esm_tdoa1','NONE')
        self.assertFalse(self.report()['focus']['tdoa'])

    def test_slot_cleanup_on_sharing_off_pilot_and_radar_replacement(self):
        for change in ['jet.pilot="Replacement"','jet.id=999','a.id=999','jet.pilot=nil']:
            with self.subTest(change=change):
                self.setUp(); self.cmd('esm_tdoa1',self.tid()); self.lua.execute('sampleTracks(102)')
                self.lua.execute(change+'; sampleTracks(104)')
                self.assertEqual(self.report('Bravo')['tdoaUsed'],0)
        self.setUp(); self.cmd('esm_tdoa1',self.tid()); self.lua.execute('sampleTracks(102)')
        self.cmd('esm_share','OFF'); self.lua.execute('sampleTracks(104)')
        self.assertEqual(self.report('Bravo')['tdoaUsed'],0)
    def test_shared_slots_identify_requester_and_map_metadata(self):
        self.lua.execute("jet.getCallsign=function() return 'Enfield11' end; jet.z=-20000; wing.z=20000; sampleTracks(102)")
        self.cmd('esm_tdoa1',self.tid())
        self.lua.execute('sampleTracks(104)')
        borrowed=self.report('Bravo')['tdoaSlots'][0]
        self.assertEqual(borrowed['sharedBy'],'Enfield11')
        self.assertEqual(borrowed['kind'],'PARTNER')
        contact=next(c for c in json.loads(self.api.map('Bravo'))['contacts'] if c['name']=='Flap Lid')
        self.assertEqual(contact['track']['sharedBy'],'Enfield11')
        self.assertEqual(contact['track']['tdoaRole'],'PARTNER')
        self.lua.execute("jet.getCallsign=function() error('unavailable') end")
        self.assertEqual(self.report('Bravo')['tdoaSlots'][0]['sharedBy'],'Alpha')
        self.lua.execute("jet.pilot='Replacement'")
        self.assertNotIn('sharedBy',self.report('Bravo')['tdoaSlots'][0])
    def test_threat_categories_match_jammer_choices_and_rank_admission(self):
        self.lua.execute("naval=unit('ZZ Naval',92,group('Naval',3,1)); for i=1,10 do unit('Extra '..i,110+i,battery) end; sampleTracks(102)")
        self.assertEqual(self.lua.eval('state.esm.tracks["ZZ Naval"].effort'),0)
        for category in ['ALL','EWR','SAM','SHORAD','SEA','OTHER']:
            self.cmd('esm_plan',category)
            self.assertEqual(self.report()['plan'],category)
        self.cmd('esm_plan','SEA'); self.lua.execute('sampleTracks(104)')
        self.assertEqual(self.lua.eval('state.esm.tracks["ZZ Naval"].category'),'SEA')
        self.assertEqual(self.lua.eval('state.esm.tracks["ZZ Naval"].effort'),1)
        self.assertEqual(self.report()['activeCount'],5)

    def test_watchlist_atomic_apply_paging_and_wrong_track_ids(self):
        self.cmd('esm_watch_set',self.tid())
        self.assertEqual(len(self.report()['watch']),1)
        self.cmd('esm_watch_set','T999999',ok=False)
        self.assertEqual(len(self.report()['watch']),1)
        self.cmd('esm_focus1','T999999',ok=False)
        self.lua.execute("for i=1,25 do unit('Radar '..i,100+i,battery) end; sampleTracks(102)")
        self.cmd('esm_page','2')
        self.assertEqual(self.report()['choicesPage'],2)
        self.assertEqual(len(self.report()['options']),8)
        self.assertLessEqual(len(self.api.status('Alpha').encode()),3800)
    def test_hold_and_drop_retain_aging_semantics_without_changing_jammer(self):
        self.cmd('esm_focus',self.tid()); self.cmd('esm_memory','HOLD')
        self.lua.execute('a.radar=false; sampleTracks(800)')
        self.assertTrue(self.report()['focus']['held'])
        self.assertGreater(self.report()['focus']['age'],600)
        self.cmd('esm_memory','DROP')
        self.assertIsNone(self.lua.eval('state.esm.tracks["Flap Lid"]'))
        self.assertFalse(self.lua.eval('state.xmit'))
        self.assertEqual(len(self.lua.globals().calls),0)

if __name__=='__main__': unittest.main()
