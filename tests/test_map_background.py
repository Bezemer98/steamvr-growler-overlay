"""Native map prototype: alignment, isolation, display transfer and lifecycle."""
import unittest

from tests import test_native_panel_lua as native_panel


def enable_map(fixture):
    fixture.lua.execute('''
      created=0; terrainInit=0
      package.loaded.terrain.GetTerrainConfig=function(key)
        return key=='SW_bound' and {-1000,0,-1000} or {1000,0,1000}
      end
      package.loaded.GUIMapView={new=function()
        created=created+1
        local w=makeWidget('native-map'); w.kind='GUIMapView'; nativeMap=w
        function w:removeMouseCallbacks() self.mouseRemoved=true end
        function w:setMapBounds(...) self.mapBounds={...} end
        function w:loadClassifier(c) self.classifier=c end
        function w:showLayer(name,value) self.layers=self.layers or {}; self.layers[name]=value end
        function w:initEDTerrainGraphics() terrainInit=terrainInit+1 end
        function w:setMapMode(mode) self.mode=mode end
        function w:setCamera(n,e)
          if clampCamera and self.scale then
            local halfWidth=self.scale/self.bounds.h*self.bounds.w/2
            n=math.max(self.mapBounds[1]+halfWidth,math.min(n,self.mapBounds[3]-halfWidth))
            e=math.max(self.mapBounds[2]+halfWidth,math.min(e,self.mapBounds[4]-halfWidth))
          end
          self.n=n; self.e=e
        end
        function w:setScale(s)
          self.scale=s
          if shiftCameraOnScale then self.n=self.n+5000; self.e=self.e-3000 end
        end
        function w:getScale() return self.scale end
        function w:widgetToWindow(x,y) return x+self.bounds.x,y+self.bounds.y end
        function w:getMapPoint(x,y)
          -- Deliberately make engine scale a height, not a width. The adapter
          -- must measure its projection instead of relying on scale semantics.
          local mpp=self.scale/self.bounds.h
          return self.n-(y-self.bounds.y-self.bounds.h/2)*mpp,
            self.e+(x-self.bounds.x-self.bounds.w/2)*mpp
        end
        return w
      end}
    ''')


