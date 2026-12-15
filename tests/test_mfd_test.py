import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from lupa.lua51 import LuaRuntime

from scripts import mfd_test as patch


class MfdProbeTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.g = self.lua.globals()
        self.lua.execute("""
            model='EA-18G'
            events={}
            log={INFO=1,write=function(tag,level,msg) table.insert(events,tag.." "..msg) end}
            params={LMDI_INDICATOR_INDEX=2}
            function get_aircraft_type() return model end
            function make_default_activity(dt) assert(dt==0.05) end
            function get_param_handle(k)
                return {get=function() return params[k] end,
                        set=function(_,v) params[k]=v end}
            end
            screen='GRW_LEFT_TAC'
            function get_cockpit_draw_argument_value(a) assert(a==55) return pb end
            function list_indication(id) assert(id==2) return screen end
        """)
        self.lua.execute((patch.SOURCE / 'device.lua').read_text())
        self.g.post_initialize()

    def test_method_logging_is_bounded_and_omits_display_contents(self):
        self.lua.execute("""
            screen='GRW_LEFT_TAC PRIVATE TEST CONTENT'
            SetCommand(3001,1)
            SetCommand(3001,0)
            for i=1,1200 do update() end
            release()
        """)
        trace = self.lua.eval("table.concat(events,'|')")
        for event in ('GrowlerMFD device.load', 'post_initialize aircraft=EA-18G enabled=true',
                      'SetCommand binding=3001 down', 'SetCommand binding=3001 up',
                      'checkTac method=binding index=2 result=marker_found',
                      'toggle method=binding page=1', 'update counter=60', 'release active=true'):
            self.assertIn(event, trace)
        self.assertNotIn('PRIVATE', trace)
        self.assertEqual(trace.count('update counter='), 2)
        self.assertLess(len(self.g.events), 15)

    def test_argument_failure_logged_once_and_binding_still_works(self):
        self.lua.execute("""
            screen='GRW_LEFT_TAC'
            function get_cockpit_draw_argument_value() error('unavailable') end
            for i=1,100 do update() end
            SetCommand(3001,1)
        """)
        self.assertEqual(self.lua.eval("table.concat(events,'|')").count('argument=55 read_failed'), 1)
        self.assertEqual(self.g.params.GRW_L_TEST_PAGE, 1)

    def test_pb_edges_and_return(self):
        g = self.g
        g.screen, g.pb = 'SUPT', 1
        g.update()
        g.screen = 'GRW_LEFT_TAC'
        g.update()
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 0)
        g.pb = 0
        g.update()
        g.pb = 1
        g.update()
        for _ in range(20):
            g.update()
        self.assertEqual(g.params.GRW_L_TEST_SECONDS, 1)
        g.pb = 0
        g.update()
        g.pb = 1
        g.update()
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 0)
        self.assertEqual(g.params.GRW_L_TEST_SECONDS, 0)
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertEqual(trace.count("checkTac method=PB2 index=2 result=marker_found"), 2)
        self.assertEqual(trace.count("toggle method=PB2"), 2)

    def test_binding_and_cleanup(self):
        g = self.g
        g.list_indication = None
        g.pb = 1
        g.update()
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 0)
        g.SetCommand(3001, 1)
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 0)
        g.SetCommand(3001, 0)
        self.lua.execute("function list_indication() return 'GRW_LEFT_TAC' end")
        g.SetCommand(3001, 1)
        g.SetCommand(3001, 1)
        g.SetCommand(3001, 0)
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 1)
        g.release()
        self.assertEqual(g.params.GRW_L_TEST_ENABLED, 0)
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 0)

    def tap(self, command):
        self.g.SetCommand(command, 1)
        self.g.SetCommand(command, 1)
        self.g.SetCommand(command, 0)

    def test_hat_focus_select_back(self):
        p = self.g.params
        self.tap(3001)
        self.g.screen = 'GRW_HSD_READY'
        self.tap(3007)
        self.assertEqual(p.GRW_HSD_CURSOR, 6)
        self.tap(3007)
        self.tap(3009)
        self.assertEqual(p.GRW_HSD_CURSOR, 9)
        self.tap(3002)
        self.tap(3003)
        self.tap(3004)
        self.assertEqual((p.GRW_HSD_CURSOR, p.GRW_HSD_PICK), (9, 0))
        self.tap(3002)
        self.tap(3003)
        self.tap(3004)
        self.tap(3009)
        self.assertEqual((p.GRW_HSD_CURSOR, p.GRW_HSD_PICK), (4, 1))
        self.tap(3005)
        self.assertEqual((p.GRW_L_TEST_PAGE, p.GRW_HSD_PICK), (1, 0))
        self.tap(3005)
        self.assertEqual((p.GRW_L_TEST_PAGE, p.GRW_HSD_FOCUS), (0, 0))

    def test_axes_and_departure(self):
        g = self.g
        self.tap(3001)
        g.screen = 'GRW_HSD_READY'
        for v in (0.2, 0.7, 0.5, -0.8):
            g.SetCommand(3010, v)
        self.assertEqual(g.params.GRW_HSD_CURSOR, 6)
        g.SetCommand(3010, 0)
        g.SetCommand(3010, -1)
        g.SetCommand(3011, 1)
        self.assertEqual(g.params.GRW_HSD_CURSOR, 2)
        g.screen = 'SUPT'
        self.tap(3004)
        self.assertEqual(g.params.GRW_HSD_PICK, 0)
        for _ in range(10):
            g.update()
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 0)
        self.tap(3001)
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 0)

    def test_other_airframes(self):
        for model in ['FA-18E', 'FA-18F', None]:
            self.g.model = model
            self.g.post_initialize()
            self.g.SetCommand(3001, 1)
            self.assertEqual(self.g.params.GRW_L_TEST_ENABLED, 0)
            self.assertEqual(self.g.params.GRW_L_TEST_PAGE, 0)

    def test_display_gate(self):
        page = (patch.SOURCE / 'page.lua').read_text()
        for name in ['MDI_right', 'AMPCD', 'HUD', 'MDI_left']:
            self.g.MDG_init_specifics = 'path/' + name + '_specifics.lua'
            self.lua.execute("""
                seen={}
                function addPlaceholderParam(n) seen[n]=true end
                addStrokeText=addPlaceholderParam
                addStrokeTextParam=addPlaceholderParam
                addStrokeCircle=addPlaceholderParam
                addStrokeBox=addPlaceholderParam
            """)
            self.lua.execute(page)
            self.assertEqual(bool(self.g.seen.GRW_TIME), name == 'MDI_left')
        self.assertEqual(self.lua.eval("table.concat(events,'|')").count("page.ready"), 1)


class PatchTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows launcher")
    def test_auto_selects_client_and_blocks_active_dcs(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            scripts = base / "scripts"
            scripts.mkdir()
            for name in ("autoinstall.bat", "autoinstall-mfd.bat", "uninstall-mfd.bat",
                         "scripts/autoinstall-mfd.ps1", "scripts/growler-task.ps1"):
                shutil.copyfile(project / name, base / name)
            with (scripts / "growler-task.ps1").open("a") as helper:
                helper.write("""
function Get-ItemProperty {}
function Get-GrowlerSavedGames { $env:TEST_SAVED }
function Get-Process { if ($env:TEST_BUSY) { 'DCS' } }
""")
            (scripts / "mfd_test.py").write_text(
                "import sys, os\nassert sys.argv[1:] == [os.environ['TEST_MODE'], os.environ['TEST_PLAYER']]\n")
            for profile in ("DCS.server", "DCS.client"):
                player = base / profile / "Mods/aircraft/CJS Player"
                (player / "Input/EA-18G").mkdir(parents=True)
                (player / "Cockpit/Scripts").mkdir(parents=True)
                (player / "Cockpit/Scripts/device_init.lua").touch()
                (player / "entry.lua").touch()
            for mode, name, busy in (("install", "autoinstall", "1"), ("install", "autoinstall", ""),
                                     ("remove", "uninstall", "")):
                env = dict(os.environ, TEST_SAVED=tmp, TEST_BUSY=busy, TEST_MODE=mode, TEST_PLAYER=str(player))
                run = subprocess.run([str(base / (name + "-mfd.bat"))], env=env, input=b"\n",
                                     capture_output=True, timeout=20)
                transcript = (base / "build" / f"mfd-{mode}.log").read_text(encoding="utf-8-sig")
                self.assertIn("Automatic discovery found 1", transcript)
                if busy:
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn(b"Close DCS", run.stderr)
                    self.assertIn("Setup stopped: Close DCS", transcript)
                else:
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertNotIn("Setup stopped", transcript)

    def test_round_trip(self):
        from unittest.mock import patch as override
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = {n: b'-- fixture\nreturn res\n' if n.startswith('Input/') else b'-- fixture\n'
                    for n in patch.HASHES}
            data[patch.MENU] = b'add_PB_label(1, {"A", nil})\naddMenuLabel("TAC", rootName, nil, true)\n'
            for name, raw in data.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(raw)
            with self.assertRaises(ValueError):
                patch.apply(root, 'install')
            with override.dict(patch.HASHES, {k: hashlib.sha256(v).hexdigest() for k,v in data.items()}):
                replace = patch.replace
                events = []

                def fail_second_write(path, raw):
                    if path == root / patch.INIT:
                        raise OSError("test write failure")
                    replace(path, raw)

                with override.object(patch, 'replace', fail_second_write), self.assertRaises(OSError):
                    patch.apply(root, 'install', events.append)
                self.assertIn(f"rollback restored {patch.DEVICES}", events)
                self.assertEqual((root / patch.DEVICES).read_bytes(), data[patch.DEVICES])
                self.assertFalse((root / ".growler-mfd-test-backup").exists())
                patch.apply(root, 'install')
                device = root / patch.DEVICE
                installed = device.read_bytes()
                for kind, count in (("joystick", 2), ("keyboard", 0)):
                    lua = LuaRuntime()
                    lua.execute("devices={GROWLER_MFD_TEST=42};res={keyCommands={},axisCommands={}}")
                    profile = lua.execute((root / f"Input/EA-18G/{kind}/default.lua").read_bytes())
                    self.assertEqual(len(profile.keyCommands), 9)
                    self.assertEqual(len(profile.axisCommands), count)
                    self.assertEqual(profile.keyCommands[9].down, 3009)
                menu = (root / patch.MENU).read_bytes()
                for display, parent in (("left", "GRW_STOCK_TAC"), ("right", None)):
                    lua = LuaRuntime()
                    lua.globals().MDG_init_specifics = f"MDI_{display}_specifics.lua"
                    lua.execute("""
                        function add_PB_label(i,t) pbParent=t[2] end
                        function addMenuLabel(n,p) titleParent=p end
                        function noop() end
                        addPlaceholderParam=noop;addStrokeText=noop;addStrokeTextParam=noop
                        addStrokeBox=noop;addStrokeCircle=noop;print=noop
                    """)
                    lua.execute(menu)
                    self.assertEqual(lua.globals().pbParent, parent)
                    self.assertEqual(lua.globals().titleParent, parent)
                patch.apply(root, 'install')
                patch.apply(root, 'check')
                self.assertEqual(device.read_bytes(), installed)
                device.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    patch.apply(root, 'install')
                with self.assertRaises(ValueError):
                    patch.apply(root, 'remove')
                device.write_bytes(installed)
                patch.apply(root, 'remove')
                self.assertFalse(device.exists())
                for name, raw in data.items():
                    self.assertEqual((root / name).read_bytes(), raw)
