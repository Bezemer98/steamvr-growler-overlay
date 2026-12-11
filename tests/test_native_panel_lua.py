import json
import math
from pathlib import Path
import unittest

from lupa.lua51 import LuaRuntime


class NativePanelLuaTests(unittest.TestCase):
    def test_esm_guide_toggle_is_local_and_tracks_freshness(self):
        contact=dict(name='Radar',northM=18520,eastM=0,selected=True,
            track=dict(id='T1',quality=2,state='FRESH',age=0))
        snapshot=dict(version=2,trackVersion=1,available=True,
            ownship=dict(northM=0,eastM=0,headingDeg=90),contacts=[contact])
        self.update(tactical=snapshot,targets=[dict(name='Radar',selected=True)])
        self.lua.execute('window.hotkey()')
        before=len(self.requests)
        self.lua.execute("findButton('GUIDE OFF').click()")
        self.assertEqual(len(self.requests),before)
        self.assertTrue(any(w['_mapLineRole']=='guide' and w['visible'] for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('GUIDE ON').click()")
        self.assertFalse(any(w['_mapLineRole']=='guide' and w['visible'] for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('GUIDE OFF').click(); now=now+.3; hook.onSimulationFrame()")
        contact['track']['state']='STALE'
        self.update(tactical=snapshot,targets=[dict(name='Radar',selected=True)])
        self.assertFalse(any(w['_mapLineRole']=='guide' and w['visible'] for _,w in self.lua.globals().widgets.items()))

    def test_bearing_track_pick_expand_and_silent_selection_use_normal_hsd_controls(self):
        contact = dict(name='Radar', displayName='Big Bird', selected=False,
            track=dict(id='T1',quality=1,state='FRESH',age=0,
                       bearing=dict(northM=0,eastM=0,deg=45)))
        snapshot = dict(version=2,trackVersion=1,available=True,
                        ownship=dict(northM=0,eastM=0),contacts=[contact])
        self.update(tactical=snapshot,targets=[dict(name='Radar',selected=False)])
        self.lua.execute('window.hotkey()')
        self.assertIn('RANGE UNKNOWN',self.lua.eval("findMapTarget('Radar').tooltip"))
        self.lua.execute("findButton('EXPAND x4').click(); findMapTarget('Radar').click()")
        self.assertTrue(self.lua.eval("findButton('EXPAND x4').visible"))
        self.assertFalse(any(r.get('action')=='target' for r in self.requests))
        self.lua.execute("findMapTarget('Radar').click()")
        self.assertEqual(self.requests[-1]['value'],'Radar')
        self.assertEqual(self.requests[-1]['action'],'target')
        # A silent track can outlive the current eligible target list. The
        # latest authoritative selection list still owns its picked outline.
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(tactical=snapshot,targets=[],status={
            'selectedTargets':self.lua.table_from(['Radar'])})
        self.assertEqual(self.lua.eval("findMapTarget('Radar').skin.skinData.states.released[1].bkg.center_top"),'0xe7eef4ff')
        self.assertIn('picked',self.lua.eval("findMapTarget('Radar').tooltip"))

    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.requests = []
        def encode(value):
            self.requests.append(dict(value))
            return 'encoded'
        self.lua.globals().encode = encode
        self.lua.globals().themePath = str(Path('dcs/Growler_NativeTheme.lua').resolve()).replace('\\','/')
        self.lua.globals().rendererPath = str(Path('dcs/Growler_MapRenderer.lua').resolve()).replace('\\','/')
        self.lua.globals().mapPath = str(Path('dcs/Growler_TacticalMap.lua').resolve()).replace('\\','/')
        self.lua.globals().backgroundPath = str(Path('dcs/Growler_MapBackground.lua').resolve()).replace('\\','/')
        self.lua.globals().framesPath = str(Path('dcs/Growler_LocalFrames.lua').resolve()).replace('\\','/')
        self.lua.execute('''
          local realLoadfile=loadfile
          loadfile=function(path,...)
            if path:find('Growler_LocalFrames.lua',1,true) then return realLoadfile(framesPath) end
            if path:find('Growler_NativeTheme.lua',1,true) then return realLoadfile(themePath) end
            if path:find('Growler_MapRenderer.lua',1,true) then return realLoadfile(rendererPath) end
            if path:find('Growler_MapBackground.lua',1,true) then return realLoadfile(backgroundPath) end
            if path=='MissionEditor/data/NewMap/Classifier.lua' then return function() return {layers={}} end end
            if path:find('Growler_TacticalMap.lua',1,true) then return realLoadfile(mapPath) end
            return realLoadfile(path,...)
          end
          now=100; widgets={}; incoming={}; forbidden=0
          function makeWidget(text)
            local w={text=text,visible=true,enabled=true,width=660,height=720}
            function w:setText(t) self.text=t end
            function w:setTooltipText(t) self.tooltip=t end
            function w:setEnabled(b) assert(type(b)=='boolean','DCS WidgetSetEnabled requires a boolean'); self.enabled=b end
            function w:setVisible(b)
              if self.text=='root' then assert(b,'Root shortcut host must stay visible') end
              self.visible=b
            end
            function w:getSkin()
              return self.skin or {skinData={states={released={{text={fontSize=12,lineHeight=0}}}}}}
            end
            function w:setSkin(skin) self.skin=skin end
            function w:setBounds(x,y,width,height) self.bounds={x=x,y=y,w=width,h=height} end
            function w:setAngle(a) self.angle=a end
            function w:setPivotPoint(x,y) self.pivot={x,y} end
            function w:setOpacity(value) self.opacity=value end
            function w:getWidgetCount() return #widgets end
            function w:getWidget(index) return widgets[index+1] end
            function w:getSize() return self.width,self.height end
            function w:setSize(width,height)
              self.width=width; self.height=height
              if self.sizeCallback then self.sizeCallback(self) end
            end
            function w:addSizeCallback(cb) self.sizeCallback=cb end
            function w:setResizable(value) self.resizable=value end
            function w:setHasCursor(value) self.hasCursor=value end
            function w:insertWidget(item,index) table.insert(widgets,index and index+1 or #widgets+1,item) end
            function w:removeWidget(item)
              for i,v in ipairs(widgets) do if v==item then table.remove(widgets,i); return end end
            end
            function w:addChangeCallback(cb) self.click=cb end
            function w:addHotKeyCallback(key,cb) self.hotkey=cb; self.key=key end
            function w:addCloseCallback(cb) self.close=cb end
            function w:destroy() self.destroyed=true end
            return w
          end
          io.open=function() return {read=function() return string.rep('a',64) end,close=function() end} end
          lfs={writedir=function() return 'unused/' end}
          log={INFO=1,ERROR=2,write=function() end}
          DCS={setUserCallbacks=function(h) hook=h end,
               lockKeyboardInput=function() forbidden=forbidden+1 end}
          rpcEvents={}
          net={lua2json=encode,json2lua=function() return response end,
               get_server_id=function() return 1 end, get_server_host=function() return serverEndpoint end,
               send_rpc_request=function() end, send_chat=function() error('Unexpected chat') end}
          package.loaded.RPC={method={},sendEvent=function(to,name,id)
            rpcEvents[#rpcEvents+1]={to=to,name=name,id=id}
          end}
          package.loaded['socket']={gettime=function() return now end,udp=function() return {
            setpeername=function(self,ip,port) assert(ip=='127.0.0.1' and port==44324); return true end,
            settimeout=function() end,send=function() end,
            receive=function() return table.remove(incoming,1) end
          } end}
          package.loaded['DialogLoader']={
            spawnDialogFromFile=function() window=makeWidget('root'); return window end,
            spawnWidget=function(name,spec)
              local w=makeWidget(spec.params.text); w.kind=spec.type; w.bounds=spec.params.bounds; return w
            end
          }
          package.loaded.Skin={getSkin=function() return {} end}
          package.loaded.OverlayWidget={new=function() error('Old OverlayWidget API must not be used') end}
          package.loaded.GUIMapView={new=function() error('Terrain must stay disabled') end}
          package.loaded.terrain={
            GetTerrainConfig=function(key) return {-1000000,0,1000000} end,
            convertMetersToLatLon=function(n,e) return 40+n/111000,30+e/111000 end}
          function findButton(label)
            for _,w in ipairs(widgets) do if w.kind=='Button' and (w.text==label or w._growlerEmitterTarget==label) then return w end end
            error('Button missing: '..label)
          end
          function findMapTarget(name)
            for _,w in ipairs(widgets) do if w.visible and w._growlerMapTarget==name then return w end end
            error('Map target missing: '..name)
          end
          function findControl(action,value)
            for _,w in ipairs(widgets) do
              if w._growlerAction==action and w._growlerValue==value then return w end
            end
            error('Control missing: '..action..'/'..value)
          end
        ''')
        self.load_hook()
        self.lua.execute('hook.onSimulationStart(); hook.onSimulationFrame()')

    def load_hook(self):
        self.lua.execute(Path('dcs/Growler_NativePanel.lua').read_text())

    def test_session_rpc_validates_local_key_and_current_server_sender(self):
        self.lua.execute("serverEndpoint='198.51.100.1:10308'; hook.onNetConnect(); hook.onSimulationFrame()")
        self.lua.globals().session = self.requests[-1]["session"]
        self.lua.globals().reply_id = self.requests[-1]["id"]
        self.lua.execute("""
          challenge=string.rep('b',32)
          reply=package.loaded.RPC.method.GrowlerEWReplyV1
          response={v=1,session=session,id=reply_id,status={},targets={},
                    ew_request={id=0,ticket=challenge}}
          incoming={'bad-key'}; hook.onSimulationFrame()
          assert(#rpcEvents==0)
          response.ew_token=string.rep('a',64)
          incoming={'valid'}; hook.onSimulationFrame()
          assert(#rpcEvents==1 and rpcEvents[1].name=='GrowlerEWHelloV1' and rpcEvents[1].to==1)
          reply(3,1,challenge,0,true,'foreign')
          reply(1,1,'old-challenge',0,true,'stale')
          now=now+0.3; hook.onSimulationFrame()
        """)
        self.assertNotIn("ew_reply", self.requests[-1])
        self.lua.execute("""
          reply(1,1,challenge,0,true,'g1-'..challenge)
          now=now+0.3; hook.onSimulationFrame()
        """)
        self.assertEqual(dict(self.requests[-1]["ew_reply"]), {
            "ticket": "b"*32, "ok": True, "payload": "g1-"+"b"*32})
        self.lua.execute("hook.onNetDisconnect(); reply(1,1,challenge,0,true,'late')")
        self.assertNotIn("ew_reply", self.requests[-1])
        self.assertFalse(self.requests[-1]["ew_active"])

    def update(self, ready=True, status=None, targets=None, tactical=None, accepted=None, locations=None, message="Live state", jet=None, dlink=None):
        session = self.requests[-1]['session']
        self.lua.globals().session = session
        self.lua.globals().reply_id = self.requests[-1]['id']
        self.lua.globals().is_ready = ready
        self.lua.globals().is_accepted = accepted
        self.lua.globals().testMessage = message
        def table(value):
            if isinstance(value,dict): return self.lua.table_from({k:table(v) for k,v in value.items()})
            if isinstance(value,list): return self.lua.table_from([table(v) for v in value])
            return value
        self.lua.globals().extraState = table(status or {})
        self.lua.globals().testLocations=table(locations or {})
        self.lua.globals().testMap=table(tactical or {'available':False,'message':'Map positions unavailable'})
        self.lua.globals().testJet=table(jet or {})
        self.lua.globals().testDlink=table(dlink or {})
        self.lua.globals().testTargets = self.lua.table_from([
            table(target) for target in (targets if targets is not None else [{'name':'SA-10 Group','selected':False}])])
        self.lua.execute('''
          response={v=1,ew_token=string.rep('a',64),session=session,id=reply_id,ready=is_ready,
                    status={xmit=false,targetingMode='MANUAL'},
                    targets=testTargets,map=testMap,locations=testLocations,message=testMessage,accepted=is_accepted,jet=testJet,dlink=testDlink}
          for key,value in pairs(extraState) do response.status[key]=value end
          incoming={'reply'}; hook.onSimulationFrame()
        ''')

    def esm_status(self, **extra):
        settings=dict(task='BALANCED',plan='ALL',goal='Q4',sharing='FLIGHT',fixMode='AUTO',assist='ASK',
            sector='ALL',heading=0,watch=[],trackCount=3,workload=38,revisit=2,available=1,
            focus=dict(id='T1',label='Big Bird',quality=3,age=0,held=False,watched=False,
                contributors=2,source='FUSED',tdoa=True,majorM=800,minorM=100,
                objectiveMet=False,limiting='COLLECTING'))
        settings.update(extra)
        return dict(esmSettingsVersion=4,esmSettingsTransportVersion=4,esmTrackVersion=1,esm=settings)

    def test_esm_mode_waits_for_confirmed_settings(self):
        self.update(status=self.esm_status())
        self.lua.execute("window.hotkey(); findButton('ESM').click(); findButton('WIDE 10 / 0.75x').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('esm_task','WIDE'))
        self.assertEqual(self.lua.eval("findButton('WIDE 10 / 0.75x').skin.skinData.states.released[1].bkg.center_top"),'0x344654ff')
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status=self.esm_status(task='WIDE'))
        self.assertEqual(self.lua.eval("findButton('WIDE 10 / 0.75x').skin.skinData.states.released[1].bkg.center_top"),'0x50dfb0ff')

    def test_esm_dropdown_selects_opaque_id_and_guide_stays_local(self):
        self.update(status=self.esm_status(task='FOCUS',options=[dict(id='T1',family='T1',label='Big Bird',quality=3)]))
        self.lua.execute("window.hotkey(); findButton('ESM').click()")
        self.lua.execute("for _,w in ipairs(widgets) do if w._growlerDropdownAction=='esm_focus1' then w.click(); break end end")
        self.assertFalse(self.lua.eval("findButton('WIDE 10 / 0.75x').enabled"))
        self.lua.execute("findButton('T1 | Big Bird | Q3').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('esm_focus1','T1'))
        before=len(self.requests)
        self.lua.execute("findButton('STATUS').click(); findButton('GUIDE OFF').click()")
        self.assertEqual(len(self.requests),before)

    def test_esm_compatibility_and_watchlist_cancel(self):
        self.lua.execute("window.hotkey(); findButton('ESM').click()")
        self.assertFalse(self.lua.eval("findButton('WIDE 10 / 0.75x').enabled"))
        self.update(status=self.esm_status(options=[dict(id='T1',family='T1',label='Big Bird',quality=3)]))
        self.lua.execute("for _,w in ipairs(widgets) do if w._growlerDropdownAction=='esm_plan' then w.click(); break end end")
        self.lua.execute("findButton('CUSTOM WATCHLIST').click(); findButton('[ ] T1 | Big Bird | Q3').click()")
        before=len(self.requests)
        self.lua.execute("findButton('CANCEL').click()")
        self.assertEqual(len(self.requests),before)
        self.assertFalse(any(r.get('action')=='esm_watch_set' for r in self.requests))

    def test_hsd_tdoa_and_shared_origin_remain_visible_with_dlink_hidden(self):
        track=dict(id='T1',quality=3,state='FRESH',age=0,source='FUSED',contributors=2,tdoa=True,
            tdoaRole='PARTNER',sharedBy='Enfield11',ellipse=dict(majorM=800,minorM=200,headingDeg=30))
        tactical=dict(version=2,trackVersion=1,available=True,ownship=dict(northM=0,eastM=0),
            contacts=[dict(name='Radar',displayName='Big Bird',northM=18520,eastM=0,track=track)])
        status=self.esm_status(tdoaUsed=1,tdoaSlots=[dict(id='T1',kind='PARTNER',label='Big Bird',
            sharedBy='Enfield11',status='FIX IN PROGRESS')])
        self.update(status=status,tactical=tactical)
        self.lua.execute("window.hotkey(); findButton('DL FLIGHT').click(); findButton('DL GLOBAL').click()")
        texts=[str(w['text']) for w in self.lua.globals().widgets.values() if w['visible']]
        self.assertIn('TDOA 1/2',texts)
        self.assertTrue(any('TDOA ACTIVE' in t and 'Shared by Enfield11' in t for t in texts))
        self.assertTrue(any(t.endswith(' TD') for t in texts))
        track['tdoa']=False
        self.lua.execute('now=now+.3; hook.onSimulationFrame()'); self.update(status=status,tactical=tactical)
        texts=[str(w['text']) for w in self.lua.globals().widgets.values() if w['visible']]
        self.assertTrue(any(t.endswith(' TD?') for t in texts))
        self.assertTrue(any('TDOA WAIT' in t for t in texts))
        self.lua.execute("findButton('MAP SET').click()")
        self.assertFalse(any(w['visible'] and w['text']=='TDOA 1/2' for w in self.lua.globals().widgets.values()))
    def test_empty_notice_does_not_hide_current_pilot_context(self):
        self.update(ready=False,status={},message='Relay unavailable')
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status=dict(player='Bravo',unit='[EA-18G]1-2'),message='')
        self.lua.execute('window.hotkey()')
        context=next(w for w in self.lua.globals().widgets.values() if w['bounds'] and w['bounds']['x']==198 and w['bounds']['y']==6)
        self.assertIn('Bravo',context['text'])

    def test_esm_threat_dropdown_exposes_jammer_categories(self):
        self.update(status=self.esm_status())
        self.lua.execute("window.hotkey(); findButton('ESM').click(); for _,w in ipairs(widgets) do if w._growlerDropdownAction=='esm_plan' then w.click(); break end end")
        texts={str(w['text']) for w in self.lua.globals().widgets.values() if w['visible']}
        self.assertTrue({'ALL','EWR','SAM','SHORAD','SEA','OTHER'}.issubset(texts))
        self.lua.execute("findButton('SEA').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('esm_plan','SEA'))

    def test_esm_events_page_selects_track_and_restores_normal_status_payload(self):
        status=self.esm_status(eventPage=1,eventTotal=5,events=[[7,120,'REACQUIRED','T1','Big Bird',0,0,0]])
        self.update(status=status)
        self.lua.execute("window.hotkey(); findButton('ESM').click(); findButton('EVENTS').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('esm_events','1'))
        row=next(w for w in self.lua.globals().widgets.values() if w['_growlerEventRow']==1)
        self.assertTrue(row['visible']); self.assertIn('REACQUIRED',row['text'])
        row['click']()
        self.assertEqual([(r['action'],r['value']) for r in self.requests[-2:]], [('esm_focus','T1'),('esm_events','0')])

    def test_tdoa_completion_uses_request_id_and_partner_release_only_dismisses_slot(self):
        status=self.esm_status(tdoaSlots=[dict(kind='OWN',id='T1',label='Big Bird',requestId='R7',goal=3,
            liveQuality=4,expiresIn=200,completed=120,status='OBJECTIVE MET - HOLD / RELEASE',autoRelease=False)])
        self.update(status=status)
        self.lua.execute("window.hotkey(); findButton('ESM').click(); findButton('TDOA').click(); findButton('HOLD TDOA').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('esm_tdoa_finish','R7:HOLD'))
        self.lua.execute("findButton('AUTO RELEASE OFF').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('esm_tdoa_auto','R7:ON'))
        status['esm']['tdoaSlots'][0]['kind']='PARTNER'
        self.lua.execute('now=now+.3; hook.onSimulationFrame()'); self.update(status=status)
        self.assertFalse(self.lua.eval("findButton('HOLD TDOA').enabled"))
        self.lua.execute("findButton('RELEASE').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('esm_tdoa1','NONE'))

    def test_fix_notice_is_once_per_live_event_and_not_replayed_when_reopened(self):
        status=self.esm_status(eventEpoch='mission/1',missionTime=110,alerts='FOCUSED')
        self.update(status=status)
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        status['esm']['notification']=[1,110,'FIX_READY','T1','Big Bird',4,200,50]
        self.update(status=status); self.lua.execute('window.hotkey()')
        context=next(w for w in self.lua.globals().widgets.values() if w['bounds'] and w['bounds']['x']==198 and w['bounds']['y']==6)
        self.assertIn('FIX READY',context['text'])
        self.assertIn('full size',context['tooltip'])
        self.lua.execute('now=now+7; hook.onSimulationFrame()')
        status['esm']['missionTime']=117
        self.update(status=status); self.lua.execute('window.hotkey(); window.hotkey()')
        self.assertNotIn('FIX READY',context['text'])
        status['esm']['eventEpoch']='mission/2'
        self.lua.execute('now=now+.3; hook.onSimulationFrame()'); self.update(status=status)
        self.assertNotIn('FIX READY',context['text'])

    def test_notification_preferences_wait_for_server_confirmation(self):
        self.update(status=self.esm_status(alerts='FOCUSED',sound='OFF',autoRelease='OFF'))
        self.lua.execute("window.hotkey(); findButton('ESM').click(); findButton('OPTIONS').click(); findControl('esm_sound','ON').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('esm_sound','ON'))
        self.assertTrue(self.lua.eval("findControl('esm_sound','OFF').enabled"))

    def test_simulated_partner_controls_have_feedback_on_ew_pages(self):
        self.lua.execute('window.hotkey()')
        for enabled,busy,used in [(True,True,2),(False,False,0),(True,False,1)]:
            self.lua.execute('now=now+.3; hook.onSimulationFrame()')
            self.update(status=self.esm_status(testReceiver=dict(enabled=enabled,busy=busy,used=used,live=enabled,
                pending=False,lastAction='Partner slots FREE')))
            self.lua.execute("findButton('ESM').click(); findButton('TDOA').click()")
            texts=[str(w['text']) for w in self.lua.globals().widgets.values() if w['visible']]
            self.assertTrue(any(('SIM PARTNER '+('ENABLED' if enabled else 'DISABLED')) in t for t in texts))
            self.assertTrue(any(('SIM '+('OFF' if not enabled else 'BUSY' if busy else 'ON')) in t for t in texts))

    def test_bearing_only_jet_selection_and_hsd_switch_keep_polling_without_commands(self):
        target=dict(name='Radar',selected=False,track=dict(id='T1',quality=1,age=0,bearing=dict(deg=45)))
        self.update(status=dict(waypointEstimateVersion=1,waypointExport=True),targets=[target])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click(); findButton('SEND TO JET').click()")
        self.assertIs(self.lua.eval("findButton('Radar').enabled"),False)
        before=len(self.requests)
        self.lua.execute("findButton('HSD').click(); now=now+.3; hook.onSimulationFrame()")
        self.assertGreater(len(self.requests),before)
        self.assertTrue(all(r['kind']=='poll' for r in self.requests[before:]))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status=dict(waypointEstimateVersion=1,waypointExport=True),targets=[target])
        self.assertIs(self.lua.eval("findButton('Radar').enabled"),False)

    def test_fragmented_snapshot_crosses_legacy_udp_limit_and_recovers_after_loss(self):
        from overlay.local_frames import datagrams
        def table(value):
            if isinstance(value,dict): return self.lua.table_from({k:table(v) for k,v in value.items()})
            if isinstance(value,list): return self.lua.table_from([table(v) for v in value])
            return value
        self.lua.globals().decodeWire=lambda raw:table(json.loads(raw))
        self.lua.execute('net.json2lua=decodeWire; now=now+.3; hook.onSimulationFrame()')
        def snapshot():
            return dict(v=1,session=self.requests[-1]['session'],id=self.requests[-1]['id'],ew_token='a'*64,
                local_frames=1,ready=True,connected=True,status=dict(ready=True,xmit=False,targetingMode='MANUAL'),
                targets=[dict(name='Radar '+str(i),displayName='Long emitter '+str(i),selected=False) for i in range(150)],
                map=dict(available=False),message='')
        payload=json.dumps(snapshot(),ensure_ascii=True,separators=(',',':')).encode('ascii')
        self.assertGreater(len(payload),8192)
        self.lua.globals().incoming=table([payload[:8192].decode('ascii')])
        self.lua.execute('hook.onSimulationFrame()')
        self.assertFalse(self.lua.eval("findControl('power','HIGH').enabled"))
        # A missing fragment must not partially apply state.
        packets=datagrams(payload)
        self.lua.globals().incoming=table([p.decode('ascii') for p in packets[:-1]])
        self.lua.execute('hook.onSimulationFrame()')
        self.assertFalse(self.lua.eval("findControl('power','HIGH').enabled"))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        packets=datagrams(json.dumps(snapshot(),separators=(',',':')).encode('ascii'))
        self.lua.globals().incoming=table([p.decode('ascii') for p in reversed(packets)])
        self.lua.execute('hook.onSimulationFrame()')
        self.assertTrue(self.lua.eval("findControl('power','HIGH').enabled"))

    def test_dlink_scope_and_inspection_do_not_send_target_commands(self):
        self.lua.execute('window.hotkey()')
        self.update(status={'ewDatalink':True},
            tactical={'available':True,'ownship':{'northM':0,'eastM':0},'contacts':[]},
            dlink={'available':True,'scope':'FLIGHT','omittedTracks':0,'omittedSelections':0,
                'wingmen':[{'id':'[EA-18G]1-2','label':'1-2','tx':False,'northM':10000,'eastM':8000,'headingDeg':90}],
                'targets':[{'name':'Remote','displayName':'SA-10','northM':16000,'eastM':15000}],
                'associations':[{'wingman':1,'target':1}]})
        self.assertTrue(self.lua.eval("findButton('DL INFO').enabled"))
        before=len(self.requests)
        self.lua.execute("findButton('DL INFO').click()")
        self.assertEqual(len(self.requests),before)
        self.assertIn('SA-10',self.lua.eval("findButton('1-2 STBY').tooltip"))
        self.lua.execute("findButton('DL FLIGHT').click()")
        self.assertEqual(self.requests[-1]['dlink_scope'],'GLOBAL')
        self.assertFalse(self.lua.eval("findButton('DL INFO').enabled"))
        self.lua.execute("findButton('DL GLOBAL').click()")
        self.assertEqual(self.requests[-1]['dlink_scope'],'OFF')

    def test_hotas_counter_toggles_once_and_ignores_relay_restart_baseline(self):
        self.update()
        self.lua.execute("""
          function hotas(epoch,count)
            now=now+0.3; hook.onSimulationFrame()
            response.id=response.id+1
            response.hotas_epoch=string.rep(epoch,16)
            response.hotas_count=count
            incoming={'reply'}; hook.onSimulationFrame()
          end
        """)
        self.lua.execute("hotas('a',0)")
        self.assertFalse(self.lua.eval("findButton('HIDE').visible"))
        self.lua.execute("hotas('a',1)")
        self.assertTrue(self.lua.eval("findButton('HIDE').visible"))
        self.lua.execute("hotas('a',1); hotas('b',9)")
        self.assertTrue(self.lua.eval("findButton('HIDE').visible"))
        self.lua.execute("hotas('b',10)")
        self.assertFalse(self.lua.eval("findButton('HIDE').visible"))
        self.assertEqual(self.requests[-1]['kind'],'poll')

    def test_native_button_event_sends_named_command_without_input_capture(self):
        self.update()
        self.lua.execute("findButton('TRANSMIT').click()")
        self.assertEqual(self.requests[-1]['action'], 'xmit')
        self.assertEqual(self.requests[-1]['value'], 'ON')
        self.assertEqual(self.lua.eval('forbidden'), 0)
        self.assertEqual(self.lua.eval('window.key'), 'Ctrl+Shift+J')
        self.lua.execute('window.hotkey()')
        self.assertTrue(self.lua.eval('window.hasCursor'))
        self.lua.execute('window.close(); window.hotkey()')
        self.assertTrue(self.lua.eval('window.hasCursor'))

    def test_unready_paused_and_stale_controls_cannot_send(self):
        count = len(self.requests)
        self.lua.execute("findButton('TRANSMIT').click()")
        self.assertEqual(len(self.requests), count)
        self.update()
        self.lua.execute("hook.onSimulationPause(); findButton('TRANSMIT').click()")
        self.assertEqual(len(self.requests), count)
        self.lua.execute("hook.onSimulationResume(); now=103; hook.onSimulationFrame()")
        count = len(self.requests)
        self.lua.execute("findButton('TRANSMIT').click()")
        self.assertEqual(len(self.requests), count)
        self.assertFalse(self.lua.eval("findButton('TRANSMIT').enabled"))

    def test_targets_and_mission_stop_follow_native_events(self):
        self.update()
        self.lua.execute("findButton('EMITTERS').click(); findButton('SA-10 Group').click()")
        self.assertEqual(self.requests[-1]['action'], 'target')
        self.lua.execute('window.hotkey(); hook.onSimulationStop()')
        self.assertFalse(self.lua.eval('window.hasCursor'))
        self.assertTrue(self.lua.eval('window.visible'))

    def test_dialog_is_nonmodal_and_uses_dcs_cursor(self):
        self.lua.execute(Path('dcs/Growler_NativePanel.dlg').read_text())
        self.assertTrue(self.lua.eval('dialog.params.hasCursor'))
        self.assertFalse(self.lua.eval('dialog.params.modal'))
        self.assertFalse(self.lua.eval('dialog.params.lockFlow'))
        self.assertEqual(self.lua.eval('dialog.params.bounds.w'), 660)
        self.assertEqual(self.lua.eval('dialog.params.bounds.h'), 720)
        self.assertTrue(self.lua.eval('dialog.params.resizable'))

    def test_edge_resize_scales_geometry_and_fonts_without_commands(self):
        count = len(self.requests)
        self.lua.execute('window.hotkey(); window:setSize(990,720)')
        self.assertEqual(self.lua.eval('window.height'), 1080)
        self.assertEqual(self.lua.eval("findButton('TRANSMIT').bounds.w"), 459)
        self.assertEqual(self.lua.eval("findButton('TRANSMIT').skin.skinData.states.released[1].text.fontSize"), 24)
        self.assertEqual(self.lua.eval("findButton('TRANSMIT').skin.skinData.states.released[1].text.lineHeight"), 0)
        self.assertEqual(len(self.requests), count)
        # A vertical edge must also determine the scale, without accumulated
        # rounding or multiplying already-scaled fonts on repeated drags.
        self.lua.execute('window:setSize(990,864)')
        self.assertEqual(self.lua.eval('window.width'), 792)
        self.assertEqual(self.lua.eval("findButton('TRANSMIT').skin.skinData.states.released[1].text.fontSize"), 19)
        self.lua.execute("findButton('1:1').click()")
        self.assertEqual(self.lua.eval('window.width'), 660)
        self.assertEqual(self.lua.eval('window.height'), 720)
        self.assertEqual(self.lua.eval("findButton('TRANSMIT').bounds.w"), 306)
        self.assertEqual(self.lua.eval("findButton('TRANSMIT').skin.skinData.states.released[1].text.fontSize"), 16)

    def test_resize_is_bounded_and_hidden_panel_has_no_resize_hit_targets(self):
        self.lua.execute('window.hotkey(); window:setSize(9999,720)')
        self.assertEqual(self.lua.eval('window.width'), 1188)
        self.assertEqual(self.lua.eval('window.height'), 1296)
        self.assertTrue(self.lua.eval('window.resizable'))
        self.lua.execute('window:setSize(1,1296); window.close()')
        self.assertEqual(self.lua.eval('window.width'), 396)
        self.assertFalse(self.lua.eval('window.resizable'))
        self.lua.execute('window.hotkey()')
        self.assertTrue(self.lua.eval('window.resizable'))

    def test_gui_failure_reports_to_relay_and_retries_without_partial_widgets(self):
        # Reload with delayed GUI availability, as at mission initialization.
        self.lua.execute('''
          local loader=package.loaded.DialogLoader
          originalSpawn=loader.spawnWidget
          loader.spawnWidget=function() error('GUI not initialized') end
        ''')
        self.lua.execute(Path('dcs/Growler_NativePanel.lua').read_text())
        self.lua.execute('now=110; hook.onMissionLoadEnd(); hook.onSimulationFrame()')
        self.assertFalse(self.requests[-1]['ui_ready'])
        self.assertIn('GUI not initialized', self.requests[-1]['ui_error'])
        self.lua.execute('package.loaded.DialogLoader.spawnWidget=originalSpawn; now=112.1; hook.onSimulationFrame()')
        self.assertTrue(self.requests[-1]['ui_ready'])
        self.assertEqual(self.requests[-1]['ui_error'], '')

    def test_new_workflows_keep_every_existing_action_and_value(self):
        from overlay.native_panel import VALUES
        offered = {}
        for _,widget in self.lua.globals().widgets.items():
            action, value = widget['_growlerAction'],widget['_growlerValue']
            if action is not None and not action.startswith(('esm_', 'pod_')):
                offered.setdefault(action,set()).add(value)
        self.assertEqual(offered, {k:v for k,v in VALUES.items() if k!="f10_markers" and not k.startswith(("esm_", "pod_"))})

    def jamming_status(self, pods=None, **extra):
        status=dict(jammingVersion=1,jammingTransportVersion=1,podAssignmentVersion=1,podAssignmentTransportVersion=1,barrageMinQuality=3,
            loadoutSource='LIVE',loadoutAuto=True,preset='OFFENSIVE',
            jammingPods=pods if pods is not None else [
                dict(id='P3',type='ALQ249_MID',band='X',mode='BARRAGE',role='ATTACK',
                    power='NORM',heat=42,capacity=2,used=2,state='WAIT_QUALITY',analysis=0),
                dict(id='P6',type='ALQ99_LOW',band='L_S',mode='BARRAGE',role='ATTACK',
                    power='LOW',heat=25,capacity=2,used=1,state='READY',analysis=0),
                dict(id='P9',type='ALQ99_HIGH',band='X',mode='DECEPTION',role='PROTECT',
                    power='HIGH',heat=31,capacity=1,used=1,state='ANALYSING',analysis=65,channels=[['T21','Fire Dome','ANALYSING',4,65,32]])])
        status.update(extra)
        return status

    def test_jamming_pod_selection_is_local_and_commands_wait_for_authority(self):
        status=self.jamming_status()
        self.update(status=status)
        self.lua.execute("window.hotkey(); findButton('OPERATE').click()")
        bands={w['text'] for _,w in self.lua.globals().widgets.items()
               if w['visible'] and w['_growlerAction']=='pod_band' and str(w['_growlerValue']).startswith('P3:')}
        self.assertEqual(bands,{'L / S','C','X'})
        before=len(self.requests)
        self.lua.execute("findButton('CONFIGURE').click(); findButton('P6 | ALQ-99 LOW').click(); findButton('OPERATE').click()")
        self.assertEqual(len(self.requests),before)
        bands={w['text'] for _,w in self.lua.globals().widgets.items()
               if w['visible'] and w['_growlerAction']=='pod_band' and str(w['_growlerValue']).startswith('P6:')}
        self.assertEqual(bands,{'VHF / UHF','L / S'})
        self.lua.execute("findControl('pod_band','P6:VHF_UHF').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('pod_band','P6:VHF_UHF'))
        # A submitted selection stays on the server-confirmed band.
        selected=self.lua.eval("findControl('pod_band','P6:L_S').skin.skinData.states.released[1].bkg.center_top")
        self.assertEqual(selected,'0x50dfb0ff')
        status['jammingPods'][1]['band']='VHF_UHF'
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status=status)
        self.assertEqual(self.lua.eval("findControl('pod_band','P6:VHF_UHF').skin.skinData.states.released[1].bkg.center_top"),'0x50dfb0ff')

    def test_deception_disables_power_and_barrage_while_protecting(self):
        self.update(status=self.jamming_status())
        self.lua.execute("window.hotkey(); findButton('OPERATE').click(); findButton('P9 | ALQ-99 HIGH').click()")
        self.assertFalse(self.lua.eval("findControl('pod_power','P9:HIGH').enabled"))
        self.assertFalse(self.lua.eval("findControl('pod_mode','P9:BARRAGE').enabled"))
        before=len(self.requests)
        self.lua.execute("findControl('pod_power','P9:LOW').click(); findControl('pod_mode','P9:BARRAGE').click()")
        self.assertEqual(len(self.requests),before)
        self.lua.execute("findControl('pod_role','P9:ATTACK').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('pod_role','P9:ATTACK'))
        self.assertTrue(any('ANALYSING 65%' in str(w['text']) for _,w in self.lua.globals().widgets.items()))

    def test_pod_controls_require_both_capabilities_and_hide_legacy_band(self):
        self.update(status=self.jamming_status(jammingTransportVersion=0))
        self.lua.execute("window.hotkey(); findButton('OPERATE').click()")
        self.assertFalse(self.lua.eval("findControl('pod_mode','P3:DECEPTION').enabled"))
        self.assertFalse(self.lua.eval("findControl('band','BOTH').visible"))
        before=len(self.requests)
        self.lua.execute("findControl('pod_mode','P3:DECEPTION').click()")
        self.assertEqual(len(self.requests),before)
        self.assertTrue(any(w['visible'] and w['text']=='UPDATE SERVER AND CLIENT FOR POD CONTROLS'
                            for _,w in self.lua.globals().widgets.items()))

    def test_no_pod_state_cannot_start_transmission_and_removal_reselects(self):
        self.update(status=self.jamming_status())
        self.lua.execute("window.hotkey(); findButton('OPERATE').click(); findButton('P9 | ALQ-99 HIGH').click(); now=now+.3; hook.onSimulationFrame()")
        status=self.jamming_status(); status['jammingPods']=status['jammingPods'][:1]
        self.update(status=status)
        self.assertTrue(self.lua.eval("findControl('pod_mode','P3:DECEPTION').enabled"))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status=self.jamming_status(pods=[]))
        self.assertFalse(self.lua.eval("findControl('xmit','ON').enabled"))
        before=len(self.requests)
        self.lua.execute("findControl('xmit','ON').click()")
        self.assertEqual(len(self.requests),before)
        self.assertTrue(any(w['visible'] and w['text']=='NO JAMMER PODS AVAILABLE'
                            for _,w in self.lua.globals().widgets.items()))

    def test_manual_pod_subtype_control_is_disabled_for_detected_loadouts(self):
        status=self.jamming_status(loadoutSource='MANUAL',loadoutAuto=False)
        self.update(status=status)
        self.lua.execute("window.hotkey(); findButton('CONFIGURE').click(); findButton('P6 | ALQ-99 LOW').click()")
        self.assertTrue(self.lua.eval("findControl('pod_type','P6:ALQ99_HIGH').enabled"))
        self.lua.execute("findControl('pod_type','P6:ALQ99_HIGH').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('pod_type','P6:ALQ99_HIGH'))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        status.update(loadoutSource='LIVE',loadoutAuto=True)
        self.update(status=status)
        self.assertFalse(self.lua.eval("findControl('pod_type','P6:ALQ99_HIGH').enabled"))
        before=len(self.requests)
        self.lua.execute("findControl('pod_type','P6:ALQ99_HIGH').click()")
        self.assertEqual(len(self.requests),before)

    def test_pod_controls_disable_when_unready_paused_or_stale(self):
        self.update(status=self.jamming_status())
        self.lua.execute("window.hotkey(); findButton('OPERATE').click(); hook.onSimulationPause()")
        self.assertFalse(self.lua.eval("findControl('pod_mode','P3:DECEPTION').enabled"))
        before=len(self.requests)
        self.lua.execute("findControl('pod_mode','P3:DECEPTION').click()")
        self.assertEqual(len(self.requests),before)
        self.lua.execute('hook.onSimulationResume(); now=now+.3; hook.onSimulationFrame()')
        self.update(ready=False,status=self.jamming_status())
        self.assertFalse(self.lua.eval("findControl('pod_mode','P3:DECEPTION').enabled"))
        before=len(self.requests)
        self.lua.execute("findControl('pod_mode','P3:DECEPTION').click()")
        self.assertEqual(len(self.requests),before)

    def test_jam_report_omission_is_disclosed_and_esm_missing_detail_cannot_mutate(self):
        status={**self.jamming_status(jamReportsOmitted=4),**self.esm_status(detailOmitted=True)}
        status['esm'].pop('focus',None)
        self.update(status=status)
        self.lua.execute("window.hotkey(); findButton('OPERATE').click()")
        self.assertTrue(any(w['visible'] and '4 REPORTS OMITTED' in str(w['tooltip'])
                            for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('ESM').click()")
        self.assertTrue(any(w['visible'] and 'Detail exceeds reply capacity' in str(w['text'])
                            for _,w in self.lua.globals().widgets.items()))
        before=len(self.requests)
        self.lua.execute("findControl('esm_task','WIDE').click()")
        self.assertEqual(len(self.requests),before)

    def test_manual_workflow_navigates_but_waits_for_server_state(self):
        self.update(status={'targetingMode':'AUTO'})
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click(); findButton('PICK MANUALLY').click()")
        self.assertEqual(self.requests[-1]['action'], 'targeting')
        self.assertEqual(self.requests[-1]['value'], 'MANUAL')
        self.assertTrue(self.lua.eval("findButton('PICK MANUALLY').visible"))
        self.assertFalse(self.lua.eval("findButton('SA-10 Group').enabled"))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'targetingMode':'MANUAL'})
        self.assertTrue(self.lua.eval("findButton('SA-10 Group').enabled"))

    def test_cooldown_and_empty_list_explain_why_actions_are_unavailable(self):
        self.update(status={'lockoutSeconds':12}, targets=[])
        self.assertFalse(self.lua.eval("findButton('TRANSMIT').enabled"))
        count=len(self.requests)
        self.lua.execute("findButton('TRANSMIT').click(); window.hotkey(); findButton('EMITTERS').click()")
        self.assertEqual(len(self.requests),count)
        self.assertFalse(self.lua.eval("findButton('Previous').enabled"))
        self.assertFalse(self.lua.eval("findButton('Next').enabled"))
        self.assertFalse(self.lua.eval("findButton('Clear selection').enabled"))
        self.assertTrue(any(w['visible'] and 'No emitters available' in str(w['text'])
                            for _,w in self.lua.globals().widgets.items()))

    def test_reset_requires_confirmation_and_expires(self):
        self.update()
        count=len(self.requests)
        self.lua.execute("findButton('RESET JAMMER SETTINGS').click()")
        self.assertEqual(len(self.requests),count)
        self.lua.execute("findButton('CONFIRM RESET').click()")
        self.assertEqual(self.requests[-1]['action'],'reset_defaults')
        self.lua.execute("findButton('RESET JAMMER SETTINGS').click(); now=now+6; hook.onSimulationFrame()")
        self.update()
        count=len(self.requests)
        self.lua.execute("findButton('RESET JAMMER SETTINGS').click()")
        self.assertEqual(len(self.requests),count)

    def test_auto_map_markers_inspect_without_silently_changing_targeting_mode(self):
        self.update(status={'targetingMode':'AUTO'},tactical={'available':True,'ownship':{'northM':0,'eastM':0,'headingDeg':90},
                              'contacts':[{'name':'SA-10 Group','northM':18520,'eastM':18520,'selected':True}],'total':1})
        self.lua.execute("window.hotkey(); findButton('HSD').click()")
        count=len(self.requests)
        self.lua.execute("findMapTarget('SA-10 Group').click()")
        self.assertEqual(len(self.requests),count)
        self.assertTrue(any('BRG 045' in str(w['tooltip']) for _,w in self.lua.globals().widgets.items()))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.assertTrue(self.requests[-1]['map_visible'])
        self.lua.execute("findButton('OPERATE').click(); now=now+.3; hook.onSimulationFrame()")
        self.assertTrue(self.requests[-1]['map_visible'])
        self.lua.execute('window.close(); now=now+.3; hook.onSimulationFrame()')
        self.assertFalse(self.requests[-1]['map_visible'])

    def test_map_resizes_with_panel_and_removes_unavailable_positions(self):
        self.update(tactical={'available':True,'ownship':{'northM':0,'eastM':0},
                              'contacts':[{'name':'Site','northM':18520,'eastM':0,'selected':True}]})
        self.lua.execute("window.hotkey(); findButton('HSD').click(); window:setSize(990,720)")
        self.assertEqual(self.lua.eval("findMapTarget('Site').bounds.w"),39)
        lines=[w for _,w in self.lua.globals().widgets.items() if w['_mapLine'] and w['visible']]
        self.assertGreater(len(lines),0)
        self.assertTrue(all(w['skin']['skinData']['states']['released'][1]['picture']['file'].endswith('Growler_MapPixel.png') for w in lines))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(tactical={'available':False,'message':'Stale positions'})
        self.assertTrue(all(not w['visible'] for w in lines))
        self.assertFalse(any(w['visible'] and w['_growlerMapTarget']=='Site'
                             for _,w in self.lua.globals().widgets.items()))

    def test_clean_map_segments_use_dcs_rotation_and_reach_their_endpoints(self):
        # Northwest transmitter reproduces the screenshot's mirrored bearing line.
        self.update(tactical={'available':True,'ownship':{'northM':0,'eastM':0,'headingDeg':291},
            'contacts':[{'name':'SA10','northM':33186,'eastM':-86451,'selected':True}]}, targets=[{'name':'SA10','selected':True}])
        self.lua.execute("window.hotkey(); findButton('HSD').click(); expected=assert(loadfile(mapPath))().scene(testMap,50,nil)")
        expected=list(self.lua.globals().expected['lines'].values())
        for width,scale in [(396,.6),(660,1),(990,1.5),(1188,1.8)]:
            self.lua.execute(f'window:setSize({width},window.height)')
            lines=[w for _,w in self.lua.globals().widgets.items() if w['_mapLine'] and w['visible']]
            self.assertEqual(len(lines),len(expected))
            for widget,line in zip(lines,expected):
                bounds=widget['bounds']
                # DCS Static positive angles rotate counterclockwise on screen.
                angle=math.radians(-widget['angle'])
                endpoint=(bounds['x']+bounds['w']*math.cos(angle),bounds['y']+bounds['w']*math.sin(angle))
                wanted=((20+line['x2'])*scale,(166+line['y2'])*scale)
                self.assertLess(math.dist(endpoint,wanted),3)
                if line['role']=='focus': selected_endpoint=endpoint
            marker=self.lua.eval("findMapTarget('SA10')")['bounds']
            self.assertLess(math.dist(selected_endpoint,(marker['x']+marker['w']/2,marker['y']+marker['h']/2)),3)
        self.assertFalse(any(w['kind']=='Button' and str(w['text']).startswith('BG:') for _,w in self.lua.globals().widgets.items()))

    def test_hsd_selected_contact_strip_has_an_empty_state(self):
        self.update(tactical={'available':True,'ownship':{'northM':0,'eastM':0},'contacts':[]})
        self.lua.execute('window.hotkey()')
        self.assertFalse(any(w['visible'] and str(w['text']).startswith('COORD:') for _,w in self.lua.globals().widgets.items()))
        self.assertTrue(any(w['visible'] and w['bounds']['y']>=632 and w['text']=='No eligible emitter positions.'
                            for _,w in self.lua.globals().widgets.items()))

    def test_hsd_emitter_names_and_settings_use_separate_plot_space(self):
        self.update(tactical={'available':True,'ownship':{'northM':0,'eastM':0},
                              'contacts':[{'name':'Site','displayName':'SA-10','northM':18520,'eastM':0}]},
                    targets=[{'name':'Site','harmCodes':'104/107'}])
        self.lua.execute("window.hotkey(); findButton('MAP SET').click()")
        def visible_label(text):
            return next(w for w in self.lua.globals().widgets.values()
                        if w['visible'] and w['kind']=='Static' and w['text']==text)
        name=visible_label('SA-10')
        marker=self.lua.eval("findMapTarget('Site').bounds")
        self.assertLessEqual(name['bounds']['y']+name['bounds']['h'],marker['y'])
        self.assertIsNone(name['skin']['skinData']['states']['released'][1]['bkg'])
        controls=[w['bounds'] for w in self.lua.globals().widgets.values()
                  if w['visible'] and w['bounds'] and w['bounds']['y']>=666]
        self.assertGreaterEqual(len(controls),2)
        self.assertTrue(all(b['y']+b['h']<=self.lua.eval('window.height')-28 for b in controls))
        for left,right in zip(sorted(controls,key=lambda b:b['x']),sorted(controls,key=lambda b:b['x'])[1:]):
            self.assertLessEqual(left['x']+left['w'],right['x'])
        self.lua.execute("for _,w in ipairs(widgets) do if w.visible and w.text=='NORMAL' then w.click(); break end end")
        visible_label('SA-10 [104/107]')

    def test_hsd_target_pick_waits_for_server_confirmation_and_ignores_double_click(self):
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},
                  'contacts':[{'name':'Site','northM':18520,'eastM':0,'selected':False}]}
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':False}])
        self.lua.execute('window.hotkey()')
        self.assertTrue(self.lua.eval("findMapTarget('Site').visible"))  # HSD opens by default.
        count=len(self.requests)
        self.lua.execute("findMapTarget('Site').click(); findMapTarget('Site').click()")
        self.assertEqual(len(self.requests),count+1)
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('target','Site'))
        self.assertEqual(self.lua.eval("findMapTarget('Site').text"),'*')
        self.assertFalse(self.lua.eval("findMapTarget('Site').enabled"))
        self.assertTrue(self.lua.eval("findButton('EXPAND x4').enabled"))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        # An old map snapshot must not override the fresher STATUS target selection.
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':False}],
                    status={'targets':self.lua.table_from([self.lua.table_from({'name':'Site','selected':True})])})
        self.assertEqual(self.lua.eval("findMapTarget('Site').text"),'1')
        self.assertTrue(self.lua.eval("findMapTarget('Site').enabled"))
        self.assertTrue(self.lua.eval("findButton('EXPAND x4').enabled"))
        self.assertEqual(self.lua.eval("findMapTarget('Site').skin.skinData.states.released[1].text.color"),'0xe7eef4ff')
        self.lua.execute("findMapTarget('Site').click()")
        self.assertEqual(self.requests[-1]['value'],'Site')
        self.assertEqual(len([r for r in self.requests if r.get('action')=='target']),2)

    def test_hsd_expand_mode_chooses_entities_without_changing_manual_picks(self):
        snapshot={'available':True,'unit':'Growler','ownship':{'northM':0,'eastM':0},
                  'contacts':[{'name':'Anchor','northM':100000,'eastM':10000,'selected':False},
                              {'name':'Neighbor','northM':100300,'eastM':10400,'selected':True}]}
        targets=[{'name':'Anchor','selected':False},{'name':'Neighbor','selected':True}]
        self.update(tactical=snapshot,targets=targets,status={'unit':'Growler'})
        self.lua.execute('window.hotkey()')
        count=len(self.requests)
        self.lua.execute("findButton('EXPAND x4').click()")
        self.assertIsNotNone(self.lua.eval("findButton('CANCEL EXPAND')"))
        self.assertEqual(len(self.requests),count)
        self.lua.execute("findMapTarget('Anchor').click()")
        self.assertIsNotNone(self.lua.eval("findButton('RETURN')"))
        bounds=self.lua.eval("findMapTarget('Anchor').bounds")
        self.assertEqual((bounds['x']+13,bounds['y']+13),(330,397))
        self.assertTrue(any(w['visible'] and '12.5 NM'==w['text'] for _,w in self.lua.globals().widgets.items()))
        self.assertTrue(any(w['visible'] and 'OWN AIRCRAFT OUTSIDE EXPAND'==w['text'] for _,w in self.lua.globals().widgets.items()))
        self.assertEqual(len(self.requests),count)
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        snapshot['contacts'][0]['northM']+=1852
        self.update(tactical=snapshot,targets=targets,status={'unit':'Growler'})
        bounds=self.lua.eval("findMapTarget('Anchor').bounds")
        self.assertEqual((bounds['x']+13,bounds['y']+13),(330,397))
        count=len(self.requests)
        self.assertEqual(self.lua.eval("findMapTarget('Neighbor').text"),'1')
        self.lua.execute("findMapTarget('Neighbor').click()")
        self.assertEqual(len(self.requests),count+1)
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('target','Neighbor'))
        self.assertIsNotNone(self.lua.eval("findButton('RETURN')"))
        bounds=self.lua.eval("findMapTarget('Anchor').bounds")
        self.assertEqual((bounds['x']+13,bounds['y']+13),(330,397))
        count=len(self.requests)
        self.lua.execute("findButton('RETURN').click()")
        self.assertTrue(any(w['visible'] and '50 NM'==w['text'] for _,w in self.lua.globals().widgets.items()))
        self.assertTrue(any(w['visible'] and 'YOU'==w['text'] for _,w in self.lua.globals().widgets.items()))
        self.assertEqual(len(self.requests),count)
        self.lua.execute("findMapTarget('Neighbor').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('target','Neighbor'))

    def test_hsd_expand_can_be_cancelled_without_a_pick_and_works_in_auto_mode(self):
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},
                  'contacts':[{'name':'Site','northM':18520,'eastM':0,'selected':False}]}
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':False}],status={'targetingMode':'AUTO'})
        self.lua.execute('window.hotkey()')
        count=len(self.requests)
        self.lua.execute("findButton('EXPAND x4').click(); findButton('CANCEL EXPAND').click()")
        self.assertIsNotNone(self.lua.eval("findButton('EXPAND x4')"))
        self.lua.execute("findButton('EXPAND x4').click(); findMapTarget('Site').click()")
        self.assertIsNotNone(self.lua.eval("findButton('RETURN')"))
        self.assertEqual(len(self.requests),count)

    def test_hsd_manual_mode_and_pause_gates_target_commands(self):
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},
                  'contacts':[{'name':'Site','northM':18520,'eastM':0,'selected':False}]}
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':False}],status={'targetingMode':'AUTO'})
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click(); findButton('PICK MANUALLY').click(); findButton('HSD').click(); findMapTarget('Site').click()")
        self.assertEqual(self.requests[-1]['action'],'targeting')
        self.assertEqual(self.requests[-1]['value'],'MANUAL')
        self.assertFalse(any(r.get('action')=='target' for r in self.requests))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':False}],status={'targetingMode':'MANUAL'})
        count=len(self.requests)
        self.lua.execute("hook.onSimulationPause(); findMapTarget('Site').click()")
        self.assertEqual(len(self.requests),count)
        self.lua.execute("hook.onSimulationResume(); findMapTarget('Site').click()")
        self.assertEqual(self.requests[-1]['action'],'target')

    def test_targeting_controls_only_offer_manual_and_transmit_waits_for_confirmation(self):
        self.update(status={'targetingMode':'AUTO'})
        self.lua.execute('window.hotkey()')
        offered=[w['_growlerValue'] for _,w in self.lua.globals().widgets.items() if w['_growlerAction']=='targeting']
        self.assertEqual(offered,['MANUAL'])
        self.assertFalse(any(w['text'] in ('AUTO SELECT','AUTO TARGET') for _,w in self.lua.globals().widgets.items()))
        self.assertFalse(self.lua.eval("findButton('TRANSMIT').enabled"))
        self.assertFalse(self.lua.eval("findButton('TX OFF / START').enabled"))
        count=len(self.requests)
        self.lua.execute("findButton('TRANSMIT').click(); findButton('TX OFF / START').click()")
        self.assertEqual(len(self.requests),count)
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'targetingMode':'MANUAL'})
        count=len(self.requests)
        self.lua.execute("findButton('MAP SET').click()")
        self.assertEqual(len(self.requests),count)
        self.assertTrue(self.lua.eval("findButton('TRANSMIT').enabled"))

    def test_three_target_cards_are_visible_on_all_tabs(self):
        reports=self.lua.table_from(['Site 291'+chr(176)+' 46nm JAMMED 8s','Neighbor 290'+chr(176)+' 45nm REACQ 3s','Third 289'+chr(176)+' 44nm BURNTHROUGH','Fourth 288'+chr(176)+' 43nm JAMMED 5s'])
        self.update(status={'xmit':True,'jammedSams':reports})
        self.lua.execute('window.hotkey()')
        for page in ['HSD','OPERATE','EMITTERS','CONFIGURE','DISPLAY']:
            self.lua.execute(f"findButton('{page}').click()")
            cards=[w for _,w in self.lua.globals().widgets.items() if w['visible'] and w['text'] in ['1 | Site','2 | Neighbor','3 | Third']]
            self.assertEqual(len(cards),3)
            self.assertEqual([w['bounds']['x'] for w in cards],[20,230,440])
            self.assertFalse(any(w['visible'] and 'Fourth' in str(w['text']) for _,w in self.lua.globals().widgets.items()))

    def test_hsd_stale_positions_and_aircraft_change_clear_expansion(self):
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},
                  'contacts':[{'name':'Site','northM':100000,'eastM':10000,'selected':True}]}
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':True}],status={'unit':'First'})
        self.lua.execute("window.hotkey(); findButton('EXPAND x4').click(); findMapTarget('Site').click(); now=now+.3; hook.onSimulationFrame()")
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':True}],status={'unit':'Second'})
        self.assertIsNotNone(self.lua.eval("findButton('EXPAND x4')"))
        self.lua.execute("findButton('EXPAND x4').click(); findMapTarget('Site').click(); now=now+.3; hook.onSimulationFrame()")
        self.update(tactical={'available':False,'message':'Waiting for fresh positions'})
        self.assertFalse(self.lua.eval("findButton('EXPAND x4').enabled"))
        self.assertFalse(any(w['visible'] and w['_growlerMapTarget'] for _,w in self.lua.globals().widgets.items()))

    def test_header_stop_remains_available_during_cooldown(self):
        self.update(status={'xmit':True,'lockoutSeconds':12})
        self.lua.execute('window.hotkey()')
        self.assertTrue(self.lua.eval("findButton('COOLDOWN').enabled"))
        self.lua.execute("findButton('COOLDOWN').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('xmit','OFF'))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'xmit':False,'lockoutSeconds':12})
        count=len(self.requests)
        self.lua.execute("findButton('COOLDOWN').click()")
        self.assertEqual(len(self.requests),count)

    def test_rejected_hsd_pick_releases_pending_without_retry(self):
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},
                  'contacts':[{'name':'Site','northM':18520,'eastM':0,'selected':False}]}
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':False}])
        self.lua.execute("window.hotkey(); findMapTarget('Site').click()")
        self.assertFalse(self.lua.eval("findMapTarget('Site').enabled"))
        count=len(self.requests)
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':False}],accepted=False)
        self.assertTrue(self.lua.eval("findMapTarget('Site').enabled"))
        self.assertEqual(self.lua.eval("findMapTarget('Site').text"),'')
        self.assertEqual(len(self.requests),count)

    def test_hsd_contact_names_stay_single_line_with_zero_padding_at_all_sizes(self):
        # Reproduce the short clustered names that wrapped/clipped in native VR.
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},'contacts':[
            {'name':'SA10','northM':100000,'eastM':0,'selected':True},
            {'name':'Type52','northM':100200,'eastM':350,'selected':True},
            {'name':'Type71','northM':100000,'eastM':200,'selected':True}]}
        self.update(tactical=snapshot,status={'targetingMode':'AUTO'})
        self.lua.execute("window.hotkey(); findButton('+').click(); findButton('+').click(); findButton('EXPAND x4').click(); findMapTarget('Type71').click()")
        for width in [396,528,660,792,990,1188]:
            self.lua.execute(f'window:setSize({width},window.height)')
            labels={w['text']:w for _,w in self.lua.globals().widgets.items()
                    if w['visible'] and w['kind']=='Static' and w['text'] in ['SA10','Type52','Type71']}
            self.assertEqual(set(labels),{'SA10','Type52','Type71'})
            for text,widget in labels.items():
                skin=widget['skin']['skinData']
                self.assertFalse(skin['params']['textWrapping'])
                self.assertTrue(all(n==0 for n in skin['params']['insets'].values()))
                font=skin['states']['released'][1]['text']['fontSize']
                self.assertGreaterEqual(widget['bounds']['w'],len(text)*font)
                self.assertGreaterEqual(widget['bounds']['h'],font+3)
                self.assertNotIn('\n',text)

    def test_status_icons_use_actual_reports_and_clear_when_transmission_stops(self):
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},'contacts':[
            {'name':n,'northM':100000+i*1000,'eastM':20000,'selected':True}
            for i,n in enumerate(['Burn','Eccm','Jam','Unknown'])]}
        targets=[{'name':c['name'],'selected':True} for c in snapshot['contacts']]
        reports=self.lua.table_from(['Burn 272'+chr(176)+' 31nm BURNTHROUGH','Eccm 272'+chr(176)+' 31nm REACQ 3s','Jam 272'+chr(176)+' 31nm JAMMED 5s'])
        self.update(tactical=snapshot,targets=targets,status={'xmit':True,'jammedSams':reports})
        self.lua.execute('window.hotkey()')
        expected={'Burn':'0xff9ca4ff','Eccm':'0xffcc75ff','Jam':'0x50dfb0ff','Unknown':'0xe7eef4ff'}
        for name,color in expected.items():
            self.assertEqual(self.lua.eval(f"findMapTarget('{name}').skin.skinData.states.released[1].text.color"),color)
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(tactical=snapshot,targets=targets,status={'xmit':False,'jammedSams':reports})
        self.assertEqual(self.lua.eval("findMapTarget('Jam').skin.skinData.states.released[1].text.color"),'0xe7eef4ff')

    def test_band_is_in_operate_and_f10_is_the_only_emitter_visibility_option(self):
        self.update(status={'f10Available':True,'f10Markers':False})
        self.lua.execute("window.hotkey(); findButton('OPERATE').click()")
        self.assertTrue(self.lua.eval("findControl('band','S-BAND').visible"))
        self.lua.execute("findButton('EMITTERS').click(); findButton('SHOW ON F10: OFF').click()")
        self.assertEqual((self.requests[-1]['action'],self.requests[-1]['value']),('f10_markers','ON'))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'f10Available':True,'f10Markers':True})
        self.lua.execute("findButton('SHOW ON F10: ON').click()")
        self.assertEqual(self.requests[-1]['value'],'OFF')
        self.assertFalse(any(w['text'] in ['STICKY','CLEAR MARKERS','RWR / HTS FEED'] for _,w in self.lua.globals().widgets.items()))

    def test_emitters_coordinates_use_paged_positions_and_request_updates(self):
        self.update(targets=[{'name':'Site','selected':False,'track':dict(id='T8',quality=3,northM=100,eastM=200,latitude=41.25,longitude=32.5,age=2)}],status={'unit':'A','transmitterLocations':True},
                    locations={'available':True,'page':1,'unit':'A','contacts':[{'name':'Site','northM':111000,'eastM':222000}]})
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click(); now=now+.3; hook.onSimulationFrame()")
        self.assertTrue(self.requests[-1]['map_visible'])
        self.assertEqual(self.requests[-1]['map_page'],1)
        self.assertTrue(any('T8 Q3' in str(w['text']) and 'EST 41.25000 / 32.50000' in str(w['text']) for w in self.lua.globals().widgets.values()))

    def test_emitters_show_harm_ids_after_name_and_commands_keep_original_name(self):
        self.update(targets=[{'name':'SA-10 Battery','selected':False,'rangeNm':23.4,'harmCodes':'103/104/110'},
                             {'name':'Unknown transmitter','selected':False,'harmCodes':''}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        row=self.lua.eval("findButton('SA-10 Battery')")
        self.assertIn('SA-10 Battery [103/104/110]',row['text'])
        self.assertIn('Unknown transmitter [---]',self.lua.eval("findButton('Unknown transmitter').text"))
        self.lua.execute("findButton('SA-10 Battery').click()")
        self.assertEqual(self.requests[-1]['action'],'target')
        self.assertEqual(self.requests[-1]['value'],'SA-10 Battery')

    def test_old_server_and_invalid_harm_metadata_show_unknown_instead_of_guesses(self):
        self.update(targets=[{'name':'SA-10 Mod','selected':False},
                             {'name':'Malformed','selected':False,'harmCodes':'<110>'}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        self.assertIn('SA-10 Mod [---]',self.lua.eval("findButton('SA-10 Mod').text"))
        self.assertIn('Malformed [---]',self.lua.eval("findButton('Malformed').text"))

    def test_type_labels_replace_editor_names_without_merging_targets_or_reports(self):
        contacts=[{'name':'sam123','displayName':'SA-10','northM':18520,'eastM':0,'selected':True},
                  {'name':'sam456','displayName':'SA-10','northM':0,'eastM':18520,'selected':False}]
        self.update(targets=[{'name':c['name'],'displayName':'SA-10','selected':c['selected'],'harmCodes':'110'} for c in contacts],
                    status={'xmit':True,'jammedSams':self.lua.table_from(['sam123 000'+chr(176)+' 10nm JAMMED 5s'])},
                    tactical={'available':True,'ownship':{'northM':0,'eastM':0},'contacts':contacts})
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        for name in ('sam123','sam456'):
            row=self.lua.eval('findButton')(name)
            self.assertIn('SA-10 [110]',row['text'])
            self.assertNotIn(name,row['text'])
        self.assertTrue(any(w['visible'] and w['text']=='1 | SA-10' for w in self.lua.globals().widgets.values()))
        self.lua.execute("findButton('sam456').click()")
        self.assertEqual(self.requests[-1]['value'],'sam456')
        self.lua.execute("findButton('HSD').click()")
        first=self.lua.eval("findMapTarget('sam123')")
        self.assertIn('SA-10',first['tooltip'])
        self.assertIn('JAMMED',first['tooltip'])
        scene=self.lua.eval("assert(loadfile(mapPath))().scene")(self.lua.globals().testMap,50,'sam123','sam123')
        self.assertEqual(scene['focused']['name'],'sam123')
        self.assertEqual(scene['focused']['displayName'],'SA-10')
        self.assertTrue(any('SA-10' in label['text'] for label in scene['labels'].values()))
        self.assertFalse(any('sam123' in label['text'] for label in scene['labels'].values()))

    def test_reported_jammer_effect_lines_match_colors_and_clear_with_transmit_off(self):
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},
                  'contacts':[{'name':name,'northM':18520,'eastM':i*9250,'selected':True}
                              for i,name in enumerate(('Green','Red','Amber'))]}
        reports=self.lua.table_from(['Green 000'+chr(176)+' 10nm JAMMED 8s',
            'Red 027'+chr(176)+' 11nm BURNTHROUGH','Amber 045'+chr(176)+' 14nm REACQ 3s'])
        self.update(tactical=snapshot,status={'xmit':True,'jammedSams':reports})
        self.lua.execute('window.hotkey()')
        expected={'jammed':'0x50dfb0ff','burnthrough':'0xff9ca4ff','beam_eccm':'0xffcc75ff'}
        for role,color in expected.items():
            lines=[w for _,w in self.lua.globals().widgets.items() if w['visible'] and w['_mapLineRole']==role]
            self.assertTrue(lines,role)
            self.assertTrue(all(w['skin']['skinData']['states']['released'][1]['picture']['color']==color for w in lines))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(tactical=snapshot,status={'xmit':False,'jammedSams':reports})
        self.assertFalse(any(w['visible'] and w['_mapLineRole'] in (*expected,'beam_eccmdim')
                             for _,w in self.lua.globals().widgets.items()))

    def test_coordinate_minutes_round_carry_and_southern_western_hemispheres(self):
        self.lua.execute("package.loaded.terrain.convertMetersToLatLon=function() return -12.9999999,-145.5 end; location=assert(loadfile(rendererPath))().location({northM=0,eastM=0})")
        self.assertEqual(self.lua.globals().location,"S 13"+chr(176)+"00.000'  W 145"+chr(176)+"30.000'")

    def test_filters_preserve_picks_and_do_not_send_gameplay_commands(self):
        self.update(status={'transmitterFilters':True,'targetingMode':'MANUAL'},targets=[
            {'name':'Radar','selected':True,'rangeNm':20,'category':'EWR'},
            {'name':'Boat','selected':False,'rangeNm':30,'category':'SEA'},
            {'name':'Distant','selected':False,'rangeNm':61,'category':'SEA'}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        count=len(self.requests)
        self.lua.execute("findButton('FILTER: ALL').click(); findButton('FILTER: EWR').click(); findButton('FILTER: SAM').click(); findButton('FILTER: SHORAD').click(); findButton('RANGE: 100 NM').click(); findButton('RANGE: 80 NM').click()")
        names=[w['_growlerEmitterTarget'] for _,w in self.lua.globals().widgets.items() if w['visible'] and w['_growlerEmitterTarget']]
        self.assertEqual(names,['Boat'])
        self.assertEqual(len(self.requests),count)
        self.lua.execute("findButton('FILTER: SEA').click(); findButton('FILTER: OTHER').click()")
        self.assertTrue(any(w['visible'] and 'SELECTED' in str(w['text']) and 'Radar' in str(w['text']) for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('FILTER: ALL').click(); findButton('FILTER: EWR').click(); findButton('FILTER: SAM').click(); findButton('FILTER: SHORAD').click(); now=now+.3; hook.onSimulationFrame()")
        self.assertEqual(self.requests[-1]['map_filter'],'SEA')
        self.assertEqual(self.requests[-1]['map_page'],1)

    def test_jet_selection_is_independent_of_auto_jamming_and_uses_reserved_slots(self):
        self.update(status={'waypointExport':True,'targetingMode':'AUTO','unit':'Jet'},targets=[
            {'name':'A','displayName':'SA-10','selected':False},
            {'name':'B','displayName':'SA-6','selected':True}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        self.assertGreater(self.lua.eval("findButton('SEND TO JET').bounds.y"),self.lua.eval("findButton('Clear selection').bounds.y"))
        self.lua.execute("findButton('SEND TO JET').click(); findButton('A').click(); findButton('B').click()")
        self.assertFalse(any(r.get('kind')=='set' for r in self.requests))
        self.lua.execute("findButton('SEND 1 TO JET').click()")
        request=self.requests[-1]
        self.assertEqual(request['kind'],'jet_send')
        self.assertEqual(list(request['value'].values()),['B'])
        self.assertEqual(request['waypoint_start'],51)
        self.assertEqual(request['map_range'],100)

    def start_visible_transfer(self):
        self.update(status={'waypointExport':True,'unit':'Jet'},targets=[{'name':'Site','selected':True}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click(); findButton('SEND TO JET').click(); findButton('Site').click(); findButton('SEND 1 TO JET').click()")

    def transfer_warning_visible(self):
        return any(w['visible'] and w['text']=='DATA TRANSFER IN PROGRESS'
                   for _,w in self.lua.globals().widgets.items())

    def test_transfer_overlay_blocks_panel_controls_shows_progress_and_restores_page(self):
        self.start_visible_transfer()
        self.assertTrue(self.transfer_warning_visible())
        buttons={w['text'] for _,w in self.lua.globals().widgets.items() if w['visible'] and w['kind']=='Button'}
        self.assertEqual(buttons,{'','CANCEL TRANSFER'})
        count=len(self.requests)
        self.lua.execute("findButton('TRANSMIT').click(); findButton('Site').click()")
        self.assertEqual(len(self.requests),count)
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'waypointExport':True,'unit':'Jet'},targets=[{'name':'Site','selected':True}],
                    jet={'busy':True,'available':True,'message':'Entering WPT 51 - SA10'})
        self.assertTrue(self.transfer_warning_visible())
        self.assertTrue(any(w['visible'] and w['text']=='Entering WPT 51 - SA10' for _,w in self.lua.globals().widgets.items()))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'waypointExport':True,'unit':'Jet'},targets=[{'name':'Site','selected':True}],
                    jet={'busy':False,'available':True,'message':'ENTERED (not read-back verified)'})
        self.assertFalse(self.transfer_warning_visible())
        self.assertTrue(self.lua.eval("findButton('SEND 1 TO JET').visible"))
        self.assertTrue(self.lua.eval("findButton('SEND 1 TO JET').enabled"))

    def test_transfer_cancel_keeps_warning_until_reply_and_can_be_hidden_and_reopened(self):
        self.start_visible_transfer()
        self.lua.execute("findButton('CANCEL TRANSFER').click()")
        self.assertEqual(self.requests[-1]['kind'],'jet_cancel')
        self.assertTrue(self.transfer_warning_visible())
        self.assertFalse(self.lua.eval("findButton('CANCEL TRANSFER').enabled"))
        count=len(self.requests)
        self.lua.execute("findButton('CANCEL TRANSFER').click(); window.hotkey()")
        self.assertEqual(len(self.requests),count)
        self.assertFalse(self.transfer_warning_visible())
        self.lua.execute('window.hotkey()')
        self.assertTrue(self.transfer_warning_visible())
        self.assertFalse(self.lua.eval("findButton('EMITTERS').visible"))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'waypointExport':True,'unit':'Jet'},jet={'busy':False,'message':'Transfer stopped'})
        self.assertFalse(self.transfer_warning_visible())

    def test_transfer_warning_survives_stale_reply_and_link_loss_without_map_leaking_through(self):
        self.start_visible_transfer()
        self.lua.execute("response.jet.busy=false; incoming={'old reply'}; hook.onSimulationFrame(); findButton('HSD').click()")
        self.assertTrue(self.transfer_warning_visible())
        self.assertFalse(any(w['visible'] and w['_growlerMapTarget'] for _,w in self.lua.globals().widgets.items()))
        self.lua.execute('now=now+3; hook.onSimulationFrame()')
        self.assertEqual(self.requests[-1]['kind'],'jet_cancel')
        self.assertTrue(self.transfer_warning_visible())
        count=len([r for r in self.requests if r['kind']=='jet_cancel'])
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.assertEqual(len([r for r in self.requests if r['kind']=='jet_cancel']),count)
        self.lua.execute('hook.onSimulationStop()')
        self.assertFalse(self.transfer_warning_visible())

    def test_transfer_warning_and_cancel_scale_with_panel(self):
        self.start_visible_transfer()
        self.lua.execute('window:setSize(990,window.height)')
        warning=next(w for _,w in self.lua.globals().widgets.items() if w['text']=='DATA TRANSFER IN PROGRESS')
        cancel=self.lua.eval("findButton('CANCEL TRANSFER')")
        self.assertTrue(warning['visible'])
        for item in (warning,cancel):
            b=item['bounds']
            self.assertLessEqual(b['x']+b['w'],990)
            self.assertLessEqual(b['y']+b['h'],1080)

    def test_range_cycles_100_to_20_and_back_without_gameplay_commands(self):
        self.update(status={'transmitterFilters':True},targets=[
            {'name':'Near','rangeNm':20},{'name':'Far','rangeNm':100}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        count=len(self.requests)
        for distance in [100,80,60,40,20]:
            self.lua.execute(f"findButton('RANGE: {distance} NM').click()")
            if distance==40:
                visible=[w['_growlerEmitterTarget'] for _,w in self.lua.globals().widgets.items() if w['visible'] and w['_growlerEmitterTarget']]
                self.assertEqual(visible,['Near'])
        self.assertIsNotNone(self.lua.eval("findButton('RANGE: 100 NM')"))
        self.assertEqual(len(self.requests),count)

    def test_clearing_jet_selection_does_not_clear_jamming_targets(self):
        self.update(status={'waypointExport':True},targets=[{'name':'Site','selected':True}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click(); findButton('SEND TO JET').click(); findButton('Site').click(); findButton('Clear jet selection').click()")
        self.assertIsNotNone(self.lua.eval("findButton('SEND 0 TO JET')"))
        self.assertFalse(any(r.get('kind')=='set' for r in self.requests))

    def test_jet_slot_selector_wraps_at_58_and_replaces_the_single_selection(self):
        self.update(status={'waypointExport':True},targets=[{'name':'A'},{'name':'B'}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click(); findButton('SEND TO JET').click()")
        for slot in range(51,59):
            self.lua.execute(f"findButton('WPT {slot}').click()")
        self.assertIsNotNone(self.lua.eval("findButton('WPT 51')"))
        for slot in range(51,58):
            self.lua.execute(f"findButton('WPT {slot}').click()")
        self.lua.execute("findButton('A').click(); findButton('B').click(); findButton('SEND 1 TO JET').click()")
        self.assertEqual(self.requests[-1]['waypoint_start'],58)
        self.assertEqual(list(self.requests[-1]['value'].values()),['B'])

    def test_jet_startup_status_does_not_claim_ready_or_clip_below_send_row(self):
        self.update(status={'waypointExport':True},jet={'available':False,'message':'Checking waypoint export...'})
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        self.assertFalse(self.lua.eval("findButton('SEND TO JET').enabled"))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'waypointExport':True},jet={'available':True,'message':'Waypoint export connected'})
        self.assertTrue(self.lua.eval("findButton('SEND TO JET').enabled"))
        footer=next(w for _,w in self.lua.globals().widgets.items() if w['text']=='Waypoint export connected')
        button=self.lua.eval("findButton('SEND TO JET')")
        self.assertGreaterEqual(footer['bounds']['y'],button['bounds']['y']+button['bounds']['h'])
        self.assertLessEqual(footer['bounds']['y']+footer['bounds']['h'],700)

    def test_detected_loadout_locks_selector_and_fallback_unlocks_it(self):
        self.update(status={'loadoutAuto':True,'loadout':'2xALQ249','loadoutMessage':'Installed CJS pods: 2xALQ249'})
        self.lua.execute("window.hotkey(); findButton('CONFIGURE').click()")
        self.assertFalse(self.lua.eval("findButton('2x ALQ-249').enabled"))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(status={'loadoutAuto':False,'loadout':'2xALQ249'})
        self.assertTrue(self.lua.eval("findButton('2x ALQ-249').enabled"))

    def test_heat_header_has_room_for_three_digits_without_version_badge(self):
        self.update(status={'missionVersion':'1.2','heat':100})
        self.lua.execute('window.hotkey()')
        heat=next(w for _,w in self.lua.globals().widgets.items() if w['text']=='HEAT  100%')
        self.assertEqual(heat['bounds']['w'],147)
        self.assertFalse(any(w['text']=='v1.2' for _,w in self.lua.globals().widgets.items()))

    def test_small_header_buttons_and_larger_hsd_replace_footer_controls(self):
        self.lua.execute('window.hotkey()')
        self.assertLess(self.lua.eval("findButton('1:1').bounds.y"),30)
        self.assertLess(self.lua.eval("findButton('HIDE').bounds.y"),30)
        canvas=next(w for _,w in self.lua.globals().widgets.items() if w['_mapLayer'] and w['bounds']['w']==620 and w['bounds']['h']==462)
        self.assertTrue(canvas['visible'])
        self.lua.execute("findButton('OPERATE').click()")
        self.assertFalse(any(w['visible'] and w['text'] in ['SELECT EMITTERS','AUTOMATIC'] for _,w in self.lua.globals().widgets.items()))

    def test_emitter_rows_and_status_cards_show_bearings_without_countdowns(self):
        own={'northM':0,'eastM':0}
        contact={'name':'Site','northM':18520,'eastM':18520,'selected':True,'heightFt':100}
        reports=self.lua.table_from(['Site 045'+chr(176)+' 14nm JAMMED 8s',
             'Burn 180'+chr(176)+' 20nm BURNTHROUGH','Eccm 270'+chr(176)+' 31nm REACQ 3s'])
        self.update(tactical={'available':True,'ownship':own,'contacts':[contact]},
                    targets=[{'name':'Site','selected':True,'rangeNm':14.1,'track':dict(id='T1',quality=1,bearing=dict(deg=45),age=0)}],
                    status={'xmit':True,'transmitterLocations':True,'jammedSams':reports},
                    locations={'available':True,'page':1,'filter':'ALL','ownship':own,'contacts':[contact]})
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        row=self.lua.eval("findButton('Site').text")
        self.assertIn('BRG 045'+chr(176),row)
        self.assertIn('BEARING ONLY',row)
        texts=[str(w['text']) for _,w in self.lua.globals().widgets.items() if w['visible']]
        self.assertIn('JAMMED | 045'+chr(176)+' | 14 NM',texts)
        self.assertIn('ECCM / REACQ | 270'+chr(176)+' | 31 NM',texts)
        self.assertIn('BURNTHROUGH | 180'+chr(176)+' | 20 NM',texts)
        for _,w in self.lua.globals().widgets.items():
            self.assertNotIn('JAMMED 8s',str(w['text']))
            self.assertNotIn('REACQ 3s',str(w['tooltip']))

    def test_radars_in_same_battery_send_independent_picks_and_show_parent(self):
        self.update(status={'targetScope':'RADAR','targetingMode':'MANUAL'},targets=[
            {'name':'Flap Lid','displayName':'SA-10 / Flap Lid','parentGroup':'SA10 battery','harmCodes':'110'},
            {'name':'Clam Shell','displayName':'SA-10 / Clam Shell','parentGroup':'SA10 battery','harmCodes':'103'}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click(); findButton('Flap Lid').click()")
        self.assertEqual(self.requests[-1]['value'],'Flap Lid')
        self.lua.execute("findButton('Clam Shell').click()")
        self.assertEqual(self.requests[-1]['value'],'Clam Shell')
        self.assertIn('Group: SA10 battery',self.lua.eval("findButton('Clam Shell').tooltip"))
        self.assertIn('One offensive channel per radar',self.lua.eval("findButton('Clam Shell').tooltip"))

    def test_paged_targets_take_selection_from_latest_authoritative_status(self):
        self.update(status={'targetScope':'RADAR','targetingMode':'MANUAL','targetPagingVersion':1,
                            'selectedTargets':self.lua.table_from(['Clam Shell']),
                            'targets':self.lua.table_from([])},targets=[
            {'name':'Flap Lid','selected':True}, {'name':'Clam Shell','selected':False}])
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        self.assertNotIn('SELECTED',self.lua.eval("findButton('Flap Lid').text"))
        self.assertIn('SELECTED',self.lua.eval("findButton('Clam Shell').text"))

    def test_big_bird_labels_hide_editor_names_but_send_distinct_unit_ids(self):
        targets=[{'name':'SA10-4','displayName':'Big Bird','parentGroup':'SA10','harmCodes':'104'},
                 {'name':'SA10-5','displayName':'Big Bird','parentGroup':'SA10','harmCodes':'104'}]
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},'contacts':[
            {'name':'SA10-4','displayName':'Big Bird','northM':18520,'eastM':0},
            {'name':'SA10-5','displayName':'Big Bird','northM':18620,'eastM':100}]}
        self.update(status={'targetScope':'RADAR','targetingMode':'MANUAL','xmit':True,
                            'targetLabels':self.lua.table_from({'SA10-4':'Big Bird'}),
                            'jammedSams':self.lua.table_from(['SA10-4 000'+chr(176)+' 10nm JAMMED 8s'])},
                    targets=targets,tactical=snapshot)
        self.lua.execute("window.hotkey(); findButton('EMITTERS').click()")
        self.assertIn('Big Bird',self.lua.eval("findButton('SA10-4').text"))
        self.assertNotIn('SA10-4',self.lua.eval("findButton('SA10-4').text"))
        self.assertTrue(any(w['visible'] and w['text']=='1 | Big Bird' for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('SA10-4').click()")
        self.assertEqual(self.requests[-1]['value'],'SA10-4')
        self.lua.execute("findButton('SA10-5').click()")
        self.assertEqual(self.requests[-1]['value'],'SA10-5')
        self.lua.execute("findButton('HSD').click()")
        marker_names={w['_growlerMapTarget'] for _,w in self.lua.globals().widgets.items() if w['visible'] and w['_growlerMapTarget']}
        self.assertEqual(marker_names,{'SA10-4','SA10-5'})

    def test_standby_cards_keep_fresh_bearings_outside_hsd(self):
        snapshot={'available':True,'ownship':{'northM':0,'eastM':0},
                  'contacts':[{'name':'Site','northM':18520,'eastM':18520,'selected':True}]}
        self.update(tactical=snapshot,targets=[{'name':'Site','selected':True,'rangeNm':14}],status={'xmit':False})
        self.lua.execute("window.hotkey(); findButton('OPERATE').click(); now=now+.3; hook.onSimulationFrame()")
        self.assertTrue(self.requests[-1]['map_visible'])
        self.assertTrue(any(w['visible'] and w['text']=='STANDBY | 045'+chr(176)+' | 14 NM' for _,w in self.lua.globals().widgets.items()))
