import json
from pathlib import Path
import unittest
from lupa.lua51 import LuaRuntime


class TacticalGeometryTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime(unpack_returned_tuples=True)
        self.map=self.lua.execute(Path('dcs/Growler_TacticalMap.lua').read_text())

    def test_long_radar_labels_preserve_unique_suffix_and_unicode(self):
        first=self.map.shortName('SA-10 / Battery Alpha radar 01',25)
        second=self.map.shortName('SA-10 / Battery Alpha radar 02',25)
        self.assertNotEqual(first,second)
        self.assertTrue(first.startswith('SA-10'))
        self.assertTrue(first.endswith('radar 01'))
        self.assertEqual(len(first),25)
        self.assertTrue(self.map.shortName('é'*30+'雷达01',18).endswith('雷达01'))

    def test_unconfirmed_radar_commands_never_produce_a_jammed_symbol(self):
        for suffix,label in [('SUPPRESSING','JAM PENDING'),('UNAVAILABLE','CTRL FAILED'),
                             ('RESTORE PENDING','RESTORE PENDING')]:
            report='Flap Lid 031'+chr(176)+' 23nm '+suffix
            result=self.map.jamming(self.lua.table_from([report]),'Flap Lid')
            self.assertEqual(result.state,'unknown')
            self.assertEqual(result.label,label)

    def snapshot(self, contacts=None, north=0, east=0):
        return self.lua.table_from(dict(available=True,ownship=self.lua.table_from(dict(northM=north,eastM=east,headingDeg=90)),
            contacts=self.lua.table_from([self.lua.table_from(c) for c in contacts or []])))

    def test_dcntr_plots_contacts_beyond_the_ring_in_the_forward_plot(self):
        scene=self.map.scene(self.snapshot([
            dict(name='Ahead',northM=0,eastM=1852*55),
            dict(name='Beyond',northM=0,eastM=1852*80),
        ]),50,None,None,0,None,None,None,'NORMAL',True)
        markers={marker.name:marker for marker in scene.markers.values()}
        self.assertFalse(markers['Ahead'].offscale)
        self.assertAlmostEqual(markers['Ahead'].plotY,352-260*55/50)
        self.assertTrue(markers['Beyond'].offscale)
        self.assertAlmostEqual(markers['Beyond'].plotY,49)

    def test_north_up_plots_contacts_outside_the_ring_before_clipping_at_the_edge(self):
        scene=self.map.scene(self.snapshot([
            dict(name='East',northM=0,eastM=1852*60),
            dict(name='Far East',northM=0,eastM=1852*90),
        ]),50,None)
        markers={marker.name:marker for marker in scene.markers.values()}
        self.assertFalse(markers['East'].offscale)
        self.assertAlmostEqual(markers['East'].plotX,310+213*60/50)
        self.assertTrue(markers['Far East'].offscale)
        self.assertAlmostEqual(markers['Far East'].plotX,604)

    def test_grid_north_is_up_east_is_right_and_distances_are_nautical_miles(self):
        scene=self.map.scene(self.snapshot([
            dict(name='North',northM=1852*25,eastM=0,selected=True),
            dict(name='East',northM=0,eastM=1852*25)]),50,None)
        markers={v.name:v for v in scene.markers.values()}
        north,east=markers['North'],markers['East']
        self.assertEqual(north.plotX,310)
        self.assertLess(north.plotY,231)
        self.assertEqual(north.rangeNm,25)
        self.assertEqual(north.bearingDeg,0)
        self.assertGreater(east.plotX,310)
        self.assertEqual(east.plotY,231)
        self.assertEqual(east.bearingDeg,90)

    def test_moving_ownship_changes_relative_target_location(self):
        contact=dict(name='Site',northM=1852*25,eastM=0)
        first=self.map.scene(self.snapshot([contact]),50,None).markers[1]
        second=self.map.scene(self.snapshot([contact],north=1852*10),50,None).markers[1]
        self.assertAlmostEqual(second.rangeNm,15)
        self.assertGreater(second.y,first.y)

    def test_offscale_markers_are_clipped_but_keep_real_distance(self):
        scene=self.map.scene(self.snapshot([dict(name='Far',northM=1852*100,eastM=0,selected=True)]),25,None)
        self.assertTrue(scene.markers[1].offscale)
        self.assertEqual(scene.markers[1].rangeNm,100)
        self.assertEqual(scene.markers[1].plotY,18)
        self.assertIn('OFF SCALE',scene.detail)

    def test_fit_selected_does_not_zoom_for_unselected_far_contact(self):
        snapshot=self.snapshot([dict(name='Selected',northM=1852*20,eastM=0,selected=True),
                                dict(name='Other',northM=1852*150,eastM=0)])
        self.assertEqual(self.map.ranges[self.map.fit(snapshot)],25)

    def test_missing_and_invalid_positions_never_make_fake_markers(self):
        unavailable=self.lua.table_from(dict(available=False,message='Update server'))
        self.assertFalse(self.map.scene(unavailable,50,None).available)
        scene=self.map.scene(self.snapshot([dict(name='Bad',northM=float('nan'),eastM=0),
                                           dict(name='Missing',northM=0)]),50,None)
        self.assertEqual(len(scene.markers),0)

    def test_expand_uses_transmitter_position_and_preserves_ownship_bearing_range(self):
        snapshot=self.snapshot([dict(name='Anchor',northM=1852*40,eastM=1852*20,selected=True),
                                dict(name='Neighbor',northM=1852*41,eastM=1852*20)])
        normal=self.map.scene(snapshot,50,'Anchor',None)
        expanded=self.map.scene(snapshot,50,'Anchor','Anchor')
        self.assertEqual(expanded.center.northM,1852*40)
        self.assertEqual(expanded.center.eastM,1852*20)
        self.assertEqual(expanded.rangeNm,12.5)
        self.assertEqual(expanded.focused.plotX,310)
        self.assertEqual(expanded.focused.plotY,231)
        self.assertAlmostEqual(expanded.focused.rangeNm,normal.focused.rangeNm)
        self.assertAlmostEqual(expanded.focused.bearingDeg,normal.focused.bearingDeg)
        self.assertTrue(expanded.ownOutside)
        other=expanded.markers[2]
        self.assertAlmostEqual(231-other.plotY,213/12.5)
        self.assertFalse(self.map.scene(snapshot,50,'Anchor','Gone').expanded)

    def test_twelve_coincident_contacts_have_distinct_hit_boxes_and_real_anchors(self):
        contacts=[dict(name=f'Target {i:02}',northM=185200,eastM=18520,selected=True) for i in range(12)]
        scene=self.map.scene(self.snapshot(contacts),50,'Target 11','Target 11')
        markers=list(scene.markers.values())
        self.assertEqual(len(markers),12)
        for i,marker in enumerate(markers):
            self.assertEqual((marker.plotX,marker.plotY),(310,231))
            self.assertEqual((marker.northM,marker.eastM),(185200,18520))
            self.assertGreaterEqual(marker.x,16)
            self.assertLessEqual(marker.x,604)
            for other in markers[:i]:
                self.assertTrue(abs(marker.x-other.x)>=30 or abs(marker.y-other.y)>=30)
        anchor=next(m for m in markers if m.name=='Target 11')
        self.assertEqual((anchor.x,anchor.y),(310,231))
        self.assertLessEqual(len(scene.lines),320)
        self.assertLessEqual(len(scene.labels),32)


    def test_report_matching_is_exact_and_selection_never_implies_jammed(self):
        reports=self.lua.table_from(['Site 123 272'+chr(176)+' 31nm JAMMED 5s',
            'Site 272'+chr(176)+' 31nm BURNTHROUGH','Other 123'+chr(176)+' 5nm REACQ 3s'])
        self.assertEqual(self.map.jamming(reports,'Site').state,'burnthrough')
        self.assertEqual(self.map.jamming(reports,'Site 123').state,'jammed')
        self.assertEqual(self.map.jamming(reports,'Other').state,'eccm')
        self.assertEqual(self.map.jamming(reports,'Missing').state,'unknown')
        self.assertEqual(self.map.jamming(self.lua.table_from(['Site 272'+chr(176)+' 31nm']),'Site').state,'unknown')

    def test_ownship_vector_is_thicker_on_top_and_text_is_not_overlapped(self):
        for heading in [0,45,90,135,180,225,270,315]:
            snapshot=self.snapshot([dict(name='Near',northM=0,eastM=0,selected=True)])
            snapshot.ownship.headingDeg=heading
            scene=self.map.scene(snapshot,50,'Near')
            own=list(scene.lines.values())[-4:]
            self.assertTrue(all(l.role=='own' and l.width==2 for l in own))
            caption=scene.ownship.label
            for m in scene.markers.values():
                self.assertFalse(m.x+13>caption.x and m.x-13<caption.x+caption.w and
                                 m.y+13>caption.y and m.y-13<caption.y+caption.h)

    def test_eccm_indicator_animates_without_moving_target_or_implying_progress(self):
        contact=dict(name='Site',northM=100000,eastM=20000,selected=True,
                     jamming=self.lua.table_from(dict(state='eccm',label='ECCM / REACQ 5s')))
        snapshot=self.snapshot([contact])
        first=self.map.scene(snapshot,50,'Site',None,0)
        second=self.map.scene(snapshot,50,'Site',None,.25)
        self.assertEqual((first.markers[1].x,first.markers[1].y),(second.markers[1].x,second.markers[1].y))
        dots=lambda scene:[(l.x1,l.role) for l in scene.lines.values() if l.role in ('eccm','eccmdim')]
        self.assertEqual(len(dots(first)),3)
        self.assertNotEqual(dots(first),dots(second))

    def test_navigation_bearings_are_aircraft_relative_and_north_wraps_to_zero(self):
        own=self.lua.table_from({'northM':1000,'eastM':2000})
        northeast=self.lua.table_from({'northM':2000,'eastM':3000})
        west=self.lua.table_from({'northM':1000,'eastM':1000})
        self.assertAlmostEqual(self.map.bearing(own,northeast),45)
        self.assertAlmostEqual(self.map.bearing(own,west),270)
        self.assertIsNone(self.map.bearing(own,own))
        self.assertEqual(self.map.bearingText(359.9),'000'+chr(176))
        self.assertEqual(self.map.bearingText(None),'---'+chr(176))
        report=self.map.jamming(self.lua.table_from(['Site 045'+chr(176)+' 14nm JAMMED 8s']),'Site')
        self.assertEqual(report.label,'JAMMED')
        self.assertEqual(report.seconds,8)  # Internal timing remains available; labels have no countdown.

    def test_effect_lines_connect_all_reported_targets_to_true_plot_points(self):
        contacts=[dict(name=name,northM=18520,eastM=9250,selected=True,
                       jamming=self.lua.table_from(dict(state=effect,label=effect)))
                  for name,effect in [('A','jammed'),('B','burnthrough'),('C','unknown')]]
        scene=self.map.scene(self.snapshot(contacts),50,'A')
        beams=[l for l in scene.lines.values() if l.role in ('jammed','burnthrough')]
        self.assertEqual({l.role for l in beams},{'jammed','burnthrough'})
        self.assertEqual(len(beams),2)
        self.assertFalse(any(l.role=='focus' for l in scene.lines.values()))
        for beam in beams:
            self.assertEqual((beam.x1,beam.y1),(310,231))
            self.assertEqual((beam.x2,beam.y2),(scene.markers[1].plotX,scene.markers[1].plotY))
            self.assertEqual(beam.width,2)
        self.assertTrue(any(m.x!=m.plotX or m.y!=m.plotY for m in scene.markers.values()))

    def test_eccm_beams_animate_and_maximum_contact_scene_fits_renderer_pool(self):
        contacts=[dict(name=f'Site {i:02}',northM=18520,eastM=9250,selected=True,
                       jamming=self.lua.table_from(dict(state='eccm',label='ECCM / REACQ'))) for i in range(12)]
        snapshot=self.snapshot(contacts)
        first=self.map.scene(snapshot,50,None,None,0)
        second=self.map.scene(snapshot,50,None,None,.25)
        beams=lambda s:[l.role for l in s.lines.values() if l.role in ('beam_eccm','beam_eccmdim')]
        self.assertEqual(len(beams(first)),36)
        self.assertEqual(beams(first).count('beam_eccm'),12)
        self.assertNotEqual(beams(first),beams(second))
        self.assertLessEqual(len(first.lines),320)
        self.assertTrue(all(l.role=='own' for l in list(first.lines.values())[-4:]))

    def test_dlink_clips_crossing_associations_and_deduplicates_local_markers(self):
        snapshot=self.snapshot([dict(name='Site',northM=0,eastM=0,selected=True)])
        dl=self.lua.table_from(dict(available=True,omittedTracks=0,omittedSelections=0,
            wingmen=[dict(id='peer',label='1-2',northM=0,eastM=-500000)],
            targets=[dict(name='Site',northM=0,eastM=500000)],
            associations=[dict(wingman=1,target=1)]),recursive=True)
        scene=self.map.scene(snapshot,25,None,'Site',0,dl)
        self.assertEqual(len(scene.markers),1)
        self.assertEqual(scene.markers[1].dlinkBadge,'YOU + 1-2')
        lines=[line for line in scene.lines.values() if line.role=='dlink']
        self.assertGreater(len(lines),1)
        self.assertTrue(all(97<=line.x1<line.x2<=523 and line.y1==231 for line in lines))
        self.assertLessEqual(len(scene.lines),320)
        self.assertLessEqual(len(scene.labels),32)

    def test_effect_lines_do_not_invent_ownship_at_expanded_center(self):
        snapshot=self.snapshot([dict(name='Far',northM=185200,eastM=0,
                                     jamming=self.lua.table_from(dict(state='jammed',label='JAMMED')))])
        scene=self.map.scene(snapshot,25,None,'Far')
        self.assertTrue(scene.ownOutside)
        self.assertFalse(any(l.role=='jammed' for l in scene.lines.values()))


