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


class NativeDisplayTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.g = self.lua.globals()
        self.lua.execute("""
            params = {LMDI_INDICATOR_INDEX=1, RMDI_INDICATOR_INDEX=2, AMPCD_INDICATOR_INDEX=3,
                      HUD_INDICATOR_INDEX=0}
            aircraft='EA-18G'
            function get_aircraft_type() return aircraft end
            function get_param_handle(name)
                return {get=function() return params[name] end, set=function(_,v) params[name]=v end}
            end
            events,indications,calls={},{},0
            log={INFO=1,write=function(_,_,line)table.insert(events,line)end}
            function make_default_activity(t) period=t end
            function list_indication(id) calls=calls+1; return indications[id] end
            function advance(n) for i=1,n do update() end end
        """)
        self.lua.execute((patch.SOURCE / "device.lua").read_bytes())

    def test_logging_is_passive_bounded_and_follows_transfer(self):
        self.lua.execute("""
            post_initialize()
            assert(SetCommand==nil and params.GRW_L_TEST_ENABLED==1)
            indications[1]="TDC_Line_Right private"
            advance(10)
            assert(calls==3)
            indications[1]="GRW_HSD_READY GRW_HSD_PRIORITY TDC_diamond_box GRW_HSD_TICK_L private"
            advance(10)
            indications[1]="GRW_HSD_READY"
            indications[2]="TDC_diamond_box"
            advance(10)
            indications[2]=nil
            indications[3]="TDC_diamond_box"
            advance(10)
            indications[3]=nil
            indications[0]="TDC_priority_symbol"
            advance(10)
            indications[0]=nil
            indications[1]="GRW_HSD_READY GRW_HSD_PRIORITY"
            advance(310)
            assert(#events < 15 and calls < 750)
            release()
            local prior=calls
            advance(10)
            assert(calls==prior and params.GRW_L_TEST_ENABLED==0 and params.GRW_HSD_FOCUS==nil)
        """)
        trace = self.lua.eval("table.concat(events,'|')")
        for expected in ("LMDI=no_marker", "LMDI=HSD+priority+diamond+cursor", "LMDI=HSD RMDI=diamond",
                         "AMPCD=diamond", "HUD=dot", "LMDI=HSD+priority"):
            self.assertIn(expected, trace)
        self.assertNotIn("private", trace)

    def test_missing_telemetry_never_disables_overlay_or_assigns_focus(self):
        self.lua.execute("""
            post_initialize()
            params.LMDI_INDICATOR_INDEX=-1
            advance(6)
            params.LMDI_INDICATOR_INDEX=1
            function list_indication() error('private') end
            function get_cockpit_draw_argument_value() error('private') end
            advance(10)
            list_indication=nil
            advance(40)
            assert(params.GRW_L_TEST_ENABLED==1 and #events < 13)
        """)
        trace = self.lua.eval("table.concat(events,'|')")
        for expected in ("bad_index", "read_failed", "unavailable"):
            self.assertIn(expected, trace)
        self.assertNotIn("private", trace)
        self.assertNotIn("HSD+priority", trace)

    def test_other_airframes(self):
        for model in ("FA-18E", "FA-18F", "EA-18G-test", None):
            self.g.aircraft = model
            self.lua.execute("post_initialize(); advance(10); assert(params.GRW_L_TEST_ENABLED==0 and calls==0)")

    def test_layer_uses_native_priority_and_cursor_transform(self):
        self.lua.execute("""
            TDC_Root="nativeRoot"
            function addPlaceholderParam(n,p,parent,c,h)
                local v=h[1]=="GRW_L_TEST_ENABLED" and (enabled and 1 or 0) or code
                visible[n]=(not parent or visible[parent]) and v>c[1][3] and v<c[1][4]
            end
            function addPlaceholder(n,p,parent,c)
                assert(c[1][1]=="TDC_assignedDisplay")
                visible[n]=visible[parent] and priority
            end
            function addStrokeText(n,v,s,a,p,parent) visible[n]=visible[parent] end
            function addStrokeBox(n,w,h,a,p,parent) visible[n]=visible[parent] end
            function addStrokeLine(n,l,p,r,parent) visible[n]=visible[parent] end
        """)
        self.g.draw = self.lua.compile((patch.SOURCE / "page.lua").read_bytes())
        self.lua.execute("""
            for _,display in ipairs({'MDI_left','MDI_right','AMPCD'}) do
                MDG_init_specifics=display..'_specifics.lua'
                for i=0,63 do
                    enabled=i%2==1
                    priority=i%4>=2
                    position=i%8>=4
                    code=math.floor(i/8)
                    visible={nativeRoot=priority and position}
                    draw()
                    local left=display=='MDI_left' and enabled
                    assert((not not visible.GRW_HSD_READY)==left)
                    assert((not not visible.GRW_HSD_PRIORITY)==(left and priority))
                    assert((not not visible.GRW_HSD_TICK_L)==(left and priority and position))
                    for j=1,8 do
                        assert((not not visible['GRW_EW_LABEL_'..j])==(left and code==j-1))
                    end
                end
            end
        """)

    def test_read_only_panel_poll_and_stale_cleanup(self):
        self.lua.execute("""
            now=1800000000; base=""; ready=true; running=true; lastReply=now
            state={esm={task="FOCUS"},xmit=true}
            io=nil; LockOn_Options=nil
            hook={onSimulationFrame=function()frames=(frames or 0)+1 end,onSimulationStop=function()stopped=true end}
            socket={gettime=function()return now end,udp=function()
                return {settimeout=function()return true end,close=function()end,
                    setpeername=function(_,ip) return ip=="127.0.0.1" end,
                    setsockname=function(_,ip) return ip=="127.0.0.1" end,
                    send=function(_,v) request=v; return #v end,
                    receivefrom=function()local v=request; request=nil; return v,"127.0.0.1",32123 end,
                    sendto=function(_,v) reply=v; return #v end,
                    receive=function()local v=reply; reply=nil; return v end}
            end}
            package.loaded.socket=socket
        """)
        config = "55555 " + "a"*64
        for name in ("device.lua", "ew_panel.lua"):
            template = (patch.SOURCE / name).read_bytes()
            self.lua.execute(patch.configured(template, config))
            for bad in (None, "55555 1", "11111 " + "a"*64, config + '"'):
                with self.assertRaises(ValueError):
                    patch.configured(template, bad)
        self.lua.execute("""
            post_initialize()
            update(); hook.onSimulationFrame(); update()
            assert(params.GRW_EW_STATUS==7 and frames==1)
            now=now+0.4; state.esm.task='WIDE'; state.xmit=false
            advance(3); hook.onSimulationFrame(); update()
            assert(params.GRW_EW_STATUS==2)
            now=now+2; advance(3); hook.onSimulationFrame(); update()
            assert(params.GRW_EW_STATUS==1)
            hook.onSimulationStop(); assert(stopped)
            now=now+2; reply=string.rep("b",64).." 1800000004400 7"; update()
            assert(params.GRW_EW_STATUS==0)
            release()
        """)
        panel = (patch.SOURCE.parent / "Growler_NativePanel.lua").read_bytes()
        self.lua.compile(patch.patch_panel(panel))
        with self.assertRaises(ValueError):
            patch.patch_panel(patch.patch_panel(panel))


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
            keys[8]={cockpit_device_id=35,down=3005,up=3005}
            keys[1].growler_hsd_rev=8
            keys[9]={cockpit_device_id=14,down=3007,up=3007}
            axes[1]={cockpit_device_id=13,action=3044,combos={throttle={{valid=true,filter={invert=true}}}}}
            axes[2]={cockpit_device_id=13,action=3043}
            axes[3]={cockpit_device_id=35,action=3010}
            for i,id in ipairs({3005,3006,3008,3045}) do
                keys[9+i]={cockpit_device_id=13,down=id,up=id,value_down=1,value_up=0,combos={}}
            end
            axes[1].growler_hsd_rev=8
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
                    assert(k[i]==keys[i] and k[i].up==k[i].down and k[i].cockpit_device_id==13)
                    assert(keys[i].cockpit_device_id==13 and k[i].combos==keys[i].combos)
                end
                assert(keys[1].down==3007 and k[7]==keys[7] and k[8]==keys[8] and k[9]==keys[9])
                assert(k[1].combos.stick[1].reformers[1]=='mod')
                assert(a[1]==axes[1] and a[2]==axes[2] and axes[1].action==3044)
                assert(a[1].combos==axes[1].combos and a[1].combos.throttle[1].filter.invert)
            """)
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("match=SCS-left native=13/3007 valid=1", trace)
        self.assertNotIn("JOY_BTN", trace)

    def test_loader_logs_through_module_without_global_logger(self):
        self.lua.execute("package.loaded.log=log; log=nil")
        self.load()
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("keys passthrough=10", trace)
        self.assertIn("axes passthrough=2", trace)

    def vpc_layout(self):
        self.lua.execute("""
            vpc = 'LEFT VPC Throttle MT-50CM3 {SIMULATED}'
            InputUtils = {getInputEvent=function(key) return key end}
            InputData.createAxisFilter=function(t) return t end
            InputData.getKeyIsInUseInUiLayer=function(_,key) return key==uiKey end
            for i,id in ipairs({3005,3006,3008,3045}) do
                local button=({20,18,17,16})[i]
                keys[9+i].combos[vpc]={{key='JOY_BTN'..button,valid=true}}
            end
            keys[1].combos={Keyboard={{key=',',valid=true,reformers={'RAlt'}}}}
            keys[6].combos={Keyboard={{key='Enter',valid=true}}}
            axes[1].combos={[vpc]={}}
        """)

    def test_keyboard_only_vpc_layout_gets_native_buttons_and_axes(self):
        self.vpc_layout()
        for _ in range(2):
            self.load()
            self.lua.execute("""
                assert(#keys==13 and #k==15 and #axes==3 and #a==5)
                assert(k[1].combos.Keyboard[1].reformers[1]=='RAlt')
                assert(k[14].down==3007 and k[14].up==3007 and k[14].combos[vpc][1].key=='JOY_BTN19')
                assert(k[15].down==3023 and k[15].up==3023 and k[15].combos[vpc][1].key=='JOY_BTN13')
                assert(a[4].action==3044 and not a[4].combos[vpc][1].filter.invert)
                assert(a[5].action==3043 and a[5].combos[vpc][1].filter.invert)
                for i=1,13 do assert(k[i]==keys[i]) end
                for i=14,15 do
                    assert(k[i].cockpit_device_id==13 and k[i].value_down==1 and k[i].value_up==0)
                end
                assert(a[4].cockpit_device_id==13 and a[5].cockpit_device_id==13)
                assert(a[4].combos[vpc][1].filter.deadzone==0.03)
            """)
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn("keyboard=1 nonkeyboard=0", trace)
        self.assertNotIn("SIMULATED", trace)

    def test_existing_controls_ui_and_modifiers_win_over_additions(self):
        self.vpc_layout()
        self.lua.execute("""
            keys[1].combos.stick={{key='JOY_BTN11',valid=true}}
            mods={shift={deviceName=vpc,key='JOY_BTN13'}}
            uiKey='JOY_X'
            axes[4]={cockpit_device_id=20,action=3030,combos={[vpc]={{key='JOY_Y',valid=false}}}}
        """)
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1].down==3007 and a[4]==axes[4])")
        trace = self.lua.eval("table.concat(events,'|')")
        for reason in ('existing_controller_binding', 'modifier', 'ui_layer', 'assigned'):
            self.assertIn('reason=' + reason, trace)

    def test_second_filter_failure_leaves_axes_unchanged_and_logs_no_additions(self):
        self.vpc_layout()
        self.lua.execute("""
            function InputData.createAxisFilter(filter)
                if filter.invert then error("incompatible") end
                return filter
            end
        """)
        self.load()
        self.lua.execute("assert(#a==#axes and #k==15 and a[1]==axes[1])")
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn('stage=filter_JOY_Y', trace)
        self.assertNotIn('axes binding added', trace)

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
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1].down==3007 and a[1].action==3044)")
        trace = self.lua.eval("table.concat(events,'|')")
        self.assertIn('compatibility_check_failed stage=check_JOY_BTN19', trace)

    def test_other_layers_and_unmarked_profiles_pass_through(self):
        self.vpc_layout()
        for layer in ("Unit FA-18E","Unit FA-18F","Unit F-16C_50","Unit EA-18G Test","UI"):
            self.load(layer)
            self.lua.execute("assert(#k==#keys and #a==#axes and k[1]==keys[1] and a[1]==axes[1])")
        self.lua.execute("keys[1].growler_hsd_rev=nil; axes[1].growler_hsd_rev=nil")
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1]==keys[1] and a[1]==axes[1])")

    def test_malformed_and_duplicate_rows_fail_open(self):
        self.vpc_layout()
        self.lua.execute("keys[6].up=7; axes[4]=axes[2]")
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1]==keys[1] and a[1]==axes[1])")
        self.lua.execute("keys[6].up=3023; keys[2].combos=1; axes[4]=nil; axes[2].action=1")
        self.load()
        self.lua.execute("assert(#k==#keys and #a==#axes and k[1]==keys[1] and a[1]==axes[1])")

    def test_verified_r6_loader_removal_rejects_modified_helper(self):
        from unittest.mock import patch as override
        current = patch.patch_loader(LOADER_FIXTURE)
        helper = current[current.index(b"-- GrowlerMFD"):current.index(b"local function addKeyCommands(")]
        old_helper = helper.replace(b"input r8.", b"input r6.")
        old_loader = current.replace(helper, old_helper)
        with override.object(patch, "R6_HELPER", hashlib.sha256(old_helper.strip()).hexdigest()):
            self.assertEqual(patch.patch_loader(LOADER_FIXTURE, old_loader=old_loader, legacy=6), old_loader)
            changed = old_loader.replace(b"local function growler", b"local function other")
            with self.assertRaisesRegex(ValueError, "Unrecognized revision 6"):
                patch.patch_loader(LOADER_FIXTURE, old_loader=changed, legacy=6)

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
            data[patch.CHECK] = b"-- original checklist\n"
            data[patch.SA] = b'local TDC_Root = "TDC_Root"\n'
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
            digests = {k: hashlib.sha256(v).hexdigest() for k,v in data.items()}
            del digests[patch.CHECK]
            with override.object(patch, 'SA_HASH', digests.pop(patch.SA)), override.dict(patch.HASHES, digests):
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
                for kind in ("joystick", "keyboard"):
                    lua = LuaRuntime()
                    lua.execute(PROFILE)
                    lua.execute("""
                        res={keyCommands={{cockpit_device_id=13,down=3007},{cockpit_device_id=35,down=3007}},
                             axisCommands={{cockpit_device_id=13,action=3044}}}
                    """)
                    profile = lua.execute((root / f"Input/EA-18G/{kind}/default.lua").read_bytes())
                    self.assertEqual(len(profile.keyCommands), 2)
                    self.assertEqual(len(profile.axisCommands), 1)
                    self.assertEqual(profile.keyCommands[1].growler_hsd_rev, 8)
                    self.assertEqual(profile.keyCommands[1].down, 3007)
                    self.assertIsNone(profile.keyCommands[2].growler_hsd_rev)
                    self.assertEqual(profile.axisCommands[1].growler_hsd_rev, 8)
                    self.assertEqual(profile.axisCommands[1].action, 3044)
                for name in (patch.MENU, patch.CHECK):
                    self.assertEqual((root / name).read_bytes(), data[name])
                page = root / patch.SA
                content = page.read_bytes()
                self.assertTrue(content.startswith(data[patch.SA]))
                self.assertIn(b"GRW_HSD_ROOT", content)
                LuaRuntime().compile(content)
                page.write_bytes(content + b"-- local edit")
                with self.assertRaisesRegex(ValueError, "Changed since install"):
                    patch.apply(root, 'remove')
                page.write_bytes(content)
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
