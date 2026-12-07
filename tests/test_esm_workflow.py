"""Observation events, stable objectives and request ownership/lifecycle."""
import json
import unittest

import test_esm_settings as settings_fixture


class ESMWorkflowTests(unittest.TestCase):
    setUp=settings_fixture.ESMSettingsTests.setUp
    cmd=settings_fixture.ESMSettingsTests.cmd
    report=settings_fixture.ESMSettingsTests.report
    tid=settings_fixture.ESMSettingsTests.tid
    def events(self, pilot='Alpha'):
        self.cmd('esm_events','1',pilot)
        return self.report(pilot).get('events', [])

    def focus(self):
        self.cmd('esm_focus',self.tid())

    def quality(self, quality, at, state='state'):
        radius={2:5000,3:800,4:200,5:50}[quality]
        progress={2:30,3:100,4:200,5:1000}[quality]
        self.lua.execute(f'''now={at}; local tr={state}.esm.tracks['Flap Lid']
          tr.lastObserved=now; tr.positionReady=true; tr.localSeconds={progress}; tr.localWallSeconds={progress}
          tr.fitTime=now; tr.estimate={{n=50000,e=1000,nn={radius}^2/5.991,ee=50^2/5.991,ne=0,
            geometry=80,looks=12,tdoaCount=0}}; esmService.update({state},now)''')

    def kinds(self, state='state'):
        return [v[3] for v in self.lua.eval(state+'.esm.events').values()]

    def test_activity_is_observation_based_and_does_not_need_ui_polling(self):
        initial=self.kinds().count('NEW_EMITTER')
        self.lua.execute('sampleTracks(102); a.radar=false; sampleTracks(104); sampleTracks(120)')
        self.assertEqual(self.kinds().count('NEW_EMITTER'),initial)
        self.assertEqual(self.kinds().count('TRANSMISSION_LOST'),1)
        self.lua.execute('sampleTracks(122); a.radar=true; sampleTracks(124); sampleTracks(126)')
        self.assertEqual(self.kinds().count('REACQUIRED'),1)
        self.assertFalse(any('DESTROY' in k for k in self.kinds()))
        self.assertFalse(self.lua.eval('state.xmit'))
        self.assertEqual(len(self.lua.globals().calls),0)

    def test_silence_retains_estimate_and_uncertainty_grows(self):
        self.quality(4,110)
        self.lua.execute("now=130; esmService.update(state,now)")
        self.focus()
        f=self.report()['focus']
        self.assertGreater(f['majorM'],200)
        self.assertLessEqual(f['quality'],3)
        self.assertIsNotNone(self.lua.eval('state.esm.tracks["Flap Lid"].estimate'))

    def test_relocation_uses_sustained_measurement_residual_not_truth(self):
        self.quality(3,110)
        self.lua.execute('''a.getPoint=function() error('No truth inspection for relocation') end
          local tr=state.esm.tracks['Flap Lid']
          for t=112,116,2 do tracker.observe(tr,{n=0,e=0,angle=1.5,sigma=.001,time=t,
            sensor='TEST',epoch='one',effort=1},true) end
          now=116; esmService.update(state,now); esmService.update(state,now)''')
        self.assertEqual(self.kinds().count('POSSIBLE_RELOCATION'),1)
        self.assertIsNone(self.lua.eval('state.esm.tracks["Flap Lid"].estimate'))

    def test_one_outlier_and_unlocated_contact_do_not_report_relocation(self):
        self.quality(3,110)
        self.lua.execute('''local tr=state.esm.tracks['Flap Lid']; tracker.observe(tr,
          {n=0,e=0,angle=1.5,sigma=.001,time=112,sensor='TEST',epoch='one'},true)
          esmService.update(state,112)''')
        self.assertNotIn('POSSIBLE_RELOCATION',self.kinds())

    def test_fix_ready_requires_six_continuous_seconds_and_does_not_chatter(self):
        self.focus()
        for at in (110,112,114): self.quality(4,at)
        self.assertNotIn('FIX_READY',self.kinds())
        self.quality(3,116)
        for at in (118,120,122): self.quality(4,at)
        self.assertNotIn('FIX_READY',self.kinds())
        self.quality(4,124)
        self.assertEqual(self.kinds().count('FIX_READY'),1)
        self.quality(3,126); self.quality(4,128); self.quality(4,140)
        self.assertEqual(self.kinds().count('FIX_READY'),1)
        notification=self.report()['notification']
        self.assertEqual(notification[3],self.tid())
        self.assertEqual(notification[5],4)

    def test_long_sampling_gap_cannot_satisfy_stability(self):
        self.focus(); self.quality(4,110); self.quality(4,120)
        self.assertNotIn('FIX_READY',self.kinds())

    def test_alert_scope_off_and_all(self):
        self.cmd('esm_alerts','OFF'); self.focus()
        for at in range(110,118,2): self.quality(4,at)
        self.assertNotIn('notification',self.report())
        self.assertIn('FIX_READY',self.kinds())
        self.setUp(); self.cmd('esm_alerts','ALL')
        for at in range(110,118,2): self.quality(4,at)
        self.assertIn('notification',self.report())

    def test_history_is_bounded_paged_and_scoped_to_receiver_identity(self):
        self.lua.execute('''for t=1,40 do esmService.event(state,state.esm.tracks['Flap Lid'],
          'REACQUIRED',100+t) end''')
        self.assertEqual(len(self.lua.eval('state.esm.events')),32)
        first=self.events(); self.assertEqual(len(first),4)
        self.cmd('esm_events','8'); last=self.report()['events']
        self.assertGreater(first[-1][0],last[0][0])
        self.assertLessEqual(len(self.api.status('Alpha').encode()),3800)
        epoch=self.report()['eventEpoch']
        self.lua.execute("jet.pilot='Replacement'; sampleTracks(150)")
        replacement=self.report('Replacement')
        self.assertNotEqual(epoch,replacement['eventEpoch'])
        self.assertLess(replacement['eventTotal'],32)

    def test_tdoa_captures_goal_and_completion_holds_until_explicit_release(self):
        self.cmd('esm_goal','Q3'); self.cmd('esm_tdoa1',self.tid())
        request=self.report()['tdoaSlots'][0]['requestId']
        self.lua.execute('sampleTracks(102)')
        self.cmd('esm_goal','Q4')
        for at in range(110,118,2): self.quality(3,at)
        slot=self.report()['tdoaSlots'][0]
        self.assertEqual(slot['goal'],3)
        self.assertEqual(slot['completed'],116)
        self.assertEqual(self.report('Bravo')['tdoaUsed'],1)
        self.cmd('esm_tdoa_finish',request+':HOLD')
        self.assertIn('HOLDING',self.report()['tdoaSlots'][0]['status'])
        self.cmd('esm_tdoa_finish',request+':RELEASE')
        self.assertEqual(self.report()['tdoaUsed'],0)
        self.assertEqual(self.report('Bravo')['tdoaUsed'],0)
        self.assertEqual(self.report()['completedFix']['at'],116)

    def test_auto_release_frees_matching_borrowed_slots_and_preserves_snapshot(self):
        self.cmd('esm_auto_release','ON'); self.cmd('esm_tdoa1',self.tid())
        self.lua.execute('sampleTracks(102)')
        for at in range(110,118,2): self.quality(4,at)
        self.assertEqual(self.report()['tdoaUsed'],0)
        self.assertEqual(self.report('Bravo')['tdoaUsed'],0)
        snapshot=self.report()['completedFix']
        self.assertEqual(snapshot['majorM'],200)
        self.lua.execute('now=140; esmService.update(state,now)')
        self.assertEqual(self.report()['completedFix'],snapshot)
        self.assertIn('FIX_READY',self.kinds('peer'))

    def test_partner_cannot_finish_owner_request_and_stale_request_is_rejected(self):
        self.cmd('esm_tdoa1',self.tid()); request=self.report()['tdoaSlots'][0]['requestId']
        self.lua.execute('sampleTracks(102)')
        self.cmd('esm_tdoa_finish',request+':RELEASE','Bravo',ok=False)
        self.cmd('esm_tdoa_finish',request+':HOLD',ok=False)
        self.cmd('esm_tdoa1','NONE'); self.cmd('esm_tdoa1',self.tid())
        self.cmd('esm_tdoa_finish',request+':RELEASE',ok=False)
        self.assertEqual(self.report()['tdoaUsed'],1)

    def test_request_expiry_is_not_extended_by_hold(self):
        self.cmd('esm_tdoa1',self.tid()); self.lua.execute('sampleTracks(102)')
        for at in range(110,118,2): self.quality(4,at)
        request=self.report()['tdoaSlots'][0]['requestId']
        self.cmd('esm_tdoa_finish',request+':HOLD')
        self.lua.execute('sampleTracks(402)')
        self.assertEqual(self.report()['tdoaUsed'],0)
        self.assertEqual(self.report('Bravo')['tdoaUsed'],0)

    def test_partner_guidance_reports_measured_geometry_and_holds_recommendation(self):
        self.focus()
        self.lua.execute('jet.z=-20000; wing.z=20000; sampleTracks(102); sampleTracks(104); sampleTracks(106)')
        status=self.report()['focus']['guidance']
        self.assertEqual(status['status'],'GEOMETRY GOOD')
        self.lua.execute('wing.z=jet.z+1000; sampleTracks(108); sampleTracks(110)')
        self.assertEqual(self.report()['focus']['guidance']['status'],'GEOMETRY GOOD')
        self.lua.execute('sampleTracks(112)')
        self.assertEqual(self.report()['focus']['guidance']['status'],'INCREASE SEPARATION')
        self.lua.execute('wing.pilot=nil; sampleTracks(114)')
        self.assertEqual(self.report()['focus']['guidance']['status'],'LOCAL BASELINE')

    def test_guidance_distinguishes_range_angle_and_missing_observations(self):
        self.focus()
        self.lua.execute('wing.z=300000; sampleTracks(102); sampleTracks(104); sampleTracks(106); sampleTracks(108)')
        self.assertEqual(self.report()['focus']['guidance']['status'],'PARTNER NOT OBSERVING')
        # A receiver 70 NM away can still hear a radar halfway between them.
        self.lua.execute('jet.z=-65000; wing.z=65000; sampleTracks(110); sampleTracks(112); sampleTracks(114)')
        self.assertEqual(self.report()['focus']['guidance']['status'],'REDUCE SEPARATION')
        self.lua.execute('jet.x=0; jet.z=0; wing.x=-40000; wing.z=0; sampleTracks(116); sampleTracks(118); sampleTracks(120)')
        self.assertEqual(self.report()['focus']['guidance']['status'],'IMPROVE CROSSING ANGLE')

    def test_dense_choices_remain_accessible_with_notification_and_completed_jobs(self):
        self.lua.execute('''for i=1,29 do unit('Extra '..i,100+i,battery,string.rep('L',75)..i) end; sampleTracks(102)''')
        self.focus(); self.cmd('esm_tdoa1',self.tid()); self.cmd('esm_tdoa2',self.tid('Clam Shell'))
        ids=[t.id for t in self.lua.eval('state.esm.tracks').values() if t.typeName.startswith('L')][:8]
        self.cmd('esm_watch_set',','.join(ids))
        for at in range(110,118,2): self.quality(4,at)
        seen=set()
        for page in range(1,9):
            self.cmd('esm_page',str(page)); report=self.report()
            self.assertNotIn('optionsOmitted',report)
            self.assertLessEqual(len(self.api.status('Alpha').encode()),3800)
            seen.update(t['id'] for t in report['options'])
        self.assertEqual(len(seen),32)

    def test_pod_status_stays_bounded_with_long_selections_and_completed_esm_jobs(self):
        self.focus()
        self.cmd('esm_tdoa1', self.tid())
        self.cmd('esm_tdoa2', self.tid('Clam Shell'))
        for at in range(110, 118, 2):
            self.quality(4, at)
        self.lua.execute('''
          state.manualTargets={}; state.manualOrder={}; state.jammedSams={}
          for i=1,6 do
            local name=string.rep('Long radar ',23)..i
            state.manualTargets[name]=true; state.manualOrder[i]=name
            state.jammedSams[i]=name..' 090 30nm JAMMED 30s'
          end
        ''')
        expected = list(self.lua.eval('state.manualOrder').values())
        raw = self.api.status('Alpha')
        status = json.loads(raw)
        self.assertLessEqual(len(raw.encode()), 3800)
        self.assertEqual(status['selectedTargets'], expected)
        self.assertEqual(len(status['jammingPods']), 3)
        self.assertEqual(status['esm']['tdoaUsed'], 2)
        self.assertEqual(len(status['esm']['tdoaSlots']), 2)
        self.assertGreater(status['jamReportsOmitted'], 0)
        # Trimming presentation never mutates authoritative runtime reports.
        self.assertEqual(self.lua.eval('#state.jammedSams'), 6)

    def test_cooperative_steering_increases_separation_and_is_exported_to_hsd(self):
        import math
        self.focus()
        self.lua.execute('jet.z=0; wing.z=1000; sampleTracks(102); sampleTracks(104); sampleTracks(106)')
        self.quality(3,110)
        guidance=self.report()['focus']['guidance']
        angle=math.radians(guidance['headingDeg'])
        projected=math.hypot(2*1852*math.cos(angle),2*1852*math.sin(angle)-1000)
        self.assertGreater(projected,1000)
        contact=next(c for c in json.loads(self.api.map('Alpha'))['contacts'] if c['track']['id']==self.tid())
        self.assertEqual(contact['track']['guidance']['headingDeg'],guidance['headingDeg'])

    def test_auto_release_does_not_cancel_an_independent_request(self):
        self.cmd('esm_auto_release','ON'); self.cmd('esm_tdoa1',self.tid())
        self.cmd('esm_tdoa1',self.tid(state='peer'),'Bravo')
        self.lua.execute('sampleTracks(102)')
        request=self.report('Bravo')['tdoaSlots'][0]['requestId']
        for at in range(110,118,2): self.quality(4,at)
        self.assertEqual(self.report('Bravo')['tdoaSlots'][0]['requestId'],request)
        self.assertEqual(self.report('Bravo')['tdoaSlots'][0]['kind'],'OWN')

    def test_fix_ready_unit_message_works_without_panel_or_audio(self):
        self.lua.execute('messages={}; trigger.action.outTextForUnit=function(id,text,seconds) messages[#messages+1]={id,text,seconds} end')
        self.focus()
        for at in range(110,118,2): self.quality(4,at)
        messages=list(self.lua.globals().messages.values())
        fixes=[m for m in messages if 'FIX READY' in m[2]]
        self.assertEqual(len(fixes),1)
        self.assertEqual(fixes[0][1],21)
        self.assertEqual(fixes[0][3],6)

    def test_partner_local_and_shared_fix_completion_in_same_cycle_is_one_event(self):
        self.cmd('esm_tdoa1',self.tid()); self.cmd('esm_focus',self.tid(state='peer'),'Bravo')
        self.lua.execute('sampleTracks(102)')
        for at in range(110,118,2):
            self.quality(4,at); self.quality(4,at,'peer')
        self.assertEqual(self.kinds('peer').count('FIX_READY'),1)

    def test_f10_history_revalidates_occupant_before_exposing_history(self):
        self.lua.execute('''buildEsmMenu(); jet.pilot='Replacement'
          messages={}; trigger.action.outTextForUnit=function(id,text) messages[#messages+1]=text end
          menus['EVENT PAGE 1']()''')
        text='\n'.join(self.lua.globals().messages.values())
        self.assertNotIn('NEW EMITTER',text)
        self.assertEqual(len(self.lua.eval('state.esm.events')),0)


if __name__=='__main__': unittest.main()