class MissionMapAdapterTests(unittest.TestCase):
    def setUp(self):
        # Coordinate-page regression fixtures use page 1 by default. The new
        # scheduled HSD summary (page 0) is exercised in test_esm_tracks.py.
        self.lua=LuaRuntime(unpack_returned_tuples=True)
        source=Path('dcs/Growler_AEA_Script.lua').read_text()
        helpers=source[source.index('local function vrJsonString'):source.index('local function vrResult')]
        sorting=source[source.index('local function sortedTargetsForMenu'):source.index('\nlocal function ',source.index('local function sortedTargetsForMenu')+1)]
        targetsApi=source[source.index('local function vrTargets'):source.index('local function vrMapPoint')]
        statusApi=source[source.index('local function vrTargetRecord'):source.index('local function vrTargets')]
        tracking=source[source.index('local vrTracks='):source.index('local function vrCommand')]
        adapter=source[source.index('local function vrMapPoint'):source.index('GROWLER_AEA_VR_API=')]
        self.lua.execute('''
          NAME_PREFIX='[EA-18G]'; timer={getTime=function() return 100 end}
          units={}; eligible={}
          function makeUnit(player,north,east)
            return {getPlayerName=function() return player end,
              getCoalition=function(self) return self.side or 2 end,
              getID=function(self) return self.id or 100 end,getLife=function(self) return self.life or 1 end,
              isActive=function() return true end,getRadar=function() return true end,
              getPoint=function() return {x=north,z=east} end,
              getPosition=function() return {x={x=0,z=1}} end}
          end
          units['[EA-18G] Alpha']=makeUnit('Alpha',1000,2000)
          units['[EA-18G] Bravo']=makeUnit('Bravo',90000,80000)
          AEA={jammers={['[EA-18G] Alpha']={unitName='[EA-18G] Alpha',manualTargets={Site=true}},
                       ['[EA-18G] Bravo']={unitName='[EA-18G] Bravo',manualTargets={}}}}
          Unit={getByName=function(name) return units[name] end}
          safeExists=function(unit) return unit~=nil end
          ensureManualTargetState=function(st) st.manualTargets=st.manualTargets or {} end
          emitterTargetMapForJammer=function(unit,st) return eligible[st.unitName] or {} end
          ensureJammerState=function(unit)
            for name,u in pairs(units) do if u==unit then return AEA.jammers[name] end end
          end
          radarAvailable=function(u) return safeExists(u) and u:isActive() and u:getRadar() end
          enemySideOf=function(unit) scanOwn=unit; return 2 end
          hasLOS=function() return true end
          scanEmitters=function(own)
            local groups={}
            for name,u in pairs(units) do if u==scanOwn then groups=eligible[name] or {} end end
            local result={}
            for name,gm in pairs(groups) do
              for _,e in ipairs(gm.units or {gm.bestUnit}) do
                local g=e.getGroup and e:getGroup() or {}
                g.getName=function() return name end
                e.getGroup=function() return g end
                e.getName=function() return name end
                result[#result+1]=e
              end
            end
            return result
          end
          eligible['[EA-18G] Alpha']={Site={targetName='Site',minRangeNm=10,bestUnit=makeUnit(nil,19520,2000)}}
          eligible['[EA-18G] Bravo']={Private={targetName='Private',minRangeNm=5,bestUnit=makeUnit(nil,91000,80000)}}
        '''+helpers+'\n'+sorting+'\n'+tracking+'\ncomputeAllocation=function() end\n'+statusApi+'\n'+targetsApi+'\n'+adapter+'\ngetMap=function(player,page,filter,range) return vrMap(player,page or 1,filter,range) end; getTargets=vrTargets; getStatus=vrStatus; getDlink=vrDlink')

    def test_dlink_filters_live_peers_and_exports_deduplicated_standby_intent(self):
        self.lua.execute("""
          Unit.getByName=function(name) return units[name] end
          function pilot(label,side,player,life)
            local name=NAME_PREFIX..label
            local unit=makeUnit(player,6000,5000)
            unit.side=side; unit.life=life
            units[name]=unit
            AEA.jammers[name]={unitName=name,manualOrder={'Remote SA-10'},manualTargets={['Remote SA-10']=true}}
          end
          AEA.jammers={}; units={}
          pilot('01-1',2,'Alpha')
          pilot('1-2',2,'Bravo')
          pilot('1-3',2,'Charlie')
          pilot('2-1',2,'Delta')
          pilot('1-4',1,'Enemy')
          pilot('01-4',2,'Dead',0)
          pilot('001-4',2,nil)
          enemySideOf=function() return 1 end
          Group={Category={GROUND=2,SHIP=3}}
          unitIsEmitter=function() return true end
          local radar=makeUnit(nil,250000,3000)
          radar.getTypeName=function() return 'S-300PS 40B6M tr' end
          radar.getRadar=function() return false end
          radar.getCoalition=function() return 1 end
          radar.getGroup=function() return {getCategory=function() return 2 end} end
          function addRemote(name)
            local u=makeUnit(nil,250000,3000)
            u.getCoalition=radar.getCoalition; u.getGroup=radar.getGroup
            u.getName=function() return name end
            units[name]=u
          end
          addRemote('Remote SA-10')
        """)
        flight=json.loads(self.lua.globals().getDlink('Alpha','FLIGHT'))
        self.assertEqual([peer['label'] for peer in flight['wingmen']],['1-2','1-3'])
        self.assertFalse(flight['wingmen'][0]['tx'])
        self.assertEqual([target['name'] for target in flight['targets']],['Remote SA-10'])
        self.assertEqual(flight['associations'],[{'wingman':1,'target':1},{'wingman':2,'target':1}])
        global_snapshot=json.loads(self.lua.globals().getDlink('Alpha','GLOBAL'))
        self.assertEqual([peer['label'] for peer in global_snapshot['wingmen']],['1-2','1-3','2-1'])
        self.assertFalse(json.loads(self.lua.globals().getDlink('Unknown','GLOBAL'))['available'])

    def test_dlink_omits_oversized_targets_without_leaving_dangling_references(self):
        from urllib.parse import quote

        self.lua.execute("""
          local st=AEA.jammers['[EA-18G] Bravo']
          st.manualOrder={}; st.manualTargets={}
          enemySideOf=function() return 1 end
          Group={Category={GROUND=2,SHIP=3}}
          unitIsEmitter=function() return true end
          local radar=makeUnit(nil,250000,3000)
          radar.getCoalition=function() return 1 end
          radar.getGroup=function() return {getCategory=function() return 2 end} end
          function addRemote(name)
            local u=makeUnit(nil,250000,3000)
            u.getCoalition=radar.getCoalition; u.getGroup=radar.getGroup
            u.getName=function() return name end
            units[name]=u
          end
          addRemote('Remote SA-10')
          for i=1,24 do
            local name=string.rep(string.char(195,169)..'" ',125)..i
            addRemote(name)
            st.manualOrder[i]=name
            st.manualTargets[name]=true
          end
        """)
        raw=self.lua.globals().getDlink('Alpha','GLOBAL')
        snapshot=json.loads(raw)
        self.assertLessEqual(len(raw.encode()),3800)
        self.assertLessEqual(len(quote(raw,safe='')),8000)
        self.assertEqual(len(snapshot['targets']),len(snapshot['associations']))
        self.assertEqual(snapshot['omittedSelections'],24-len(snapshot['associations']))
        self.assertGreater(len(snapshot['associations']),0)

    def test_harm_id_describes_selected_radar_without_collecting_group_peers(self):
        self.lua.execute('''
          function radar(kind,live)
            local unit=makeUnit(nil,19520,2000)
            unit.getTypeName=function() return kind end
            unit.live=live~=false
            return unit
          end
          safeExists=function(u) return u and u.live~=false end
          local a=radar('S-300PS 40B6M tr')
          local all={a,radar('S-300PS 64H6E sr'),radar('S-300PS 40B6MD sr'),
                     radar('S-300PS 5H63C 30H6_tr'),radar('Tor 9A331',false),radar('S-300PS 5P85C ln')}
          a.getGroup=function() return {getUnits=function() return all end} end
          eligible['[EA-18G] Alpha']={Site={targetName='Site',minRangeNm=10,bestUnit=a}}
          AEA.jammers['[EA-18G] Alpha'].targetingMode='MANUAL'
          AEA.jammers['[EA-18G] Alpha'].xmit=false
        ''')
        targets=json.loads(self.lua.globals().getTargets('Alpha'))
        self.assertEqual(targets[0]['name'],'Site')
        self.assertEqual(targets[0]['harmCodes'],'110')
        status=json.loads(self.lua.globals().getStatus('Alpha'))
        self.assertEqual(status['targets'][0]['harmCodes'],'110')
        self.assertTrue(status['targets'][0]['selected'])

    def test_harm_ids_cover_stock_radars_ships_and_new_units_without_name_guessing(self):
        self.lua.execute('''
          function setType(kind)
            local u=eligible['[EA-18G] Alpha'].Site.bestUnit
            u.getTypeName=function() return kind end
          end
        ''')
        for kind,code in {'1L13 EWR':'101','55G6 EWR':'102','SA-11 Buk LN 9A310M1':'115',
                          'SA-11 Buk SR 9S18M1':'107','Kub 1S91 str':'108','Tor 9A331':'119',
                          'Hawk cwar':'206','RPC_5N62V':'129','NASAMS_Radar_MPQ64F1':'209',
                          'USS_Arleigh_Burke_IIa':'412','TICONDEROG':'315','CVN_75':'413',
                          'CHAP_PantsirS1':'134','CHAP_IRISTSLM_STR':'135',
                          'Unknown SA-10 mod':'','Fictional radar':''}.items():
            with self.subTest(kind=kind):
                self.lua.globals().setType(kind)
                self.assertEqual(json.loads(self.lua.globals().getTargets('Alpha'))[0]['harmCodes'],code)

    def test_harm_id_uses_descriptor_fallback_when_type_method_is_unavailable(self):
        self.lua.execute('''
          eligible['[EA-18G] Alpha'].Site.bestUnit.getDesc=function() return {typeName='Patriot str'} end
        ''')
        self.assertEqual(json.loads(self.lua.globals().getTargets('Alpha'))[0]['harmCodes'],'202')

    def test_emitter_labels_use_exact_radar_types_instead_of_editor_names(self):
        expected={
            'S-300PS 64H6E sr':'Big Bird','S-300PS 40B6MD sr':'Clam Shell',
            'S-300PS 40B6M tr':'Flap Lid','S-300PS 5H63C 30H6_tr':'Flap Lid',
            'S-300PS 40B6MD sr_19J6':'Tin Shield','RLS_19J6':'Tin Shield',
            'SA-11 Buk SR 9S18M1':'Snow Drift','SA-11 Buk LN 9A310M1':'Fire Dome',
            'Kub 1S91 str':'Straight Flush','p-19 s-125 sr':'Flat Face B',
            'snr s-125 tr':'Low Blow','SNR_75V':'Fan Song','RPC_5N62V':'Square Pair',
            '1L13 EWR':'Box Spring','55G6 EWR':'Tall Rack',
            'Hawk sr':'Hawk MPQ-50','Hawk tr':'Hawk MPQ-46','Hawk cwar':'Hawk MPQ-55',
            'Patriot str':'Patriot MPQ-53','rapier_fsa_blindfire_radar':'Blindfire',
            'NASAMS_Radar_MPQ64F1':'Sentinel',
        }
        for kind,label in expected.items():
            with self.subTest(kind=kind):
                self.lua.globals().radarKind=kind
                self.lua.execute("eligible['[EA-18G] Alpha'].Site.bestUnit.getTypeName=function() return radarKind end")
                target=json.loads(self.lua.globals().getTargets('Alpha'))[0]
                self.assertEqual(target['name'],'Site')
                self.assertEqual(target['displayName'],label)

    def test_system_designation_uses_radar_type_and_preserves_distinct_group_ids(self):
        self.lua.execute('''
          eligible['[EA-18G] Alpha']={}
          for i,name in ipairs({'sam123','sam456'}) do
            local u=makeUnit(nil,19520+i*100,2000)
            u.getTypeName=function() return 'S-300PS 40B6M tr' end
            eligible['[EA-18G] Alpha'][name]={targetName=name,minRangeNm=10+i,bestUnit=u}
          end
          AEA.jammers['[EA-18G] Alpha'].manualTargets={sam123=true}
          AEA.jammers['[EA-18G] Alpha'].targetingMode='MANUAL'
        ''')
        targets=json.loads(self.lua.globals().getTargets('Alpha'))
        self.assertEqual([(t['name'],t['displayName'],t['selected']) for t in targets],
                         [('sam123','Flap Lid',True),('sam456','Flap Lid',False)])
        contacts=json.loads(self.lua.globals().getMap('Alpha'))['contacts']
        self.assertEqual({c['name']:c['displayName'] for c in contacts},{'sam123':'Flap Lid','sam456':'Flap Lid'})
        self.assertEqual(json.loads(self.lua.globals().getStatus('Alpha'))['targetLabels'],
                         {'sam123':'Flap Lid'})

    def test_active_target_beyond_emitters_view_keeps_its_designation(self):
        self.lua.execute('''
          local site=eligible['[EA-18G] Alpha'].Site
          site.minRangeNm=105
          site.bestUnit.getPoint=function() return {x=1000+105*1852,y=0,z=2000} end
          site.bestUnit.getTypeName=function() return 'Tor 9A331' end
          AEA.jammers['[EA-18G] Alpha'].assigned={Site=true}
        ''')
        self.assertEqual(json.loads(self.lua.globals().getTargets('Alpha')),[])
        self.assertEqual(json.loads(self.lua.globals().getStatus('Alpha'))['targetLabels'],{'Site':'Tor 9A331'})

    def test_unknown_mod_uses_actual_type_designation_instead_of_editor_name(self):
        self.lua.execute('''
          local unit=eligible['[EA-18G] Alpha'].Site.bestUnit
          unit.getTypeName=function() return 'MOD_RADAR_TYPE' end
          unit.getDesc=function() return {displayName='Experimental search radar'} end
        ''')
        target=json.loads(self.lua.globals().getTargets('Alpha'))[0]
        self.assertEqual(target['displayName'],'Experimental search radar')
        self.assertEqual(target['name'],'Site')
        self.lua.execute("eligible['[EA-18G] Alpha'].Site.bestUnit.getDesc=nil")
        self.assertEqual(json.loads(self.lua.globals().getTargets('Alpha'))[0]['displayName'],'MOD_RADAR_TYPE')

    def test_map_is_scoped_to_occupied_growler_and_eligible_contacts(self):
        alpha=json.loads(self.lua.globals().getMap('Alpha'))
        bravo=json.loads(self.lua.globals().getMap('Bravo'))
        self.assertEqual(alpha['ownship']['northM'],1000)
        self.assertEqual(alpha['ownship']['headingDeg'],90)
        self.assertEqual([c['name'] for c in alpha['contacts']],['Site'])
        self.assertTrue(alpha['contacts'][0]['selected'])
        self.assertEqual([c['name'] for c in bravo['contacts']],['Private'])
        self.assertFalse(json.loads(self.lua.globals().getMap('Unknown'))['available'])

    def test_dead_or_invalid_emitter_positions_are_omitted(self):
        self.lua.execute("eligible['[EA-18G] Alpha'].Site.bestUnit.getPoint=function() error('destroyed') end")
        result=json.loads(self.lua.globals().getMap('Alpha'))
        self.assertEqual(result['contacts'],[])
        self.assertEqual(result['omitted'],0)

    def test_snapshot_stays_bounded_and_prioritizes_selected_contacts(self):
        self.lua.execute('''
          eligible['[EA-18G] Alpha']={}
          for i=1,100 do
            local name=string.rep('Long emitter name ',5)..i
            eligible['[EA-18G] Alpha'][name]={targetName=name,minRangeNm=i,bestUnit=makeUnit(nil,i*1852,0)}
            if i==59 then AEA.jammers['[EA-18G] Alpha'].manualTargets[name]=true end
          end
        ''')
        raw=self.lua.globals().getMap('Alpha')
        result=json.loads(raw)
        self.assertLessEqual(len(raw.encode()),3800)
        self.assertLessEqual(len(result['contacts']),12)
        self.assertTrue(result['contacts'][0]['selected'])
        self.assertEqual(result['omitted'],100-len(result['contacts']))

    def test_coordinate_pages_return_all_eight_visible_rows_with_bounded_payload(self):
        self.lua.execute("eligible['[EA-18G] Alpha']={}; for i=1,24 do local name=string.format('Site %02d',i); eligible['[EA-18G] Alpha'][name]={targetName=name,minRangeNm=i,bestUnit=makeUnit(nil,i*1000,2000)} end")
        page=json.loads(self.lua.globals().getMap('Alpha',3))
        self.assertEqual(page['page'],3)
        self.assertEqual([c['name'] for c in page['contacts']],[f'Site {i:02}' for i in range(17,25)])
        self.assertLess(len(json.dumps(page)),3800)

    def test_display_range_is_100_nm_and_discovery_works_with_tx_off(self):
        self.lua.execute("AEA.jammers['[EA-18G] Alpha'].xmit=false; eligible['[EA-18G] Alpha'].Site.bestUnit=makeUnit(nil,1000+100*1852,2000); eligible['[EA-18G] Alpha'].Far={targetName='Far',minRangeNm=100.01,bestUnit=makeUnit(nil,220000,2000)}")
        targets=json.loads(self.lua.globals().getTargets('Alpha'))
        self.assertEqual([t['name'] for t in targets],['Site'])
        self.lua.execute("AEA.jammers['[EA-18G] Alpha'].xmit=true")
        self.assertEqual(json.loads(self.lua.globals().getTargets('Alpha')),targets)

    def test_manual_discovery_beyond_60_nm_does_not_use_jamming_range(self):
        self.lua.execute('''
          eligible['[EA-18G] Alpha'].Site.bestUnit=makeUnit(nil,1000+85*1852,2000)
          emitterTargetMapForJammer=function() error('Do not use jammer scoring for discovery') end
          AEA.jammers['[EA-18G] Alpha'].xmit=false
          AEA.jammers['[EA-18G] Alpha'].power='LOW'
          AEA.jammers['[EA-18G] Alpha'].targetingMode='MANUAL'
        ''')
        target=json.loads(self.lua.globals().getTargets('Alpha'))[0]
        self.assertEqual(target['rangeNm'],85)
        self.assertEqual(json.loads(self.lua.globals().getStatus('Alpha'))['targets'][0]['name'],'Site')
        self.assertEqual(json.loads(self.lua.globals().getMap('Alpha',1,'ALL',100))['contacts'][0]['name'],'Site')

    def test_discovery_still_requires_live_active_emitting_radar_and_los(self):
        for change in ("safeExists=function(u) return u==units['[EA-18G] Alpha'] end",
                       "eligible['[EA-18G] Alpha'].Site.bestUnit.isActive=function() return false end",
                       "eligible['[EA-18G] Alpha'].Site.bestUnit.getRadar=function() return false end",
                       "hasLOS=function() return false end"):
            with self.subTest(change=change):
                self.setUp()
                self.lua.execute(change)
                self.assertEqual(json.loads(self.lua.globals().getTargets('Alpha')),[])

    def test_manual_preselection_accepts_a_visible_contact_beyond_jamming_range(self):
        source=Path('dcs/Growler_AEA_Script.lua').read_text()
        helpers=source[source.index('local function vrJsonString'):source.index('local function vrResult')]
        command=source[source.index('local function vrCommand'):source.index('local function vrStatus')]
        self.lua.execute('''
          eligible['[EA-18G] Alpha'].Site.bestUnit=makeUnit(nil,1000+85*1852,2000)
          emitterTargetMapForJammer=function() return {} end
          AEA.jammers['[EA-18G] Alpha'].targetingMode='MANUAL'
          AEA.jammers['[EA-18G] Alpha'].manualTargets={}
          manualToggleTarget=function(unit,st,name) st.manualTargets[name]=true end
          pushStatus=function() end
        '''+helpers+'''
          local function vrResult(ok,message) return vrJson({ok=ok,message=message}) end
        '''+command+''' getCommand=vrCommand''')
        result=json.loads(self.lua.globals().getCommand('Alpha','target','Site'))
        self.assertTrue(result['ok'])
        self.assertTrue(self.lua.eval("AEA.jammers['[EA-18G] Alpha'].manualTargets.Site"))

    def test_detected_pods_cannot_be_overridden_through_command_api(self):
        source=Path('dcs/Growler_AEA_Script.lua').read_text(encoding='utf-8')
        helpers=source[source.index('local function vrJsonString'):source.index('local function vrResult')]
        command=source[source.index('local function vrCommand'):source.index('local function vrStatus')]
        self.lua.execute(helpers+'''
          LOADOUTS={['1xALQ99']={},['2xALQ249']={}}
          pushStatus=function() end
          local function vrResult(ok,message) return vrJson({ok=ok,message=message}) end
        '''+command+''' getCommand=vrCommand''')
        self.lua.execute("st=AEA.jammers['[EA-18G] Alpha']; st.loadoutAuto=true; st.loadout='2xALQ249'")
        self.assertFalse(json.loads(self.lua.globals().getCommand('Alpha','loadout','1xALQ99'))['ok'])
        self.assertEqual(self.lua.globals().st['loadout'],'2xALQ249')
        self.lua.execute('st.loadoutAuto=false')
        self.assertTrue(json.loads(self.lua.globals().getCommand('Alpha','loadout','1xALQ99'))['ok'])
        self.assertEqual(self.lua.globals().st['loadout'],'1xALQ99')

    def test_range_is_applied_before_coordinate_paging(self):
        self.lua.execute("eligible['[EA-18G] Alpha']={}; for i=1,24 do local name=string.format('Site %02d',i); eligible['[EA-18G] Alpha'][name]={targetName=name,minRangeNm=i*4,bestUnit=makeUnit(nil,i*7408,2000)} end")
        page=json.loads(self.lua.globals().getMap('Alpha',2,'ALL',60))
        self.assertEqual(page['rangeNm'],60)
        self.assertEqual(page['total'],15)
        self.assertEqual([c['name'] for c in page['contacts']],[f'Site {i:02}' for i in range(9,16)])
        self.assertEqual(json.loads(self.lua.globals().getMap('Alpha',2,'ALL',20))['contacts'],[])

    def test_waypoint_snapshot_is_readonly_and_rechecks_current_eligibility(self):
        source=Path('dcs/Growler_AEA_Script.lua').read_text()
        helpers=source[source.index('local function vrJsonString'):source.index('local function vrResult')]
        command=source[source.index('local function vrCommand'):source.index('local function vrStatus')]
        self.lua.execute('''
          coord={LOtoLL=function(p) return -12.5,145.25 end}
          units['[EA-18G] Alpha'].getID=function() return 123 end
          eligible['[EA-18G] Alpha'].Site.bestUnit.getPoint=function() return {x=100,y=30.48,z=200} end
        '''+helpers+'''
          local function vrResult(ok,message) return vrJson({ok=ok,message=message}) end
        '''+command+''' getWaypoint=function(player,name) return vrCommand(player,'waypoint',name) end''')
        point=json.loads(self.lua.globals().getWaypoint('Alpha','Site'))
        self.assertTrue(point['ok'])
        self.assertEqual(point['missionVersion'],'1.15')
        self.assertEqual((point['latitude'],point['longitude'],point['elevationFt'],point['unitId']),(-12.5,145.25,100,123))
        self.lua.execute("units['[EA-18G] Alpha'].getID=function() return '123' end")
        self.assertEqual(json.loads(self.lua.globals().getWaypoint('Alpha','Site'))['unitId'],123)
        self.lua.execute("units['[EA-18G] Alpha'].getID=function() return 'invalid' end")
        invalid=json.loads(self.lua.globals().getWaypoint('Alpha','Site'))
        self.assertFalse(invalid['ok'])
        self.assertIn('v1.15',invalid['message'])
        self.assertTrue(self.lua.eval("AEA.jammers['[EA-18G] Alpha'].manualTargets.Site"))
        self.lua.execute("eligible['[EA-18G] Alpha']={}")
        self.assertFalse(json.loads(self.lua.globals().getWaypoint('Alpha','Site'))['ok'])
        self.assertFalse(json.loads(self.lua.globals().getWaypoint('Bravo','Site'))['ok'])

    def test_running_mission_version_is_reported_even_without_a_slot(self):
        self.assertEqual(json.loads(self.lua.globals().getStatus('Alpha'))['missionVersion'],'1.15')
        self.assertEqual(json.loads(self.lua.globals().getStatus('Unknown'))['missionVersion'],'1.15')

    def test_startup_log_and_api_metadata_identify_adapter_separately_from_protocol(self):
        source=Path('dcs/Growler_AEA_Script.lua').read_text()
        helpers=source[source.index('local function vrJsonString'):source.index('local function vrResult')]
        exports=source[source.index('GROWLER_AEA_VR_API={'):]
        self.lua.execute('versionLogs={}; env={info=function(message) versionLogs[#versionLogs+1]=message end}\n'+helpers+'\n'+exports)
        self.assertEqual(self.lua.globals().GROWLER_AEA_VR_API['missionVersion'],'1.15')
        self.assertEqual(self.lua.globals().GROWLER_AEA_VR_API['version'],1)
        self.assertIn('Mission adapter v1.15 loaded',self.lua.globals().versionLogs[1])

    def test_group_categories_use_attributes_and_unit_types_not_group_names(self):
        self.lua.execute("""
          Group={Category={SHIP=3}}
          function typed(kind,attributes,category)
            local unit=makeUnit(nil,19520,2000)
            unit.getTypeName=function() return kind end
            unit.hasAttribute=function(self,name) return attributes[name]==true end
            unit.getGroup=function() return {getCategory=function() return category or 2 end} end
            return unit
          end
          eligible['[EA-18G] Alpha']={
            MisleadingSeaName={targetName='MisleadingSeaName',minRangeNm=1,bestUnit=typed('Mod radar',{})},
            Ship={targetName='Ship',minRangeNm=2,bestUnit=typed('Ship',{},3)},
            Short={targetName='Short',minRangeNm=3,bestUnit=typed('Tor 9A331',{})},
            Battery={targetName='Battery',minRangeNm=4,bestUnit=typed('Radar',{['LR SAM']=true})},
            Early={targetName='Early',minRangeNm=5,bestUnit=typed('Radar',{EWR=true})}}
          local battery=eligible['[EA-18G] Alpha'].Battery.bestUnit
          battery.getGroup=function() return {getUnits=function() return {battery,typed('Early',{EWR=true})} end,getCategory=function() return 2 end} end
        """)
        categories={t['name']:t['category'] for t in json.loads(self.lua.globals().getTargets('Alpha'))}
        self.assertEqual(categories,{'MisleadingSeaName':'OTHER','Ship':'SEA','Short':'SHORAD','Battery':'SAM','Early':'EWR'})
        filtered=json.loads(self.lua.globals().getMap('Alpha',1,'EWR'))
        self.assertEqual(filtered['filter'],'EWR')
        self.assertEqual([c['name'] for c in filtered['contacts']],['Early'])

    def test_transmitter_height_is_exported_in_feet_msl(self):
        self.lua.execute("eligible['[EA-18G] Alpha'].Site.bestUnit.getPoint=function() return {x=19520,y=30.48,z=2000} end")
        snapshot=json.loads(self.lua.globals().getMap('Alpha',1,'ALL'))
        self.assertEqual(snapshot['contacts'][0]['heightFt'],100)
