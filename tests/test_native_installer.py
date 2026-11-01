"""Test client installation in disposable profiles, preserving real user config."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.name=='nt','Windows installer')
class NativeInstallerTests(unittest.TestCase):
    def test_bundled_export_install_is_idempotent_and_preserves_existing_exporters(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            folder=Path(temporary)
            profile=folder/'Saved Games'/'Test Client'
            scripts=profile/'Scripts'
            scripts.mkdir(parents=True)
            existing=b"-- user exporters\r\ndofile('SRS.lua')\r\ndofile('DCSDTC.lua')\r\n"
            (scripts/'Export.lua').write_bytes(existing)
            config=folder/'relay-config'
            wrapper=folder/'install.ps1'
            wrapper.write_text('''param($Installer,$Profile,$RelayConfig)
function global:Get-Process { param($Name,$ErrorAction) }
& $Installer -DcsProfile $Profile -RelayConfigFolder $RelayConfig
exit $LASTEXITCODE
''')
            def install():
                result=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(wrapper),
                    '-Installer',str(root/'scripts/install-native-panel.ps1'),'-Profile',str(profile),
                    '-RelayConfig',str(config)],capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            install()
            after=(scripts/'Export.lua').read_bytes()
            self.assertTrue(after.startswith(existing))
            self.assertEqual(after.count(b'-- BEGIN GROWLER WAYPOINT EXPORT'),1)
            panel=scripts/'GrowlerNativePanel'
            for name in ('Growler_MapBackground.lua','Growler_JetExport.lua','Growler_JetUpload.lua','vendor/dcs-dtc/HornetWaypointHelpers.lua',
                         'vendor/dcs-dtc/NOTICE.md','vendor/dcs-dtc/LICENSE'):
                self.assertTrue((panel/name).is_file(),name)
            key=(panel/'local.key').read_text()
            self.assertEqual(json.loads((config/'native-panel.local.json').read_text(encoding='utf-8-sig'))['token'],key)
            backups=list((scripts/'GrowlerVRBackups').glob('*.Export.lua'))
            self.assertEqual(len(backups),1)
            self.assertEqual(backups[0].read_bytes(),existing)
            install()
            self.assertEqual((scripts/'Export.lua').read_bytes(),after)
            self.assertEqual((panel/'local.key').read_text(),key)
