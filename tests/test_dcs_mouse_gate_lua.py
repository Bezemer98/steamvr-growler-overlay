from pathlib import Path
import unittest
from lupa.lua51 import LuaRuntime


class NativeMouseGateTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute('''
          now=100; incoming={}; replies={}; states={Mouse=false, Keyboard=false, Stick=false}
          savedDisabled={}; changes={}
          io.open=function() return {read=function() return string.rep('a',64) end,close=function() end} end
          lfs={writedir=function() return 'unused/' end}
          log={INFO=1,write=function() end}
          DCS={setUserCallbacks=function(value) hook=value end}
          package.loaded['Input']={
            getDevices=function() return {'Mouse','Keyboard','Stick'} end,
            getMouseDeviceTypeName=function() return 'mouse' end,
            getDeviceTypeName=function(name) return name=='Mouse' and 'mouse' or 'other' end,
            setDeviceDisabled=function(name,value) states[name]=value; changes[#changes+1]={name,value} end
          }
          package.loaded['Input.Data']={getDeviceDisabled=function(name) return savedDisabled[name] or false end}
          package.loaded['socket']={
            gettime=function() return now end,
            udp=function() return {
              setsockname=function(self,ip,port) assert(ip=='127.0.0.1' and port==44323); return true end,
              settimeout=function() end,
              receivefrom=function()
                local item=table.remove(incoming,1)
                if item then return item,'127.0.0.1',40000 end
              end,
              sendto=function(self,text) replies[#replies+1]=text end
            } end
          }
          function command(action,token)
            incoming[#incoming+1]='GROWLER_MOUSE|1|'..(token or string.rep('a',64))..'|1|'..action
            hook.onSimulationFrame()
          end
        ''')
        self.lua.execute(Path("dcs/Growler_VR_MouseGate.lua").read_text())
        self.lua.execute("hook.onSimulationStart()")

    def test_capture_touches_only_mouse_and_watchdog_restores_it(self):
        self.lua.execute("command('CAPTURE')")
        self.assertTrue(self.lua.eval("states.Mouse"))
        self.assertFalse(self.lua.eval("states.Keyboard or states.Stick"))
        self.lua.execute("now=100.76; hook.onSimulationFrame()")
        self.assertFalse(self.lua.eval("states.Mouse"))

    def test_release_pause_and_stop_restore_devices(self):
        for callback in ("command('RELEASE')", "hook.onSimulationPause()", "hook.onSimulationStop()"):
            self.lua.execute("hook.onSimulationStart(); command('CAPTURE'); " + callback)
            self.assertFalse(self.lua.eval("states.Mouse"))

    def test_bad_token_and_paused_capture_are_rejected(self):
        self.lua.execute("command('CAPTURE','wrong')")
        self.assertFalse(self.lua.eval("states.Mouse"))
        self.lua.execute("hook.onSimulationPause(); command('CAPTURE')")
        self.assertFalse(self.lua.eval("states.Mouse"))

    def test_previously_disabled_mouse_is_never_reenabled(self):
        self.lua.execute("savedDisabled.Mouse=true; states.Mouse=true; command('CAPTURE'); command('RELEASE')")
        self.assertTrue(self.lua.eval("states.Mouse"))
        self.assertEqual(self.lua.eval("#changes"), 0)

    def test_missing_native_api_does_not_ack_capture(self):
        self.lua.execute("package.loaded['Input'].setDeviceDisabled=nil; command('CAPTURE')")
        self.assertTrue(self.lua.eval("replies[1]:find('NOT_READY') ~= nil"))

    def test_separate_hook_state_reads_saved_disabled_devices(self):
        self.lua.execute("""
          package.loaded['Input.Data']=nil
          loadfile=function() return function() return {devices={Mouse=true}} end end
          states.Mouse=true; command('CAPTURE'); command('RELEASE')
        """)
        self.assertTrue(self.lua.eval("states.Mouse"))
        self.assertEqual(self.lua.eval("#changes"), 0)

    def test_invalid_saved_input_config_prevents_capture(self):
        self.lua.execute("package.loaded['Input.Data']=nil; loadfile=function() return nil end; command('CAPTURE')")
        self.assertFalse(self.lua.eval("states.Mouse"))
        self.assertTrue(self.lua.eval("replies[1]:find('NOT_READY') ~= nil"))
