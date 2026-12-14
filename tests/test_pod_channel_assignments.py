"""Per-channel authority, routing and actual Lua widget workflows."""
import copy
import json
import unittest

import test_new_jamming as mission_fixture
import test_native_panel_lua as panel_fixture


class PodChannelMissionTests(unittest.TestCase):
    setUp = mission_fixture.NewJammingTests.setUp
    execute = mission_fixture.NewJammingTests.execute
    value = mission_fixture.NewJammingTests.value

    def command(self, value):
        return json.loads(self.lua.globals().GROWLER_AEA_VR_API.command('Alpha', 'pod_target', value))

    def test_explicit_slots_replace_and_clear_only_the_chosen_channel(self):
        self.execute('qualify(a,3); qualify(b,3); qualify(c,3)')
        self.assertTrue(self.command('P3:1:T11')['ok'])
        self.assertTrue(self.command('P3:2:T12')['ok'])
        self.execute('attackTick()')
        self.assertFalse(self.value('a.radar or b.radar'))
        self.assertTrue(self.command('P3:2:T14')['ok'])
        self.assertFalse(self.value('a.radar'))
        self.assertTrue(self.value('b.radar'))
        self.execute('attackTick()')
        self.assertFalse(self.value('c.radar'))
        status=json.loads(self.lua.globals().GROWLER_AEA_VR_API.status('Alpha'))
        channels=status['jammingPods'][0]['channels']
        self.assertEqual([ch[0] for ch in channels], ['T11','T14'])
        self.assertEqual([ch[2] for ch in channels], ['JAMMED','JAMMED'])
        self.assertTrue(self.command('P3:1:NONE')['ok'])
        self.assertTrue(self.value('a.radar'))
        self.assertFalse(self.value('c.radar'))
        self.execute('attackTick()')
        self.assertTrue(self.value('a.radar'))
        self.assertIsNone(self.value('state.manualTargets[a.name]'))

    def test_no_optimistic_assignment_or_mutation_on_invalid_selection(self):
        self.execute('qualify(a,3); qualify(b,3); qualify(c,2)')
        self.assertTrue(self.command('P3:1:T11')['ok'])
        for value in ['P3:2:T11','P3:2:T14','P3:2:T999','P6:1:T12','P3:3:T12',
                      'P3:2:T11);error("bad")']:
            self.assertFalse(self.command(value)['ok'], value)
            self.assertEqual(self.value('state.jammingPods[1].picks[1].trackId'), 'T11')
            self.assertEqual(self.value('#state.manualOrder'), 1)
        self.execute('state.esm.tracks[b.name].lastObserved=90')
        self.assertFalse(self.command('P3:2:T12')['ok'])

    def test_band_capacity_guard_and_replaced_track_are_revalidated(self):
        self.execute("qualify(a,4); state.jammingPods[1].band='C'")
        self.assertFalse(self.command('P3:1:T11')['ok'])
        self.execute("state.jammingPods[1].band='X'; attack.command(state,'pod_mode','P3:DECEPTION',now)")
        self.assertFalse(self.command('P3:2:T11')['ok'])
        self.execute("attack.command(state,'pod_role','P3:PROTECT',now)")
        self.assertFalse(self.command('P3:1:T11')['ok'])
        self.execute("attack.command(state,'pod_role','P3:ATTACK',now); a.id=999")
        self.assertFalse(self.command('P3:1:T11')['ok'])

    def test_pin_never_follows_a_rebuilt_receiver_track(self):
        self.execute('qualify(a,3)')
        self.assertTrue(self.command('P3:1:T11')['ok'])
        self.execute("state.esm.tracks[a.name].id='T999'; attackTick()")
        self.assertTrue(self.value('a.radar'))
        status=json.loads(self.lua.globals().GROWLER_AEA_VR_API.status('Alpha'))
        self.assertEqual(status['jammingPods'][0]['channels'][0][2], 'TARGET LOST')

    def test_capacity_loss_and_foreign_receiver_never_redirect_a_pin(self):
        self.execute('qualify(a,4); qualify(b,4); qualify(c,4,peer)')
        self.assertFalse(self.command('P3:1:T14')['ok'])
        self.assertTrue(self.command('P3:1:T11')['ok'])
        self.assertTrue(self.command('P3:2:T12')['ok'])
        self.execute("attack.command(state,'pod_mode','P3:DECEPTION',now)")
        self.assertIsNone(self.value('state.jammingPods[1].picks[2]'))
        self.assertIsNone(self.value('state.manualTargets[b.name]'))
        self.assertEqual(self.value('state.jammingPods[1].picks[1].trackId'),'T11')

    def test_global_clear_and_f10_use_the_same_channel_state(self):
        self.execute('qualify(a,3); attack.addChannelMenus(jet,state,1); menus["T11 Flap Lid Q3"]()')
        self.assertEqual(self.value('state.jammingPods[1].picks[2].trackId'),'T11')
        result=json.loads(self.lua.globals().GROWLER_AEA_VR_API.command('Alpha','clear_targets',''))
        self.assertTrue(result['ok'])
        self.execute('attackTick()')
        self.assertTrue(self.value('a.radar'))

    def test_stale_occupant_or_live_jettison_cannot_change_channel(self):
        self.execute("qualify(a,3); jet.getDrawArgumentValue=function() return 0 end")
        self.assertFalse(self.command('P3:1:T11')['ok'])
        self.assertEqual(self.value('#state.jammingPods'),0)
        self.execute("jet.getDrawArgumentValue=nil; jet.pilot='Replacement'")
        self.assertFalse(self.value("attack.select(jet,state,'P3:1:T11',now)" )[0])


