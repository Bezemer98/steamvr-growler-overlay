import json
from pathlib import Path
import unittest

from lupa.lua51 import LuaRuntime


class NativePanelLuaTests(unittest.TestCase):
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
        self.lua.execute('''
          local realLoadfile=loadfile
          loadfile=function(path,...)
            if path:find('Growler_NativeTheme.lua',1,true) then return realLoadfile(themePath) end
            if path:find('Growler_MapRenderer.lua',1,true) then return realLoadfile(rendererPath) end
            if path=='MissionEditor/data/NewMap/Classifier.lua' then return function() return {layers={}} end end
            if path:find('Growler_TacticalMap.lua',1,true) then return realLoadfile(mapPath) end
            return realLoadfile(path,...)
          end
          now=100; widgets={}; incoming={}; forbidden=0
          function makeWidget(text)
            local w={text=text,visible=true,enabled=true,width=660,height=720}
            function w:setText(t) self.text=t end
            function w:setEnabled(b) self.enabled=b end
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
            function w:getWidgetIndex(item) for i,v in ipairs(widgets) do if v==item then return i-1 end end end
            function w:getSize() return self.width,self.height end
            function w:setSize(width,height)
              self.width=width; self.height=height
              if self.sizeCallback then self.sizeCallback(self) end
            end
            function w:addSizeCallback(cb) self.sizeCallback=cb end
            function w:setResizable(value) self.resizable=value end
            function w:setHasCursor(value) self.hasCursor=value end
            function w:insertWidget(item) widgets[#widgets+1]=item end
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
          net={lua2json=encode,json2lua=function() return response end}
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
          package.loaded.GUIMapView={new=function()
            local w=makeWidget('terrain'); w.kind='GUIMapView'; w.widget=w
            function w:removeMouseCallbacks() self.mouseRemoved=true end
            function w:loadClassifier() end
            function w:setMapBounds() end
            function w:initEDTerrainGraphics() end
            function w:setMapMode(mode) self.mode=mode end
            function w:showLayer() end
            function w:setCamera(n,e) self.n=n; self.e=e end
            function w:setScale(s) self.scale=s end
            function w:getScale() return self.scale end
            return w
          end}
          package.loaded.gui_map={GetMapPoint=function(w,x,y)
            local mpp=w.scale/w.bounds.w
            local offset=badProjection and 100000 or 0
            return w.n+(w.bounds.h/2-y)*mpp+offset,w.e+(x-w.bounds.w/2)*mpp
          end}
          package.loaded.terrain={
            GetTerrainConfig=function(key) return {-1000000,0,1000000} end,
            convertMetersToLatLon=function(n,e) return 40+n/111000,30+e/111000 end}
          function findButton(label)
            for _,w in ipairs(widgets) do if w.kind=='Button' and w.text==label then return w end end
            error('Button missing: '..label)
          end
          function findControl(action,value)
            for _,w in ipairs(widgets) do
              if w._growlerAction==action and w._growlerValue==value then return w end
            end
            error('Control missing: '..action..'/'..value)
          end
        ''')
        self.lua.execute(Path('dcs/Growler_NativePanel.lua').read_text())
        self.lua.execute('hook.onSimulationStart(); hook.onSimulationFrame()')

    def update(self, ready=True, status=None, targets=None, tactical=None):
        session = self.requests[-1]['session']
        self.lua.globals().session = session
        self.lua.globals().reply_id = self.requests[-1]['id']
        self.lua.globals().is_ready = ready
        self.lua.globals().extraState = self.lua.table_from(status or {})
        def table(value):
            if isinstance(value,dict): return self.lua.table_from({k:table(v) for k,v in value.items()})
            if isinstance(value,list): return self.lua.table_from([table(v) for v in value])
            return value
        self.lua.globals().testMap=table(tactical or {'available':False,'message':'Map positions unavailable'})
        self.lua.globals().testTargets = self.lua.table_from([
            self.lua.table_from(target) for target in (targets if targets is not None else [{'name':'SA-10 Group','selected':False}])])
        self.lua.execute('''
          response={v=1,session=session,id=reply_id,ready=is_ready,
                    status={xmit=false,targetingMode='MANUAL'},
                    targets=testTargets,map=testMap,message='Live state'}
          for key,value in pairs(extraState) do response.status[key]=value end
          incoming={'reply'}; hook.onSimulationFrame()
        ''')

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
        self.lua.execute("findButton('Reset size').click()")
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
            if action is not None:
                offered.setdefault(action,set()).add(value)
        self.assertEqual(offered, VALUES)

    def test_manual_workflow_navigates_but_waits_for_server_state(self):
        self.update(status={'targetingMode':'AUTO'})
        self.lua.execute("window.hotkey(); findButton('SELECT EMITTERS').click()")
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

    def test_map_markers_inspect_positions_without_sending_jammer_commands(self):
        self.update(tactical={'available':True,'ownship':{'northM':0,'eastM':0,'headingDeg':90},
                              'contacts':[{'name':'SA-10 Group','northM':18520,'eastM':18520,'selected':True}],'total':1})
        self.lua.execute("window.hotkey(); findButton('MAP').click()")
        count=len(self.requests)
        self.lua.execute("findButton('1').click()")
        self.assertEqual(len(self.requests),count)
        self.assertTrue(any('GRID BRG 045' in str(w['text']) for _,w in self.lua.globals().widgets.items()))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.assertTrue(self.requests[-1]['map_visible'])
        self.lua.execute("findButton('OPERATE').click(); now=now+.3; hook.onSimulationFrame()")
        self.assertFalse(self.requests[-1]['map_visible'])

    def test_map_resizes_with_panel_and_removes_unavailable_positions(self):
        self.update(tactical={'available':True,'ownship':{'northM':0,'eastM':0},
                              'contacts':[{'name':'Site','northM':18520,'eastM':0,'selected':True}]})
        self.lua.execute("window.hotkey(); findButton('MAP').click(); window:setSize(990,720)")
        self.assertEqual(self.lua.eval("findButton('1').bounds.w"),33)
        lines=[w for _,w in self.lua.globals().widgets.items() if w['_mapLine'] and w['visible']]
        self.assertGreater(len(lines),0)
        self.assertTrue(all(w['skin']['skinData']['states']['released'][1]['picture']['file'].endswith('Growler_MapPixel.png') for w in lines))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.update(tactical={'available':False,'message':'Stale positions'})
        self.assertTrue(all(not w['visible'] for w in lines))
        self.assertFalse(self.lua.eval("findButton('1').visible"))

    def test_clean_terrain_toggle_preserves_alignment_and_does_not_send_commands(self):
        self.update(tactical={'available':True,'ownship':{'northM':1000,'eastM':2000},
                              'contacts':[{'name':'Site','northM':18520,'eastM':0,'selected':True}]})
        self.lua.execute("window.hotkey(); findButton('MAP').click()")
        count=len(self.requests)
        self.lua.execute("findButton('BG: CLEAN').click()")
        self.assertIsNotNone(self.lua.eval("findButton('BG: TERRAIN')"))
        view=next(w for _,w in self.lua.globals().widgets.items() if w['kind']=='GUIMapView')
        self.assertTrue(view['visible'])
        self.assertTrue(view['mouseRemoved'])
        self.assertEqual(view['mode'],'map')
        self.assertEqual(view['n'],1000)
        self.assertEqual(view['e'],2000)
        self.lua.execute("window:setSize(990,720)")
        self.assertEqual(view['bounds']['w'],930)
        self.lua.execute("findButton('OPERATE').click()")
        self.assertFalse(view['visible'])
        self.lua.execute("findButton('MAP').click(); findButton('BG: TERRAIN').click()")
        self.assertFalse(view['visible'])
        self.assertEqual(len(self.requests),count)
        self.lua.execute('hook.onMissionLoadBegin()')
        self.assertTrue(view['destroyed'])

    def test_failed_terrain_falls_back_to_clean_and_can_be_retried(self):
        self.update(tactical={'available':True,'ownship':{'northM':0,'eastM':0},'contacts':[]})
        self.lua.execute("window.hotkey(); findButton('MAP').click(); badProjection=true; findButton('BG: CLEAN').click()")
        self.assertIsNotNone(self.lua.eval("findButton('BG: CLEAN')"))
        self.assertTrue(any('Terrain unavailable; using clean grid' in str(w['text']) for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("badProjection=false; findButton('BG: CLEAN').click()")
        self.assertIsNotNone(self.lua.eval("findButton('BG: TERRAIN')"))

    def test_location_toggle_shows_inspected_transmitter_and_handles_no_terrain_conversion(self):
        self.update(tactical={'available':True,'ownship':{'northM':0,'eastM':0},
            'contacts':[{'name':'Site','northM':111000,'eastM':222000,'selected':True},
                        {'name':'Site 2','northM':-111000,'eastM':-222000,'selected':False}]})
        self.lua.execute("window.hotkey(); findButton('MAP').click(); findButton('LOCATION: OFF').click()")
        self.assertTrue(any('N 41.00000  E 32.00000' in str(w['text']) for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('2').click()")
        self.assertTrue(any('N 39.00000  E 28.00000' in str(w['text']) for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("package.loaded.terrain.convertMetersToLatLon=nil; findButton('1').click()")
        self.assertTrue(any('DCS GRID X 111000 / Z 222000 m' in str(w['text']) for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('LOCATION: ON').click()")
        self.assertFalse(any('DCS GRID X' in str(w['text']) for _,w in self.lua.globals().widgets.items()))
