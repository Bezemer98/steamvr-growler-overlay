import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from lupa.lua51 import LuaRuntime

from scripts import mfd_test as patch


PROFILE = """
devices={GROWLER_MFD_TEST=42,HOTAS=13,MDI_LEFT=35,MDI_RIGHT=36}
MDI_commands={}
for i=1,20 do MDI_commands["MDI_PB_"..i]=3010+i end
hotas_commands={STICK_SENSOR_CONTROL_LEFT=3007,
    THROTTLE_DESIGNATOR_CONTROLLER_LEFT=3021,
    THROTTLE_DESIGNATOR_CONTROLLER_RIGHT=3022,
    THROTTLE_DESIGNATOR_CONTROLLER_UP=3019,
    THROTTLE_DESIGNATOR_CONTROLLER_DOWN=3020,
    THROTTLE_DESIGNATOR_CONTROLLER_DEPRESS=3023,
    THROTTLE_DESIGNATOR_CONTROLLER_HOR_AXIS=3044,
    THROTTLE_DESIGNATOR_CONTROLLER_VERT_AXIS=3043}
"""


class MfdProbeTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.g = self.lua.globals()
        self.lua.execute(PROFILE)
        self.lua.execute("""
            model='EA-18G'
            LockOn_Options={script_path='test/'}
            function dofile() end
            sent={}; hidden={}
            function dispatch_action(d,k,v) table.insert(sent, {d,k,v}) end
            function get_clickable_element_reference(n)
                return {hide=function(_,state) hidden[n]=state end}
            end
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
        self.assertLess(len(self.g.events), 20)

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
        self.tap(3002)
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
        self.tap(3002)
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

    def test_native_routing_and_bezel_restore(self):
        g = self.g
        self.tap(3101)
        self.assertEqual(len(g.sent), 2)
        self.assertEqual(tuple(g.sent[1].values()), (13, 3007, 1))
        g.SetCommand(3107, 0.8)
        self.tap(3001)
        self.assertEqual(g.sent[4][3], 0)
        self.assertEqual(g.params.GRW_HSD_FOCUS, 0)
        self.assertEqual(sum(g.hidden.values()), 19)
        self.assertIsNone(g.hidden.pnt_55)
        self.assertIsNone(g.hidden.pnt_71)
        self.assertTrue(g.hidden.pnt_75)
        self.tap(3103)
        self.assertEqual(g.params.GRW_HSD_CURSOR, 5)
        self.tap(3101)
        self.tap(3101)
        self.tap(3103)
        self.tap(3106)
        g.SetCommand(3108, 1)
        self.assertEqual((g.params.GRW_HSD_CURSOR, g.params.GRW_HSD_PICK), (3, 6))
        self.tap(3001)
        self.assertFalse(any(g.hidden.values()))
        self.assertEqual(len(g.sent), 4)
        self.tap(3104)
        self.assertEqual(tuple(g.sent[5].values()), (13, 3019, 1))
        self.assertEqual(tuple(g.sent[6].values()), (13, 3019, 0))

    def test_bezel_unavailable_warns_and_focus_can_still_work(self):
        self.g.get_clickable_element_reference = None
        self.tap(3001)
        self.tap(3101)
        self.assertEqual(self.g.params.GRW_HSD_BEZEL, 0)
        self.assertEqual(self.g.params.GRW_HSD_FOCUS, 1)
        self.assertIn('bezel hidden=0/19', self.lua.eval("table.concat(events,'|')"))

    def test_release_owner_across_transitions(self):
        g = self.g
        g.SetCommand(3102, 1)
        self.tap(3001)
        g.SetCommand(3102, 0)
        self.assertEqual(len(g.sent), 2)
        g.SetCommand(3106, 1)
        g.screen = 'SUPT'
        for _ in range(10):
            g.update()
        self.assertFalse(any(g.hidden.values()))
        g.SetCommand(3106, 0)
        self.assertEqual(len(g.sent), 2)
        self.tap(3101)
        self.assertEqual(len(g.sent), 4)

    def test_slew_logging_and_hysteresis(self):
        self.tap(3001)
        self.tap(3101)
        g = self.g
        for _ in range(500):
            g.SetCommand(3107, 0.02)
        for v in (0.50, 0.24, 0.49, 0.05, -0.5):
            g.SetCommand(3107, v)
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertEqual(trace.count("rx code=3107"), 4)
        self.assertEqual(trace.count("method=TDC-axisX"), 2)
        self.assertEqual(g.params.GRW_HSD_CURSOR, 5)

    def test_other_airframes(self):
        for model in ['FA-18E', 'FA-18F', None]:
            self.g.model = model
            self.g.post_initialize()
            self.g.SetCommand(3001, 1)
            self.assertEqual(self.g.params.GRW_L_TEST_ENABLED, 0)
            self.assertEqual(self.g.params.GRW_L_TEST_PAGE, 0)

    def test_vpc_probes_are_grid_only_and_never_forwarded(self):
        g = self.g
        self.tap(3116)
        g.SetCommand(3117, 0.8)
        g.SetCommand(3111, 1)
        self.tap(3001)
        g.SetCommand(3111, 0)
        self.assertEqual(g.params.GRW_HSD_FOCUS, 0)
        self.tap(3111)
        self.tap(3111)
        self.tap(3116)
        g.SetCommand(3117, 0.7)
        self.assertEqual((g.params.GRW_HSD_PICK, g.params.GRW_HSD_CURSOR), (5, 6))
        g.SetCommand(3118, 0.8)
        self.assertEqual(g.params.GRW_HSD_CURSOR, 3)
        self.tap(3001)
        g.SetCommand(3117, 0)
        g.SetCommand(3118, 0)
        self.tap(3111)
        g.release()
        self.assertEqual(len(g.sent), 0)
        self.assertIn("method=probe-SCS-left HSD focus=1", self.lua.eval("table.concat(events,'|')"))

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


LOADER_FIXTURE = b"""
local function addKeyCommands(profileName, layerName, modifiers)
    local keyCommands = InputData.getProfileKeyCommands(profileName)
    for i, command in ipairs(keyCommands) do
        Input.addKeyCombo(command)
    end
end
local function addAxisCommands(profileName, layerName, modifiers)
    local axisCommands = InputData.getProfileAxisCommands(profileName)
    for i, command in ipairs(axisCommands) do
        Input.addAxisCombo(command)
    end
end
return function(layer)
    addKeyCommands("test",layer,mods or {})
    addAxisCommands("test",layer,mods or {})
end
"""


class ResolvedRouterTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.g = self.lua.globals()
        self.lua.execute("""
            keys = {}; axes = {}; events = {}
            local combos={stick={{key='JOY_BTN11',valid=true,reformers={'mod'}}}}
            for i,n in ipairs({3007,3021,3022,3019,3020,3023}) do
                keys[i]={cockpit_device_id=13,down=n,up=n,value_down=1,value_up=0,combos=combos}
            end
            keys[7]={cockpit_device_id=35,down=3012,up=3012}
            keys[8]={cockpit_device_id=83,down=3001,growler_hsd_rev=6}
            keys[9]={cockpit_device_id=14,down=3007,up=3007}
            axes[1]={cockpit_device_id=13,action=3044,combos={throttle={{valid=true,filter={invert=true}}}}}
            axes[2]={cockpit_device_id=13,action=3043}
            axes[3]={cockpit_device_id=83,action=3010,growler_hsd_rev=6}
            log={INFO=1,write=function(_,_,line)table.insert(events,line)end}
            InputData={getProfileKeyCommands=function()return keys end,
                       getProfileAxisCommands=function()return axes end}
            Input={addKeyCombo=function(c)table.insert(k,c)end,
                   addAxisCombo=function(c)table.insert(a,c)end}
        """)
        self.loader = self.lua.execute(patch.patch_loader(LOADER_FIXTURE))

    def load(self, layer="Unit EA-18G"):
        self.lua.execute("k={}; a={}")
        self.loader(layer)

    def test_late_binding_preserves_assignments_filters_and_originals(self):
        for _ in range(2):
            self.load()
            self.lua.execute("""
                for i=1,6 do
                    assert(k[i].down==3100+i and k[i].up==k[i].down and k[i].cockpit_device_id==83)
                    assert(keys[i].cockpit_device_id==13 and k[i].combos==keys[i].combos)
                end
                assert(keys[1].down==3007 and k[7]==keys[7] and k[8]==keys[8] and k[9]==keys[9])
                assert(k[1].combos.stick[1].reformers[1]=='mod')
                assert(a[1].action==3107 and a[2].action==3108 and axes[1].action==3044)
                assert(a[1].combos==axes[1].combos and a[1].combos.throttle[1].filter.invert)
            """)
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("match=SCS-left native=13/3007 test=83/3101 valid=1", trace)
        self.assertNotIn("JOY_BTN", trace)

    def test_loader_logs_through_module_without_global_logger(self):
        self.lua.execute("package.loaded.log=log; log=nil")
        self.load()
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("keys routed=6", trace)
        self.assertIn("axes routed=2", trace)

    def vpc_layout(self):
        self.lua.execute("""
            vpc = 'LEFT VPC Throttle MT-50CM3 {SIMULATED}'
            InputUtils = {getInputEvent=function(key) return key end}
            InputData.createAxisFilter=function(t) return t end
            InputData.getKeyIsInUseInUiLayer=function(_,key) return key==uiKey end
            for i,id in ipairs({3005,3006,3008,3045}) do
                local button=({20,18,17,16})[i]
                keys[9+i]={cockpit_device_id=13,down=id,up=id,
                    combos={[vpc]={{key='JOY_BTN'..button,valid=true}}}}
            end
            keys[1].combos={Keyboard={{key=',',valid=true,reformers={'RAlt'}}}}
            keys[6].combos={Keyboard={{key='Enter',valid=true}}}
            axes[1].combos={[vpc]={}}
        """)

    def test_keyboard_only_vpc_layout_and_axis_probes(self):
        self.vpc_layout()
        for _ in range(2):
            self.load()
            self.lua.execute("""
                assert(#keys==13 and #k==15 and #axes==3 and #a==5)
                assert(k[1].combos.Keyboard[1].reformers[1]=='RAlt')
                assert(k[14].down==3111 and k[14].up==3111 and k[14].combos[vpc][1].key=='JOY_BTN19')
                assert(k[15].down==3116 and k[15].combos[vpc][1].key=='JOY_BTN13')
                assert(a[4].action==3117 and not a[4].combos[vpc][1].filter.invert)
                assert(a[5].action==3118 and a[5].combos[vpc][1].filter.invert)
                for i=10,13 do assert(k[i]==keys[i]) end
            """)
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("keyboard=1 nonkeyboard=0", trace)
        self.assertNotIn("SIMULATED", trace)

    def test_existing_controls_ui_and_modifiers_win_over_probes(self):
        self.vpc_layout()
        self.lua.execute("""
            keys[1].combos.stick={{key='JOY_BTN11',valid=true}}
            mods={shift={deviceName=vpc,key='JOY_BTN13'}}
            uiKey='JOY_X'
            axes[4]={cockpit_device_id=20,action=3030,combos={[vpc]={{key='JOY_Y',valid=false}}}}
        """)
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1].down==3101 and a[4]==axes[4])")
        trace = self.lua.eval("table.concat(events,'|')")
        for reason in ('existing_controller_binding', 'modifier', 'ui_layer', 'assigned'):
            self.assertIn('reason=' + reason, trace)

    def test_incomplete_or_ambiguous_hat_never_guesses(self):
        self.vpc_layout()
        self.lua.execute("keys[13].combos[vpc][1].valid=false")
        self.load()
        self.lua.execute("""
            assert(#k==#keys and #a==#axes)
            keys[13].combos[vpc][1].valid=true
            for i=10,13 do
                keys[i].combos['LEFT VPC Throttle MT-50CM3 {SECOND}']=keys[i].combos[vpc]
            end
        """)
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes)")

    def test_unavailable_ui_checks_leave_native_routing_intact(self):
        self.vpc_layout()
        self.lua.execute("InputData.getKeyIsInUseInUiLayer=nil")
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1].down==3101 and a[1].action==3107)")
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn('compatibility_check_failed stage=check_JOY_BTN19', trace)

    def test_other_layers_and_unmarked_profiles_pass_through(self):
        for layer in ("Unit FA-18E","Unit FA-18F","Unit F-16C_50","Unit EA-18G Test","UI"):
            self.load(layer)
            self.lua.execute("assert(k[1]==keys[1] and a[1]==axes[1])")
        self.lua.execute("keys[8].growler_hsd_rev=nil; axes[3].growler_hsd_rev=nil")
        self.load()
        self.lua.execute("assert(k[1]==keys[1] and a[1]==axes[1])")

    def test_malformed_and_duplicate_rows_fail_open(self):
        self.lua.execute("keys[6].up=7; axes[4]=axes[2]")
        self.load()
        self.lua.execute("assert(k[1]==keys[1] and a[1]==axes[1])")
        self.lua.execute("keys[6].up=3023; keys[2].combos=1; axes[4]=nil; axes[2].action=1")
        self.load()
        self.lua.execute("assert(k[1]==keys[1] and a[1]==axes[1])")

    def test_reject_ambiguous_loader(self):
        for data in (b"return {}", LOADER_FIXTURE*2, patch.patch_loader(LOADER_FIXTURE)):
            with self.assertRaises(ValueError):
                patch.patch_loader(data)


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
                "import sys, os\nmode=os.environ['TEST_MODE']\n"
                "extra=['--dcs-root',os.environ['TEST_DCS']] if mode=='install' else []\n"
                "assert sys.argv[1:] == [mode, os.environ['TEST_PLAYER']]+extra\n")
            client = base / "DCS World"
            # Installation is outside the simulated Saved Games profile.
            (client / "bin").mkdir(parents=True)
            (client / "bin/DCS.exe").touch()
            (client / patch.LOADER).parent.mkdir(parents=True)
            (client / patch.LOADER).write_bytes(LOADER_FIXTURE)
            for profile in ("DCS.server", "DCS.client"):
                player = base / profile / "Mods/aircraft/CJS Player"
                (player / "Input/EA-18G").mkdir(parents=True)
                (player / "Cockpit/Scripts").mkdir(parents=True)
                (player / "Cockpit/Scripts/device_init.lua").touch()
                (player / "entry.lua").touch()
                (base / profile / "Logs").mkdir()
                (base / profile / "Logs/dcs.log").write_text(f'Command line: "{client}/bin/DCS.exe"')
            for mode, name, busy in (("install", "autoinstall", "1"), ("install", "autoinstall", ""),
                                     ("remove", "uninstall", "")):
                env = dict(os.environ, TEST_SAVED=tmp, TEST_DCS=str(client), TEST_BUSY=busy, TEST_MODE=mode, TEST_PLAYER=str(player))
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
            client = root / "client"
            loader = client / patch.LOADER
            loader.parent.mkdir(parents=True)
            loader.write_bytes(LOADER_FIXTURE)
            (client / "bin").mkdir()
            (client / "bin/DCS.exe").touch()
            data = {n: b'-- fixture\nreturn res\n' if n.startswith('Input/') else b'-- fixture\n'
                    for n in patch.HASHES}
            data[patch.MENU] = b'add_PB_label(1, {"A", nil})\naddMenuLabel("TAC", rootName, nil, true)\n'
            for name, raw in data.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(raw)
            with self.assertRaises(ValueError):
                patch.apply(root, 'install')
            for n in patch.ROUTE_DEFS:
                (root / n).write_bytes(b"fixture")
            defs = override.dict(patch.ROUTE_DEFS, {n: hashlib.sha256(b"fixture").hexdigest()
                                                    for n in patch.ROUTE_DEFS})
            defs.start()
            self.addCleanup(defs.stop)
            with override.dict(patch.HASHES, {k: hashlib.sha256(v).hexdigest() for k,v in data.items()}):
                replace = patch.replace
                events = []

                def fail_second_write(path, raw):
                    if path == root / patch.INIT:
                        raise OSError("test write failure")
                    replace(path, raw)

                with override.object(patch, 'replace', fail_second_write), self.assertRaises(OSError):
                    patch.apply(root, 'install', events.append, client)
                self.assertIn(f"rollback restored {patch.DEVICES}", events)
                self.assertEqual((root / patch.DEVICES).read_bytes(), data[patch.DEVICES])
                self.assertFalse((root / ".growler-mfd-test-backup").exists())

                def fail_loader_write(path, raw):
                    if path == loader:
                        raise PermissionError("test loader write failure")
                    replace(path, raw)

                with override.object(patch, "replace", fail_loader_write), self.assertRaises(PermissionError):
                    patch.apply(root, "install", dcs_root=client)
                self.assertFalse((root / patch.DEVICE).exists())
                self.assertEqual(loader.read_bytes(), LOADER_FIXTURE)
                (client / "bin/DCS_server.exe").touch()
                with self.assertRaises(ValueError):
                    patch.apply(root, "install", dcs_root=client)
                (client / "bin/DCS_server.exe").unlink()
                patch.apply(root, "check", dcs_root=client)
                patch.apply(root, "install", dcs_root=client)
                self.assertEqual(loader.read_bytes(), patch.patch_loader(LOADER_FIXTURE))
                loader.write_bytes(LOADER_FIXTURE)
                with self.assertRaisesRegex(ValueError, "Incomplete installation"):
                    patch.apply(root, "check")
                with override.object(patch, "replace", fail_loader_write), self.assertRaises(PermissionError):
                    patch.apply(root, "install")
                self.assertEqual(loader.read_bytes(), LOADER_FIXTURE)
                patch.apply(root, "install")
                self.assertEqual(loader.read_bytes(), patch.patch_loader(LOADER_FIXTURE))
                device = root / patch.DEVICE
                installed = device.read_bytes()
                for kind, count in (("joystick", 2), ("keyboard", 0)):
                    lua = LuaRuntime()
                    lua.execute(PROFILE)
                    lua.execute("res={keyCommands={},axisCommands={}}")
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
                loader.write_bytes(patch.patch_loader(LOADER_FIXTURE) + b'-- changed')
                with self.assertRaises(ValueError):
                    patch.apply(root, 'remove')
                loader.write_bytes(patch.patch_loader(LOADER_FIXTURE))
                patch.apply(root, 'remove')
                self.assertEqual(loader.read_bytes(), LOADER_FIXTURE)
                patch.apply(root, 'install', dcs_root=client)
                loader.write_bytes(b'-- DCS repair')
                patch.apply(root, 'remove')
                self.assertEqual(loader.read_bytes(), b'-- DCS repair')
                self.assertFalse(device.exists())
                for name, raw in data.items():
                    self.assertEqual((root / name).read_bytes(), raw)