class PodChannelWidgetTests(unittest.TestCase):
    def setUp(self):
        self.ui=panel_fixture.NativePanelLuaTests(); self.ui.setUp()
        self.lua=self.ui.lua
        self.status=self.ui.jamming_status()
        self.status.update(missionGeneration='m1',slotId='21',unit='Growler')
        self.status['jammingPods'][0]['channels']=[['T11','Flap Lid','JAMMED',4,0,24],['T12','Clam Shell','REACQ',4,0,31]]
        self.targets=[dict(name='Hawk',displayName='Hawk TR',band='X',jamSupported=True,
                          track=dict(id='T13',state='FRESH',quality=4,age=0,rangeNm=28)),
                      dict(name='Bird',displayName='Big Bird',band='L_S',jamSupported=True,
                          track=dict(id='T17',state='FRESH',quality=5,age=0))]
        self.lua.execute('''
          function channel(id)
            for _,w in ipairs(widgets) do if w._growlerPodChannel==id then return w end end
            error('Channel missing: '..id)
          end
          function choice(id)
            for _,w in ipairs(widgets) do if w._growlerTrack==id and w.visible then return w end end
            error('Choice missing: '..id)
          end
        ''')

    def show(self, status=None, ready=True):
        self.ui.update(status=status or self.status,targets=self.targets,ready=ready)
        self.lua.execute("window.hotkey(); findButton('OPERATE').click()")

    def test_click_channel_opens_picker_then_waits_for_server_confirmation(self):
        self.show()
        self.lua.execute("channel('P3:2').click()")
        self.assertTrue(self.lua.eval("choice('T13').enabled"))
        self.assertFalse(self.lua.eval("choice('T17').enabled"))
        self.lua.execute("choice('T13').click()")
        self.assertEqual((self.ui.requests[-1]['action'],self.ui.requests[-1]['value']),('pod_target','P3:2:T13'))
        self.assertIn('Clam Shell',self.lua.eval("channel('P3:2').text"))
        self.assertFalse(self.lua.eval("channel('P3:1').enabled"))
        updated=copy.deepcopy(self.status); updated['jammingPods'][0]['channels'][1]=['T13','Hawk TR','STANDBY',4,0,28]
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.ui.update(status=updated,targets=self.targets)
        self.assertIn('Hawk TR',self.lua.eval("channel('P3:2').text"))
        self.assertTrue(self.lua.eval("channel('P3:1').enabled"))

    def test_picker_closes_on_context_band_rearm_page_pause_and_transfer_changes(self):
        for change in ['slot','band','inventory','page','pause','transfer','stale']:
            with self.subTest(change=change):
                self.setUp(); self.show(); self.lua.execute("channel('P3:2').click()")
                updated=copy.deepcopy(self.status)
                if change=='slot': updated['slotId']='22'
                elif change=='band': updated['jammingPods'][0]['band']='C'
                elif change=='inventory': updated['jammingPods']=updated['jammingPods'][1:]
                self.lua.execute('now=now+.3; hook.onSimulationFrame()')
                if change=='page': self.lua.execute("findButton('HSD').click()")
                elif change=='pause': self.lua.execute('hook.onSimulationPause()')
                else: self.ui.update(status=updated,targets=self.targets,ready=change!='stale',
                                    jet=dict(available=True,busy=True,message='Transfer') if change=='transfer' else None)
                self.assertFalse(any(w['visible'] and w['text']=='CLEAR CHANNEL' for _,w in self.lua.globals().widgets.items()))

    def test_two_three_and_zero_pod_layouts_hide_legacy_cards_and_resize(self):
        self.status['jammingPods']=[self.status['jammingPods'][0],self.status['jammingPods'][2]]
        self.show()
        self.assertEqual(self.lua.eval('window.height'),556)
        self.assertFalse(any(w['visible'] and w['text']=='3 | NO TARGET' for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('HSD').click()")
        self.assertEqual(self.lua.eval('window.height'),694)
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.ui.update(status=self.ui.jamming_status(),targets=self.targets)
        self.lua.execute("findButton('OPERATE').click()")
        self.assertEqual(self.lua.eval('window.height'),666)
        self.lua.execute('window:setSize(396,400)')
        self.assertEqual(self.lua.eval('window.width'),396)
        self.assertEqual(self.lua.eval('window.height'),400)

    def test_compact_pages_reuse_header_space_across_resizes(self):
        self.show()
        for width in (660,396,660):
            self.lua.execute(f"window:setSize({width},window.height)")
            for tab,button,top in [('HSD','FIT',104),('EMITTERS','FILTER: ALL',148),('ESM','SETUP',138),('CONFIGURE','1x ALQ-99',131)]:
                self.lua.execute(f"findButton('{tab}').click()")
                self.assertEqual(self.lua.eval('window.height'),round(694*width/660))
                self.assertEqual(self.lua.eval(f"findButton('{tab}').bounds.y"),round(68*width/660))
                y=self.lua.eval(f"findButton('{button}').bounds.y")
                self.assertEqual(y,round(top*width/660),tab)

    def test_guard_countdown_on_independent_channels(self):
        self.status['jammingPods'][2].update(capacity=2,channels=[['','','RECHARGE 10s'],['','','READY']])
        self.show()
        self.assertIn('RECHARGE 10s',self.lua.eval("channel('P9:1').text"))
        self.assertIn('READY',self.lua.eval("channel('P9:2').text"))

    def test_guard_click_is_read_only_and_assignment_requires_capabilities(self):
        self.show()
        before=len(self.ui.requests)
        self.lua.execute("channel('P9:1').click()")
        self.assertEqual(len(self.ui.requests),before)
        self.assertFalse(any(w['visible'] and w['text']=='CLEAR CHANNEL' for _,w in self.lua.globals().widgets.items()))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.status['podAssignmentTransportVersion']=0
        self.ui.update(status=self.status,targets=self.targets)
        self.assertFalse(self.lua.eval("channel('P3:2').enabled"))

    def test_clear_and_timeout_never_resend_a_dispatched_set(self):
        self.show(); self.lua.execute("channel('P3:2').click(); findButton('CLEAR CHANNEL').click()")
        self.assertEqual(self.ui.requests[-1]['value'],'P3:2:NONE')
        before=sum(r.get('kind')=='set' for r in self.ui.requests)
        self.lua.execute('now=now+6; hook.onSimulationFrame(); hook.onSimulationFrame()')
        self.assertEqual(sum(r.get('kind')=='set' for r in self.ui.requests),before)


if __name__=='__main__':
    unittest.main()