class MapBackgroundTests(unittest.TestCase):
    def setUp(self):
        # Import through the module rather than exposing an extra collected test class.
        self.fixture=native_panel.NativePanelLuaTests()
        self.fixture.setUp()
        self.lua=self.fixture.lua
        enable_map(self.fixture)
        self.snapshot={'available':True,'ownship':{'northM':10000,'eastM':20000,'headingDeg':90},
                       'contacts':[{'name':'Site','northM':28520,'eastM':29260,'selected':True}]}
        self.fixture.update(tactical=self.snapshot,targets=[{'name':'Site','selected':True}])
        self.lua.execute("window.hotkey(); findButton('MAP SET').click()")

    def test_map_is_default_and_toggle_never_sends_a_command(self):
        self.assertEqual(self.lua.eval('created'),1)
        count=len(self.fixture.requests)
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(self.lua.eval('nativeMap.mode'),'altitude')
        self.assertFalse(self.lua.eval('nativeMap.enabled'))
        self.assertTrue(self.lua.eval('nativeMap.mouseRemoved'))
        self.assertFalse(self.lua.eval("nativeMap.layers['USER OBJECTS']"))
        self.assertEqual(self.lua.eval('created'),1)
        self.lua.execute("findButton('TACTICAL').click(); findButton('CHART').click()")
        self.assertFalse(self.lua.eval('nativeMap.visible'))
        self.lua.execute("findButton('MAP SET').click()")
        self.assertFalse(self.lua.eval("findButton('BRT +').visible"))
        self.assertEqual(len(self.fixture.requests),count)

    def test_window_api_without_panel_index_method_keeps_map_below_overlays(self):
        self.assertIsNone(self.lua.eval('window.getWidgetIndex'))
        self.lua.execute("findButton('CON -').click()")
        children=list(self.lua.globals().widgets.values())
        map_index=next(i for i,w in enumerate(children) if w['kind']=='GUIMapView')
        masks=[i for i,w in enumerate(children) if w['opacity'] is not None]
        target_index=next(i for i,w in enumerate(children) if w['_growlerMapTarget']=='Site')
        self.assertLess(map_index,min(masks))
        self.assertLess(max(masks),target_index)
        # Recreating a map must enumerate the updated list, not reuse a stale index.
        self.lua.execute("findButton('TACTICAL').click(); findButton('CHART').click(); findButton('BLACK').click()")
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(self.lua.eval('created'),3)

    def test_dcntr_rotates_contacts_and_keeps_terrain_aligned_on_return(self):
        def position():
            bounds=self.lua.eval("findMapTarget('Site').bounds")
            return bounds['x'],bounds['y']

        north_x,north_y=position()
        self.lua.execute("findButton('N UP').click()")
        self.assertFalse(self.lua.eval('nativeMap.visible'))
        east_x,east_y=position()
        self.assertLess(east_x,north_x)
        self.assertGreater(east_y,north_y)
        self.lua.execute("findButton('EXPAND x4').click(); findMapTarget('Site').click()")
        bounds=self.lua.eval("findMapTarget('Site').bounds")
        self.assertEqual((bounds['x']+13,bounds['y']+13),(330,397))
        self.lua.execute("findButton('RETURN').click(); findButton('DCNTR').click()")
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(position(),(north_x,north_y))

    def test_dcntr_uses_native_terrain_when_the_rotated_projection_matches(self):
        self.lua.execute("""
          function nativeMap:setMapHeading(heading) self.heading=heading end
          function nativeMap:getMapPoint(x,y)
            local a=math.rad(self.heading or 0)
            local mpp=self.scale/self.bounds.h
            local right=(x-self.bounds.x-self.bounds.w/2)*mpp
            local up=(self.bounds.y+self.bounds.h/2-y)*mpp
            return self.n-right*math.sin(a)+up*math.cos(a),
              self.e+right*math.cos(a)+up*math.sin(a)
          end
          findButton('N UP').click()
        """)
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(self.lua.eval('nativeMap.heading'),90)
        self.assertAlmostEqual(self.lua.eval('nativeMap.e'),20000+121*50*1852/260)
        self.lua.execute("findButton('EXPAND x4').click(); findMapTarget('Site').click()")
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertAlmostEqual(self.lua.eval('nativeMap.e'),29260)
        self.lua.execute("findButton('RETURN').click(); findButton('DCNTR').click()")
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(self.lua.eval('nativeMap.heading'),0)

    def test_dcntr_rejects_a_rotation_method_that_leaves_the_map_north_up(self):
        self.lua.execute("function nativeMap:setMapHeading() end; findButton('N UP').click()")
        self.assertFalse(self.lua.eval('nativeMap.visible'))
        self.assertIn('projection mismatch',self.lua.eval("findButton('DCNTR').tooltip"))
        self.assertTrue(any(w['visible'] and w['text']=='HSD / HDG 090 / DCNTR / BLACK'
                            for w in self.lua.globals().widgets.values()))
        self.lua.execute("findButton('DCNTR').click()")
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(self.lua.eval('nativeMap.mode'),'altitude')

    def test_ownship_motion_moves_terrain_between_distinct_samples(self):
        self.snapshot['time']=10
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.fixture.update(tactical=self.snapshot)
        self.snapshot['time']=10.5
        self.snapshot['ownship']['northM']=10100
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.fixture.update(tactical=self.snapshot)
        self.assertAlmostEqual(self.lua.eval('nativeMap.n'),10000)
        self.lua.execute('now=now+.125; hook.onSimulationFrame()')
        self.assertAlmostEqual(self.lua.eval('nativeMap.n'),10025)
        self.lua.execute('now=now+.175; hook.onSimulationFrame()')
        self.fixture.update(tactical=self.snapshot)
        self.assertAlmostEqual(self.lua.eval('nativeMap.n'),10060)
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.assertAlmostEqual(self.lua.eval('nativeMap.n'),10100)

    def test_projection_matches_zoom_resize_and_expanded_center(self):
        self.assertAlmostEqual(self.lua.eval('nativeMap.scale/nativeMap.bounds.h'),50*1852/213)
        self.assertEqual(self.lua.eval('nativeMap.n'),10000)
        self.lua.execute("findButton('+').click()")
        self.assertAlmostEqual(self.lua.eval('nativeMap.scale/nativeMap.bounds.h'),25*1852/213)
        self.lua.execute('window:setSize(990,720)')
        self.assertAlmostEqual(self.lua.eval('nativeMap.scale/nativeMap.bounds.h'),25*1852/213/1.5)
        self.lua.execute("findButton('EXPAND x4').click(); findMapTarget('Site').click()")
        self.assertEqual(self.lua.eval('nativeMap.n'),28520)
        self.assertEqual(self.lua.eval('nativeMap.e'),29260)
        self.assertAlmostEqual(self.lua.eval('nativeMap.scale/nativeMap.bounds.h'),6.25*1852/213/1.5)
        self.lua.execute("findButton('RETURN').click()")
        self.assertEqual(self.lua.eval('nativeMap.n'),10000)
        # Inspecting a marker never changes jammer assignments.
        self.lua.execute("findMapTarget('Site').click()")
        self.assertFalse(any(r.get('action')=='target' for r in self.fixture.requests))

    def test_expand_and_return_recenter_after_native_zoom_moves_the_camera(self):
        self.lua.execute("shiftCameraOnScale=true; findButton('EXPAND x4').click(); findMapTarget('Site').click()")
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(self.lua.eval('nativeMap.n'),28520)
        self.assertEqual(self.lua.eval('nativeMap.e'),29260)
        self.lua.execute("findButton('RETURN').click()")
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(self.lua.eval('nativeMap.n'),10000)

    def test_wide_view_pads_widget_bounds_to_keep_camera_at_terrain_edge(self):
        self.lua.execute("clampCamera=true; findButton('-').click(); findButton('-').click()")
        self.snapshot['ownship']['northM']=-990000
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.fixture.update(tactical=self.snapshot)
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.assertEqual(self.lua.eval('nativeMap.n'),-990000)
        self.assertLess(self.lua.eval('nativeMap.mapBounds[1]'),-1400000)

    def test_motion_uses_current_center_after_cycling_presets(self):
        self.lua.execute("findButton('BRT -').click(); findButton('CON -').click(); findButton('TACTICAL').click(); findButton('CHART').click(); findButton('BLACK').click()")
        self.assertTrue(any(w['text']=='BRT 45' for _,w in self.lua.globals().widgets.items()))
        self.assertTrue(any(w['text']=='CON 65' for _,w in self.lua.globals().widgets.items()))
        self.snapshot['ownship']['northM']=12000
        self.snapshot['ownship']['eastM']=21000
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.fixture.update(tactical=self.snapshot)
        self.assertEqual(self.lua.eval('nativeMap.n'),12000)
        self.assertEqual(self.lua.eval('nativeMap.e'),21000)

    def test_display_adjustments_only_cover_map_and_reset(self):
        self.lua.execute("findButton('BRT -').click(); findButton('CON -').click()")
        count=len(self.fixture.requests)
        masks=[w for _,w in self.lua.globals().widgets.items() if w['opacity'] is not None]
        self.assertEqual(sorted(round(w['opacity'],2) for w in masks),[0.45,0.65])
        indexes={w['text']:i for i,w in self.lua.globals().widgets.items() if w['kind']=='GUIMapView' or w['_growlerMapTarget']}
        self.assertLess(indexes['native-map'],indexes['1'])
        for _ in range(20):
            self.lua.execute("findButton('CON -').click(); findButton('BRT +').click()")
        self.assertTrue(any(w['text']=='CON 0' for _,w in self.lua.globals().widgets.items()))
        self.assertTrue(any(w['text']=='BRT 100' for _,w in self.lua.globals().widgets.items()))
        self.lua.execute("findButton('ELEV').click()")
        self.assertEqual(self.lua.eval('nativeMap.mode'),'satellite')
        self.lua.execute("findButton('RESET').click()")
        self.assertEqual(self.lua.eval('nativeMap.mode'),'altitude')
        self.assertTrue(any(w['text']=='BRT 45' for _,w in self.lua.globals().widgets.items()))
        self.assertTrue(any(w['text']=='CON 65' for _,w in self.lua.globals().widgets.items()))
        self.assertEqual(len(self.fixture.requests),count)

    def test_failure_falls_back_to_black_and_explicit_retry_recovers(self):
        self.lua.execute("findButton('TACTICAL').click(); findButton('CHART').click(); package.loaded.GUIMapView.new=function() error('API absent') end; findButton('BLACK').click()")
        self.assertIsNotNone(self.lua.eval("findButton('BLACK')"))
        self.assertTrue(any('API absent' in str(w['tooltip']) for _,w in self.lua.globals().widgets.items()))
        enable_map(self.fixture)
        self.lua.execute("findButton('BLACK').click()")
        self.assertTrue(self.lua.eval('nativeMap.visible'))

    def test_bad_projection_falls_back_without_losing_tactical_picking(self):
        self.lua.execute('''
          findButton('TACTICAL').click(); findButton('CHART').click()
          local new=package.loaded.GUIMapView.new
          package.loaded.GUIMapView.new=function()
            local w=new(); function w:getMapPoint() return 0,0 end; return w
          end
          findButton('BLACK').click()
        ''')
        self.assertFalse(self.lua.eval('nativeMap.visible'))
        self.assertIsNotNone(self.lua.eval("findButton('BLACK')"))
        self.lua.execute("findMapTarget('Site').click()")
        self.assertFalse(any(r.get('action')=='target' for r in self.fixture.requests))

    def test_hide_transfer_stale_and_mission_stop_hide_or_release_native_map(self):
        self.lua.execute("findButton('EMITTERS').click()")
        self.assertFalse(self.lua.eval('nativeMap.visible'))
        self.lua.execute("findButton('HSD').click(); window.hotkey()")
        self.assertFalse(self.lua.eval('nativeMap.visible'))
        self.lua.execute('window.hotkey(); now=now+.3; hook.onSimulationFrame()')
        self.fixture.update(tactical=self.snapshot,jet={'busy':True})
        self.assertFalse(self.lua.eval('nativeMap.visible'))
        self.lua.execute('now=now+.3; hook.onSimulationFrame()')
        self.fixture.update(tactical=self.snapshot,jet={'busy':False})
        self.assertTrue(self.lua.eval('nativeMap.visible'))
        self.lua.execute('now=now+3; hook.onSimulationFrame()')
        self.assertFalse(self.lua.eval('nativeMap.visible'))
        self.lua.execute('hook.onSimulationStop()')
        self.assertTrue(self.lua.eval('nativeMap.destroyed'))
        self.lua.execute('hook.onSimulationStart(); now=now+.3; hook.onSimulationFrame()')
        self.fixture.update(tactical=self.snapshot)
        self.lua.execute('window.hotkey()')
        self.assertEqual(self.lua.eval('created'),2)
        self.assertEqual(self.lua.eval('nativeMap.mode'),'altitude')
