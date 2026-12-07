"""Exercise the shared jamming library with the actual Lua 5.1 runtime."""
from pathlib import Path
import re
import unittest

from lupa.lua51 import LuaRuntime


class JammingProfilesTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.before = set(self.lua.globals().keys())
        self.profiles = self.lua.execute(
            Path('dcs/Growler_JammingProfiles.lua').read_text(encoding='utf-8'))

    def test_loads_without_dcs_or_global_side_effects(self):
        self.assertEqual(self.before, set(self.lua.globals().keys()))
        self.assertEqual(self.profiles['version'], 1)

    def test_sandbox_embedded_library_matches_authoring_source(self):
        source = Path('dcs/Growler_AEA_Script.lua').read_text(encoding='utf-8')
        embedded = source.split('local vrJamProfiles=(function()\n', 1)[1].split('\nend)()\n-- END JAMMING PROFILE LIBRARY', 1)[0]
        self.assertEqual(embedded.strip(), Path('dcs/Growler_JammingProfiles.lua').read_text(encoding='utf-8').strip())

    def test_pod_capacity_and_band_boundaries(self):
        expected = {
            'ALQ99_LOW': ({'VHF_UHF', 'L_S'}, 2, 1),
            'ALQ99_HIGH': ({'C', 'X', 'KU'}, 2, 1),
            'ALQ249_MID': ({'L_S', 'C', 'X'}, 2, 2),
        }
        for pod_id, (bands, barrage, deception) in expected.items():
            with self.subTest(pod=pod_id):
                pod = self.profiles['pods'][pod_id]
                self.assertEqual(set(pod['bands'].values()), bands)
                self.assertEqual(pod['barrage'], barrage)
                self.assertEqual(pod['deception'], deception)
                for band in self.profiles['bands'].values():
                    self.assertEqual(self.profiles.supports(pod_id, band), band in bands)
                self.assertFalse(self.profiles.supports(pod_id, 'UNKNOWN'))
                self.assertFalse(self.profiles.supports(pod_id, 'COMPOSITE'))
        self.assertFalse(self.profiles.supports('ALQ249_UNRECOGNIZED', 'X'))
        self.assertFalse(self.profiles.supports(None, 'X'))
        self.assertFalse(self.profiles.supports('ALQ249_MID', None))

    def test_sa10_units_remain_distinct_with_appropriate_coverage(self):
        lookup, supports = self.profiles.lookup, self.profiles.supports
        search = lookup('S-300PS 64H6E sr')
        low_altitude = lookup('S-300PS 40B6MD sr')
        tracker = lookup('S-300PS 40B6M tr')
        self.assertEqual(search['band'], 'L_S')
        self.assertEqual(low_altitude['band'], 'X')
        self.assertEqual(tracker['band'], 'X')
        self.assertNotEqual(search['typeName'], tracker['typeName'])
        self.assertNotEqual(low_altitude['typeName'], tracker['typeName'])
        for profile in (search, low_altitude, tracker):
            self.assertTrue(profile['effects'])
            self.assertEqual(profile['analysisSeconds'], 30)
            self.assertTrue(supports('ALQ249_MID', profile['band']))
        self.assertTrue(supports('ALQ99_LOW', search['band']))
        self.assertFalse(supports('ALQ99_LOW', tracker['band']))
        self.assertTrue(supports('ALQ99_HIGH', tracker['band']))
        self.assertFalse(supports('ALQ99_HIGH', search['band']))

    def test_all_current_alic_catalog_entries_are_assessed(self):
        # ALIC is an inventory seed, not proof that each entry emits radar.
        source = Path('dcs/Growler_AEA_Script.lua').read_text(encoding='utf-8')
        catalog = source.split('local vrHarmIds={', 1)[1].split('\n}', 1)[0]
        type_names = set(re.findall(r'\["([^"]+)"\]\s*=', catalog))
        self.assertGreater(len(type_names), 60)
        self.assertFalse(type_names - set(self.profiles['emitters'].keys()))
        known_bands = set(self.profiles['bands'].values())
        for type_name in type_names:
            with self.subTest(type=type_name):
                profile = self.profiles.lookup(type_name)
                self.assertIsInstance(profile['effects'], bool)
                self.assertTrue(profile['label'])
                self.assertTrue(profile['role'])
                self.assertGreaterEqual(profile['tier'], 0)
                self.assertLessEqual(profile['tier'], 3)
                self.assertGreater(profile['analysisSeconds'], 0)
                if profile['effects']:
                    self.assertIn(profile['band'], known_bands)
                    self.assertEqual(profile['scope'], 'UNIT')
                else:
                    self.assertTrue(profile['reason'])

    def test_aliases_are_exact_and_unknown_types_never_gain_effects(self):
        same = self.lua.eval('function(a,b) return rawequal(a,b) end')
        for alias, canonical in self.profiles['aliases'].items():
            self.assertTrue(same(self.profiles.lookup(alias), self.profiles.lookup(canonical)))
        for type_name in (None, '', 10, 'S-300PS 64H6E sr mod',
                          's-300ps 64h6e sr', 'Unknown Patriot radar'):
            with self.subTest(type=type_name):
                profile = self.profiles.lookup(type_name)
                self.assertFalse(profile['effects'])
                self.assertEqual(profile['band'], 'UNKNOWN')
                self.assertEqual(len(profile['bands']), 0)

    def test_ship_hulls_and_non_radar_alic_entries_cannot_be_jammed(self):
        naval = [profile for profile in self.profiles['emitters'].values()
                 if profile['role'] == 'NAVAL']
        self.assertGreater(len(naval), 20)
        for profile in naval:
            self.assertTrue(profile['composite'])
            self.assertEqual(profile['band'], 'COMPOSITE')
            self.assertFalse(profile['effects'])
            self.assertEqual(len(profile['bands']), 0)
        for type_name in ('Strela-10M3', 'rapier_fsa_launcher'):
            self.assertFalse(self.profiles.lookup(type_name)['effects'])

    def test_mid_band_pod_cannot_magically_cover_ewr_or_high_band_ranging(self):
        for type_name in ('1L13 EWR', '55G6 EWR', 'Vulcan', 'Gepard'):
            with self.subTest(type=type_name):
                profile = self.profiles.lookup(type_name)
                self.assertFalse(self.profiles.supports('ALQ249_MID', profile['band']))
        for type_name in ('Kub 1S91 str', 'Tor 9A331'):
            profile = self.profiles.lookup(type_name)
            self.assertTrue(profile['effects'])
            self.assertTrue(profile['composite'])
            self.assertEqual(profile['scope'], 'UNIT')


if __name__ == '__main__':
    unittest.main()
