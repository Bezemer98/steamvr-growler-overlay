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
        self.lua.execute('''
          now=100; widgets={}; incoming={}; forbidden=0
          function makeWidget(text)
            local w={text=text,visible=true,enabled=true}
            function w:setText(t) self.text=t end
            function w:setEnabled(b) self.enabled=b end
            function w:setVisible(b)
              if self.text=='root' then assert(b,'Root shortcut host must stay visible') end
              self.visible=b
            end
            function w:getSkin() return {} end
            function w:setSkin(skin) self.skin=skin end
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
            spawnWidget=function(name,spec) local w=makeWidget(spec.params.text); w.kind=spec.type; return w end
          }
          package.loaded.Skin={getSkin=function() return {} end}
          function findButton(label)
            for _,w in ipairs(widgets) do if w.kind=='Button' and w.text==label then return w end end
            error('Button missing: '..label)
          end
        ''')
        self.lua.execute(Path('dcs/Growler_NativePanel.lua').read_text())
        self.lua.execute('hook.onSimulationStart(); hook.onSimulationFrame()')

    def update(self, ready=True):
        session = self.requests[-1]['session']
        self.lua.globals().session = session
        self.lua.globals().reply_id = self.requests[-1]['id']
        self.lua.globals().is_ready = ready
        self.lua.execute('''
          response={v=1,session=session,id=reply_id,ready=is_ready,
                    status={xmit=false,targetingMode='MANUAL'},
                    targets={{name='SA-10 Group',selected=false}},message='Live state'}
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
        self.lua.execute("findButton('TARGETS').click(); findButton('[ ] SA-10 Group').click()")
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
