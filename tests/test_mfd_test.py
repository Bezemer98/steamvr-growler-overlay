import hashlib
from pathlib import Path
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
                device.write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    patch.apply(root, 'remove')
                device.write_bytes(installed)
                patch.apply(root, 'remove')
                self.assertFalse(device.exists())
                for name, raw in data.items():
                    self.assertEqual((root / name).read_bytes(), raw)
