"""Exercise the complete integrated mission script with a Lua 5.1 DCS fixture."""
import json
from pathlib import Path
import unittest

from lupa.lua51 import LuaRuntime


class RadarJammingTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute('''
          now=100; roll=0; calls={}; errors={}; marks={}; los=true
          math.random=function() return roll end
          timer={getTime=function() return now end,scheduleFunction=function() end}
          env={info=function() end,warning=function() end,
            error=function(e) errors[#errors+1]=e end}
          messages={}; blasts={}
          trigger={action={outTextForUnit=function(id,text) messages[#messages+1]={id=id,text=text} end,
            explosion=function(point,power) blasts[#blasts+1]={point=point,power=power} end,removeMark=function(id) marks[id]=nil end,
            markToGroup=function(id,text,p,g) marks[id]={text=text,x=p.x,group=g} end}}
          menus={}
          missionCommands={removeItemForGroup=function() end,addSubMenuForGroup=function() return 1 end,
            addCommandForGroup=function(g,label,parent,fn) menus[label]=fn end}
          world={event={S_EVENT_SHOT=1},addEventHandler=function(handler) shotHandler=handler end}
          land={isVisible=function() return los end}
          coord={LOtoLL=function(p) return p.x/1852,p.z/1852 end}
          Group={Category={AIRPLANE=0,GROUND=2,SHIP=3}}
          groups={}; units={}
          function group(name,category,side)
            local g={name=name,category=category or 2,side=side or 1,units={}}
            function g:isExist() return true end
            function g:getName() return self.name end
            function g:getID() return 7 end
            function g:getUnits() return self.units end
            function g:getCategory() return self.category end
            function g:getCoalition() return self.side end
            function g:getController() error('radar effects must never use a group controller') end
            groups[name]=g; return g
          end
          function unit(name,id,g,kind,band)
            local u={name=name,id=id,group=g,kind=kind or 'S-300PS 40B6M tr',
              exists=true,active=true,radar=true,x=30*1852,z=0,band=band or 'X'}
            function u:isExist() return self.exists end
            function u:isActive() return self.active end
            function u:getName() return self.name end
            function u:getID() return self.id end
            function u:getLife() return self.exists and 100 or 0 end
            function u:getPlayerName() return self.pilot end
            function u:getCoalition() return self.group.side end
            function u:getGroup() return self.group end
            function u:getPoint() return {x=self.x,y=5000,z=self.z} end
            function u:getPosition() return {x={x=1,y=0,z=0}} end
            function u:getTypeName() return self.kind end
            function u:getDesc() return {typeName=self.kind,attributes={}} end
            function u:hasAttribute(attr)
              return (attr=='SAM TR' and self.band=='X') or (attr=='SAM SR' and self.band=='S')
                or (attr=='EWR' and self.band=='EWR')
            end
            function u:getRadar() return self.radar end
            function u:enableEmission(enabled)
              calls[#calls+1]={name=self.name,enabled=enabled}
              if self.fail then error('unavailable') end
              if self.reject then return false end
              if not self.delayed then self.radar=enabled end
            end
            g.units[#g.units+1]=u; units[name]=u; return u
          end
          battery=group('SA10 battery')
          a=unit('Flap Lid',11,battery)
          b=unit('Clam Shell',12,battery,'S-300PS 40B6MD sr','S')
          launcher=unit('Launcher',13,battery,'S-300PS 5P85C ln','NONE')
          c=unit('Control radar',14,group('Control site'))
          jets=group('Growler flight',0,2)
          jet=unit('[EA-18G]1-1',21,jets,'EA-18G','NONE'); jet.x=0; jet.pilot='Alpha'
          wing=unit('[EA-18G]1-2',22,jets,'EA-18G','NONE'); wing.x=0; wing.pilot='Bravo'
          Unit={getByName=function(name) return units[name] end}
          Group.getByName=function(name) return groups[name] end
          coalition={side={RED=1,BLUE=2},getGroups=function(side,category)
            local out={}
            for _,g in pairs(groups) do
              if g.side==side and g.category==category then out[#out+1]=g end
            end
            return out
          end}
        ''')
        source = Path('dcs/Growler_AEA_Script.lua').read_text(encoding='utf-8')
        self.lua.execute(source + '''
          state=ensureJammerState(jet); peer=ensureJammerState(wing)
          for _,st in ipairs({state,peer}) do
            st.xmit=true; st.loadout='3xALQ99'; st.jamPreset='OFFENSIVE'
            st.targetingMode='MANUAL'; st.dir='FORWARD'; st.band='BOTH'
          end
          function pick(st,name) return manualAddTarget(st,name) end
          -- These effect-backend tests inject a qualified track interface.
          -- test_new_jamming.py restores the real ESM eligibility path.
          realJamSummary=vrJam.summary
          vrJam.summary=function(st,name,time)
            local u=units[name]
            return {quality=3,age=0,state='FRESH',northM=u.x,eastM=u.z},
              {id='TEST:'..name,lastObserved=time,object=u,unitId=tostring(u.id)}
          end
          attack=vrJam; heat=updateHeat; refresh=refreshJammerLoadout
          function run(st,u) runJamming(now,u or jet,st or state) end
          function service(t) now=t; serviceTargets(t) end
          function target(name) return AEA.targets[name] end
          function remove(name) manualRemoveTarget(state,name) end
          function status() return vrStatus('Alpha') end
          function targets() return vrTargets('Alpha') end
          function snapshot() return vrMap('Alpha') end
          tracker=vrTracks
          esmService=vrEsm
          testJammers=AEA.jammers
          function showStatus(st,u) pushStatus(st,u,true); heartbeat(st,u) end
          function sampleTracks(t) now=t; vrTracks.service(nil,t) end
          function command(action,value) return vrCommand('Alpha',action,value) end
          function dlink() return vrDlink('Bravo','FLIGHT') end
          function mapCount() local n=0 for _ in pairs(AEA.targets) do n=n+1 end return n end
          function rebuildMenu() state.targetingRootMenu=1; rebuildManualTargetMenu(jet,state) end
          function buildEsmMenu() vrEsmMenu(jet,state,1) end
          function buildAllMenus() buildMenusForUnit(jet,state); state.menusBuilt=true end
          function missiles() return AEA.trackedMissiles end
        ''')

    def execute(self, code):
        return self.lua.execute(code)

    def value(self, code):
        return self.lua.eval(code)

    def test_selected_radar_only_leaves_peers_launchers_and_missiles_alone(self):
        self.execute("missiles()[1]={launcherGroup='SA10 battery',missile={destroy=function() error('deleted') end}}; pick(state,'Flap Lid'); run()")
        self.assertFalse(self.value('a.radar'))
        self.assertTrue(self.value('b.radar and launcher.radar and c.radar'))
        self.assertEqual(self.value('#calls'), 1)
        self.assertEqual(self.value("target('Flap Lid').state"), 'JAMMED')
        self.assertEqual(self.value("#errors"), 0)
        self.assertIsNotNone(self.value('missiles()[1]'))

    def test_two_radars_in_same_group_have_distinct_rolls_and_timers(self):
        self.execute("pick(state,'Flap Lid'); pick(state,'Clam Shell'); run();")
        self.assertFalse(self.value('a.radar or b.radar'))
        self.execute("target('Flap Lid').jamUntil=101; target('Clam Shell').jamUntil=110; service(102)")
        self.assertTrue(self.value('a.radar'))
        self.assertFalse(self.value('b.radar'))
        self.assertEqual(self.value("target('Flap Lid').state"), 'WINDOW')
        self.assertEqual(self.value("target('Clam Shell').state"), 'JAMMED')

    def test_band_match_is_evaluated_per_radar(self):
        self.execute("b.kind='S-300PS 64H6E sr'; pick(state,'Flap Lid'); pick(state,'Clam Shell'); state.jammingPods[2].band='VHF_UHF'; run()")
        self.assertFalse(self.value('a.radar'))
        self.assertTrue(self.value('b.radar'))

    def test_failed_roll_and_reacquisition_are_per_radar(self):
        self.execute("pick(state,'Flap Lid'); roll=1; run(); roll=0; run()")
        self.assertTrue(self.value('a.radar'))
        self.assertEqual(self.value('#calls'), 0)
        self.execute("service(200); run()")
        self.assertFalse(self.value('a.radar'))

    def test_one_barrage_pod_has_two_channels_and_rejects_battery_name(self):
        self.execute("state.loadout='1xALQ99'; assert(pick(state,'Flap Lid')); assert(pick(state,'Clam Shell')); assert(not pick(state,'Control radar')); run()")
        self.assertFalse(self.value('a.radar'))
        self.assertFalse(self.value('b.radar'))
        self.assertFalse(json.loads(self.lua.globals().command('target','SA10 battery'))['ok'])

    def test_removing_one_pick_retains_other_radars_and_their_order(self):
        self.execute("pick(state,'Flap Lid'); pick(state,'Clam Shell'); run(); remove('Flap Lid'); run()")
        self.assertTrue(self.value('a.radar'))
        self.assertFalse(self.value('b.radar'))
        self.assertEqual(self.value('state.manualOrder[1]'), 'Clam Shell')

    def test_tx_off_and_pilot_departure_restore_owned_radar(self):
        for change in ("state.xmit=false", "jet.pilot=nil", "jet.pilot='Replacement'", "jet.exists=false", "jet.id=99"):
            with self.subTest(change=change):
                self.setUp()
                self.execute("pick(state,'Flap Lid'); run(); " + change + '; service(101)')
                self.assertTrue(self.value('a.radar'))

    def test_channel_loss_range_los_and_inactive_radar_restore(self):
        for change in ("state.jamPreset='DEFENSIVE'", "a.x=300*1852", "los=false", "a.active=false", "battery.side=2"):
            with self.subTest(change=change):
                self.setUp()
                self.execute("pick(state,'Flap Lid'); run(); " + change + '; run()')
                self.assertTrue(self.value('a.radar'))

    def test_burnthrough_releases_only_that_radar(self):
        self.execute("pick(state,'Flap Lid'); pick(state,'Clam Shell'); run(); a.x=1852; run()")
        self.assertTrue(self.value('a.radar'))
        self.assertFalse(self.value('b.radar'))

    def test_other_pilot_never_restores_the_owner_hold(self):
        self.execute("pick(state,'Flap Lid'); pick(peer,'Flap Lid'); run(); run(peer,wing); peer.xmit=false; service(101)")
        self.assertFalse(self.value('a.radar'))
        self.assertEqual(self.value('#calls'), 1)
        self.execute('state.xmit=false; service(102)')
        self.assertTrue(self.value('a.radar'))
        self.assertEqual(self.value('#calls'), 2)

    def test_failed_restore_is_retained_and_retried_without_rejamming(self):
        self.execute("pick(state,'Flap Lid'); run(); a.fail=true; state.xmit=false; service(101)")
        self.assertEqual(self.value("target('Flap Lid').state"), 'RELEASING')
        self.assertTrue(self.value("target('Flap Lid').ownsEmission"))
        self.execute('a.fail=false; service(102)')
        self.assertTrue(self.value('a.radar'))
        self.assertIsNone(self.value("target('Flap Lid')"))

    def test_destroyed_radar_and_replacement_are_never_reenabled(self):
        self.execute("pick(state,'Flap Lid'); run(); a.exists=false; replacement=unit('Flap Lid',99,battery); replacement.radar=false; service(101)")
        self.assertFalse(self.value('replacement.radar'))
        self.assertEqual(self.value('#calls'), 1)
        self.assertIsNone(self.value("target('Flap Lid')"))

    def test_unsupported_emission_does_not_claim_success_or_fallback_to_group(self):
        for change in ('a.enableEmission=nil', 'a.fail=true', 'a.reject=true'):
            with self.subTest(change=change):
                self.setUp()
                self.execute("pick(state,'Flap Lid'); " + change + '; run()')
                self.assertTrue(self.value('a.radar'))
                self.assertEqual(self.value("target('Flap Lid').state"), 'UNAVAILABLE')
                self.assertIn('UNAVAILABLE', self.value('state.jammedSams[1]'))

    def test_emitting_readback_after_accepted_command_reports_pending(self):
        self.execute("a.delayed=true; pick(state,'Flap Lid'); run()")
        self.assertIn('SUPPRESSING', self.value('state.jammedSams[1]'))
        self.assertNotIn('JAMMED', self.value('state.jammedSams[1]'))
        self.execute('a.radar=false; run()')
        self.assertIn('JAMMED', self.value('state.jammedSams[1]'))

    def test_initially_dark_radar_is_never_enabled_by_cleanup(self):
        self.execute("a.radar=false; pick(state,'Flap Lid'); run(); state.xmit=false; service(200)")
        self.assertEqual(self.value('#calls'), 0)
        self.assertFalse(self.value('a.radar'))

    def test_debug_visibility_is_per_pilot_and_preserves_detail(self):
        self.execute("state.messages='LOW'; showStatus(state,jet)")
        self.assertEqual(self.value('#messages'),2)
        self.assertTrue(json.loads(self.lua.globals().command('f10_debug','OFF'))['ok'])
        self.assertFalse(json.loads(self.lua.globals().status())['f10Debug'])
        self.execute('showStatus(state,jet); showStatus(peer,wing)')
        self.assertEqual(self.value('#messages'),3)
        self.assertEqual(self.value('messages[3].id'),22)
        self.assertTrue(json.loads(self.lua.globals().command('f10_debug','ON'))['ok'])
        self.execute('showStatus(state,jet)')
        self.assertEqual(self.value('#messages'),6)  # SHOW also sends the current status.

    def test_dark_owned_radar_stays_listed_but_bearing_only_has_no_marker(self):
        self.execute('sampleTracks(now)')
        before=json.loads(self.lua.globals().targets())
        self.assertEqual({t['name'] for t in before}, {'Flap Lid','Clam Shell','Control radar'})
        self.execute("pick(state,'Flap Lid'); run()")
        targets={t['name']:t for t in json.loads(self.lua.globals().targets())}
        self.assertEqual(targets['Flap Lid']['parentGroup'], 'SA10 battery')
        self.assertEqual(targets['Flap Lid']['harmCodes'], '110')
        self.assertEqual(targets['Clam Shell']['harmCodes'], '103')
        self.assertTrue(targets['Flap Lid']['selected'])
        self.assertFalse(targets['Clam Shell']['selected'])
        self.assertIn('Flap Lid', targets['Flap Lid']['displayName'])
        contacts={c['name'] for c in json.loads(self.lua.globals().snapshot())['contacts']}
        self.assertIn('Flap Lid', contacts)
        point=json.loads(self.lua.globals().command('waypoint','Flap Lid'))
        self.assertFalse(point['ok'])  # A bearing-only detection cannot export truth coordinates.
        self.assertTrue(json.loads(self.lua.globals().command('f10_markers','ON'))['ok'])
        self.assertEqual(self.value('#errors'), 0)
        self.assertFalse(list(self.lua.globals().marks.values()))
        self.assertEqual(json.loads(self.lua.globals().status())['targetScope'], 'RADAR')

    def test_datalink_shares_selected_radar_not_another_member_of_group(self):
        self.execute("pick(state,'Clam Shell'); b.x=32*1852")
        data=json.loads(self.lua.globals().dlink())
        self.assertEqual(data['targets'][0]['name'], 'Clam Shell')
        self.assertEqual(data['targets'][0]['northM'], 32*1852)
        self.assertIn('Clam Shell', data['targets'][0]['displayName'])

    def test_ewr_supported_but_composite_ship_effects_are_blocked(self):
        self.execute("ewr=unit('EWR',31,group('EWR site'),'55G6 EWR','EWR'); ship=unit('Ship',32,group('Fleet',3),'Type_052B','NONE'); attack.ensure(state); state.jammingPods[2].band='VHF_UHF'; pick(state,'EWR'); pick(state,'Ship'); run()")
        self.assertFalse(self.value('ewr.radar')); self.assertTrue(self.value('ship.radar'))
        self.assertTrue(self.value('a.radar and b.radar'))

    def test_pilot_replacement_resets_transmit_and_selections(self):
        self.execute("pick(state,'Flap Lid'); run(); jet.pilot='Replacement'; GROWLER_AEA_VR_API.status('Replacement',jet.name)")
        self.assertFalse(self.value('state.xmit'))
        self.assertEqual(self.value('#state.manualOrder'), 0)
        self.assertTrue(self.value('a.radar'))

    def test_auto_capacity_counts_radars_within_one_battery(self):
        self.execute("c.radar=false; state.targetingMode='AUTO'; state.loadout='2xALQ99'; run()")
        self.assertFalse(self.value('a.radar or b.radar'))
        self.assertEqual(self.value('state.usedTargets'), 2)
        self.assertEqual(self.value('#calls'), 2)

    def test_f10_callbacks_pick_specific_radars_and_recheck_stale_rows(self):
        self.execute('''
          rebuildMenu()
          for label,fn in pairs(menus) do if label:find('Flap Lid',1,true) then fn() end end
          assert(state.manualTargets['Flap Lid'])
          assert(not state.manualTargets['Clam Shell'])
          b.radar=false
          for label,fn in pairs(menus) do if label:find('Clam Shell',1,true) then fn() end end
        ''')
        self.assertFalse(self.value("state.manualTargets['Clam Shell'] or false"))
        self.execute('run()')
        self.assertFalse(self.value('a.radar'))
        self.assertTrue(self.value('launcher.radar'))

    def test_many_radars_use_bounded_pages_and_status_without_losing_identities(self):
        self.execute("for i=1,40 do unit('Battery radar '..i,100+i,battery) end")
        api=self.lua.globals().GROWLER_AEA_VR_API
        offset, names = 1, set()
        while offset:
            raw=api.targets('Alpha', None, offset)
            self.assertLessEqual(len(raw.encode()),3800)
            page=json.loads(raw)
            self.assertEqual(page['offset'],offset)
            found={entry['name'] for entry in page['items']}
            self.assertFalse(names & found)
            names.update(found)
            offset=page['nextOffset']
        self.assertEqual(len(names),43)
        status=self.lua.globals().status()
        self.assertLessEqual(len(status.encode()),3800)
        self.assertGreater(json.loads(status)['omittedTargets'],0)

    def test_long_selected_radar_names_do_not_block_authoritative_status(self):
        self.execute('''
          battery.name=string.rep('Battery',35)
          for i=1,3 do
            local name=string.rep('R',250)..i
            unit(name,200+i,battery)
            pick(state,name)
          end
          run()
        ''')
        raw=self.lua.globals().status()
        self.assertLessEqual(len(raw.encode()),3800)
        state=json.loads(raw)
        self.assertTrue(state['xmit'])
        self.assertEqual(len(state['selectedTargets']),3)

    def test_single_oversized_record_is_counted_without_stalling_pages(self):
        self.execute("battery.name=string.rep('Large group name ',400)")
        raw=self.lua.globals().GROWLER_AEA_VR_API.targets('Alpha',None,1)
        self.assertLessEqual(len(raw.encode()),3800)
        page=json.loads(raw)
        self.assertEqual(page['nextOffset'],0)
        self.assertEqual(page['omitted'],2)
        self.assertEqual([item['name'] for item in page['items']],['Control radar'])

    def test_big_bird_label_replaces_editor_name_without_changing_target_identity(self):
        self.execute("bird=unit('SA10-4',31,battery,'S-300PS 64H6E sr','S'); sampleTracks(now); pick(state,'SA10-4'); run()")
        targets={t['name']:t for t in json.loads(self.lua.globals().targets())}
        self.assertEqual(targets['SA10-4']['displayName'],'Big Bird')
        self.assertEqual(targets['SA10-4']['harmCodes'],'104')
        self.assertTrue(targets['SA10-4']['selected'])
        self.assertFalse(self.value('bird.radar'))
        self.assertTrue(self.value('a.radar and b.radar'))
        self.assertEqual(json.loads(self.lua.globals().status())['targetLabels']['SA10-4'],'Big Bird')
        contacts={c['name']:c for c in json.loads(self.lua.globals().snapshot())['contacts']}
        self.assertEqual(contacts['SA10-4']['displayName'],'Big Bird')
        waypoint=json.loads(self.lua.globals().command('waypoint','SA10-4'))
        self.assertFalse(waypoint['ok'])  # Emitter labels do not imply a geolocation fix.
        self.assertEqual(json.loads(self.lua.globals().dlink())['targets'][0]['displayName'],'Big Bird')
        self.execute("local t=state.esm.tracks['SA10-4']; t.localSeconds=100; t.positionReady=true; t.fitTime=now; t.estimate={n=50000,e=900,nn=10000,ne=0,ee=2500,geometry=40,looks=8}")
        self.lua.globals().command('f10_markers','ON')
        self.assertTrue(any('Q3 / Big Bird' in mark['text'] for mark in self.lua.globals().marks.values()))
        self.execute('''rebuildMenu()
          for label,fn in pairs(menus) do if label:find('Big Bird',1,true) then
            assert(not label:find('SA10-4',1,true)); fn()
          end end''')
        self.assertFalse(self.value("state.manualTargets['SA10-4'] or false"))

    def test_same_emitter_labels_keep_separate_unit_picks(self):
        self.execute("bird1=unit('Site-A-4',31,battery,'S-300PS 64H6E sr','S'); bird2=unit('Site-B-4',32,battery,'S-300PS 64H6E sr','S'); pick(state,'Site-A-4'); run()")
        targets={t['name']:t for t in json.loads(self.lua.globals().targets())}
        self.assertEqual(targets['Site-A-4']['displayName'],'Big Bird')
        self.assertEqual(targets['Site-B-4']['displayName'],'Big Bird')
        self.assertTrue(targets['Site-A-4']['selected'])
        self.assertFalse(targets['Site-B-4']['selected'])
        self.assertFalse(self.value('bird1.radar'))
        self.assertTrue(self.value('bird2.radar'))
        self.execute('''rebuildMenu()
          local count=0
          for label,fn in pairs(menus) do if label:find('Big Bird',1,true) then count=count+1; fn() end end
          assert(count==2)
          assert(not state.manualTargets['Site-A-4'] and state.manualTargets['Site-B-4'])''')


if __name__ == '__main__':
    unittest.main()
