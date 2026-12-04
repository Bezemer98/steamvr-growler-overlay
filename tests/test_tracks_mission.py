import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from lupa.lua51 import LuaRuntime


spec = importlib.util.spec_from_file_location('tracks_mission', Path('scripts/build-tracks-mission.py'))
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class TracksMissionTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.folder.cleanup)
        self.template = Path(self.folder.name) / 'template.miz'
        self.output = Path(self.folder.name) / 'tracks.miz'
        flight = dict(name='Growler', units={1: dict(name='[EA-18G]1-1', skill='Client', type='EA-18G',
            unitId=34, heading=-1.2, psi=1.2, payload=dict(pylons={1: dict(CLSID='pod')}))},
            route=dict(points={1: dict(x=1000,y=2000,alt=7600,speed=220,ETA=0,
                task=dict(id='ComboTask',params=dict(tasks={}))),2: dict(x=3000,y=4000)}))
        self.mission = dict(theatre='MarianaIslands', sortie='title', descriptionText='brief',
            coalition=dict(blue=dict(country={1: dict(plane=dict(group={1: flight}))}),
                           red=dict(country={1: dict(vehicle=dict(group={1: dict(name='SA10')}))})),
            requiredModules={'CJS Super Hornets':'CJS Super Hornets'})
        with ZipFile(self.template,'w') as archive:
            archive.writestr('mission','mission = '+builder.as_lua(self.mission))
            archive.writestr('l10n/DEFAULT/dictionary','dictionary = {title="old",brief="old"}')
            archive.writestr('l10n/DEFAULT/Growler_AEA_Script.lua','old adapter')
            archive.writestr('l10n/DEFAULT/mapResource','original resource mapping')
            archive.writestr('warehouses',b'original warehouses')

    def test_build_preserves_template_payload_and_resources_and_embeds_current_adapter(self):
        original = self.template.read_bytes()
        clients = builder.build(self.template,self.output)
        self.assertEqual(clients,['[EA-18G]1-1 (EA-18G)'])
        self.assertEqual(self.template.read_bytes(),original)
        with ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read('l10n/DEFAULT/Growler_AEA_Script.lua'),
                             Path('dcs/Growler_AEA_Script.lua').read_bytes())
            self.assertEqual(archive.read('warehouses'),b'original warehouses')
            lua = LuaRuntime()
            lua.execute(archive.read('mission').decode())
            generated = builder.read_table(lua.globals().mission)
            unit = generated['coalition']['blue']['country'][1]['plane']['group'][1]['units'][1]
            expected = copy.deepcopy(self.mission['coalition']['blue']['country'][1]['plane']['group'][1]['units'][1])
            expected.update(heading=0,psi=0)
            self.assertEqual(unit,expected)
            points = generated['coalition']['blue']['country'][1]['plane']['group'][1]['route']['points']
            self.assertEqual(points[2]['x']-points[1]['x'],35000)
            self.assertEqual(points[2]['y'],points[1]['y'])
            self.assertEqual(generated['coalition']['red'],self.mission['coalition']['red'])

    def test_builder_requires_new_output_and_eligible_slots(self):
        with self.assertRaises(ValueError):
            builder.build(self.template,self.template)
        builder.build(self.template,self.output)
        with self.assertRaises(FileExistsError):
            builder.build(self.template,self.output)
        self.mission['coalition']['blue']['country'][1]['plane']['group'] = {}
        with self.assertRaises(ValueError):
            builder.configure(self.mission)


if __name__ == '__main__':
    unittest.main()
