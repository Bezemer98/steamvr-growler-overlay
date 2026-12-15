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
            params={LMDI_INDICATOR_INDEX=2}
            function get_aircraft_type() return model end
            function make_default_activity(dt) assert(dt==0.05) end
            function get_param_handle(k)
                return {get=function() return params[k] end,
                        set=function(_,v) params[k]=v end}
            end
            function get_cockpit_draw_argument_value(a) assert(a==55) return pb end
            function list_indication(id) assert(id==2) return screen end
        """)
        self.lua.execute((patch.SOURCE / 'device.lua').read_text())
        self.g.post_initialize()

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

    def test_binding_and_cleanup(self):
        g = self.g
        g.list_indication = None
        g.pb = 1
        g.update()
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 0)
        g.SetCommand(3001, 1)
        g.SetCommand(3001, 1)
        g.SetCommand(3001, 0)
        self.assertEqual(g.params.GRW_L_TEST_PAGE, 1)
        g.release()
        self.assertEqual(g.params.GRW_L_TEST_ENABLED, 0)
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
            """)
            self.lua.execute(page)
            self.assertEqual(bool(self.g.seen.GRW_TIME), name == 'MDI_left')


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
                if busy:
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn(b"Close DCS", run.stderr)
                else:
                    self.assertEqual(run.returncode, 0, run.stderr)

    def test_round_trip(self):
        from unittest.mock import patch as override
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = {n: b'-- fixture\nreturn res\n' if n.startswith('Input/') else b'-- fixture\n'
                    for n in patch.HASHES}
            for name, raw in data.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(raw)
            with self.assertRaises(ValueError):
                patch.apply(root, 'install')
            with override.dict(patch.HASHES, {k: hashlib.sha256(v).hexdigest() for k,v in data.items()}):
                patch.apply(root, 'install')
                device = root / patch.DEVICE
                installed = device.read_bytes()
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
