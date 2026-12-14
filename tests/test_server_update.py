"""Exercise the updater against disposable profiles and real .miz ZIP files."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from zipfile import ZipFile


@unittest.skipUnless(os.name == 'nt', 'Windows PowerShell updater')
class ServerUpdateTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(__file__).resolve().parents[1]
        self.temp=tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.profile=self.folder/'Saved Games'/'Test Server'
        hooks=self.profile/'Scripts'/'Hooks'
        hooks.mkdir(parents=True)
        (hooks/'Growler_AEA_Hook.lua').write_text('old hook')
        (hooks/'SRS.lua').write_text('unrelated hook')
        self.wrapper=self.folder/'invoke.ps1'
        # Isolated fake profiles do not use the live DCS processes on this PC.
        self.wrapper.write_text('''param($Updater,$Profile,$Mission,$Transport)
function global:Get-Process { param($Name,$ErrorAction) }
function global:Get-ScheduledTask { param($TaskPath,$TaskName,$ErrorAction) }
$mode = @{}
if ($Transport) { $mode.Transport = $Transport }
& $Updater -DcsProfile $Profile -Mission $Mission -SkipPull -NoPrompt @mode
exit $LASTEXITCODE
''')

    def run_update(self, mission='', transport=''):
        return subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass',
            '-File',str(self.wrapper),'-Updater',str(self.root/'scripts/update-dcs-server.ps1'),
            '-Profile',str(self.profile),'-Mission',str(mission),'-Transport',transport],capture_output=True,text=True,timeout=30)

    def test_session_update_requires_no_runtime_or_tls_keys(self):
        result = self.run_update(transport='dcs-session')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('No Growler bridge task is required', result.stdout)
        self.assertEqual((self.profile/'Scripts/Hooks/Growler_EW.transport').read_text(), 'dcs-session')
        self.assertEqual((self.profile/'Scripts/Hooks/SRS.lua').read_text(), 'unrelated hook')

    def test_server_autoinstall_detects_profile_and_updates_only_startup_mission(self):
        startup = self.folder / 'Startup Growler.miz'
        other = self.folder / 'Other mission.miz'
        with ZipFile(startup, 'w') as archive:
            archive.writestr('l10n/DEFAULT/Growler_AEA_Script.lua',
                             (self.root/'Growler_AEA_Script_v2_0_jam_rework.lua').read_bytes())
        other.write_bytes(b'untouched')
        config = self.profile / 'Config'
        config.mkdir()
        escape = lambda path: str(path).replace(chr(92), chr(92) * 2)
        (config / 'serverSettings.lua').write_text(
            f'cfg = {{\n  ["listStartIndex"] = 10,\n  ["missionList"] =\n  {{\n'
            f'    [1] = "{escape(other)}",\n    [10] = "{escape(startup)}",\n  }},\n}}\n')
        self.wrapper.write_text("""
param($Installer)
function global:Get-Process {}
function global:Get-ScheduledTask {}
function global:Get-ItemProperty {}
& $Installer
""")
        result = subprocess.run(
            ['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(self.wrapper),
             '-Installer',str(self.root/'scripts/autoinstall-server.ps1')],
            env=dict(os.environ, USERPROFILE=str(self.folder)), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('EW transport: dcs-session', result.stdout)
        self.assertEqual(other.read_bytes(), b'untouched')
        with ZipFile(startup) as archive:
            self.assertEqual(archive.read('l10n/DEFAULT/Growler_AEA_Script.lua'),
                             (self.root/'dcs/Growler_AEA_Script.lua').read_bytes())

    def test_hook_backup_and_manual_mission_instruction(self):
        result=self.run_update()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('MISSION ACTION REQUIRED',result.stdout)
        self.assertIn('Installed mission adapter source: v1.22',result.stdout)
        self.assertEqual((self.profile/'Scripts/Hooks/Growler_AEA_Hook.lua').read_bytes(),
                         (self.root/'dcs/Growler_AEA_Hook.lua').read_bytes())
        backups=list((self.profile/'Scripts/GrowlerBackups').glob('*/Growler_AEA_Hook.lua'))
        self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].read_text(),'old hook')
        self.assertEqual((self.profile/'Scripts/Hooks/SRS.lua').read_text(),'unrelated hook')

    def test_updates_embedded_script_preserving_other_entries_and_backup(self):
        mission=self.folder/'Test mission.miz'
        with ZipFile(mission,'w') as archive:
            archive.writestr('l10n/DEFAULT/Growler_AEA_Script.lua',
                            (self.root/'Growler_AEA_Script_v2_0_jam_rework.lua').read_bytes())
            archive.writestr('mission',b'unchanged mission triggers')
            archive.writestr('l10n/DEFAULT/other.lua',b'-- unrelated')
        before=mission.read_bytes()
        result=self.run_update(mission)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        with ZipFile(mission) as archive:
            self.assertEqual(archive.read('l10n/DEFAULT/Growler_AEA_Script.lua'),
                             (self.root/'dcs/Growler_AEA_Script.lua').read_bytes())
            self.assertEqual(archive.read('mission'),b'unchanged mission triggers')
            self.assertEqual(archive.read('l10n/DEFAULT/other.lua'),b'-- unrelated')
        backups=list(self.folder.glob('Test mission.miz.*.bak'))
        self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].read_bytes(),before)

    def test_unrecognized_mission_aborts_without_installing_hook(self):
        mission=self.folder/'Unknown.miz'
        with ZipFile(mission,'w') as archive:
            archive.writestr('l10n/DEFAULT/unknown.lua','-- unrelated')
        before=mission.read_bytes()
        result=self.run_update(mission)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('found 0',result.stderr)
        self.assertEqual(mission.read_bytes(),before)
        self.assertEqual((self.profile/'Scripts/Hooks/Growler_AEA_Hook.lua').read_text(),'old hook')

    def test_solo_helper_is_refreshed_without_changing_configuration_or_mission(self):
        mission=self.folder/'Solo.miz'
        prefix=b'GROWLER_ESM_TEST = {version=1,ownerName="Custom pilot",unitName="Custom AI"}\n'
        old=prefix+b'-- Opt-in, mission-only one-client test.\n-- previous helper'
        with ZipFile(mission,'w') as archive:
            archive.writestr('mission',b'preserve custom mission')
            archive.writestr('l10n/DEFAULT/Growler_AEA_Script.lua',(self.root/'dcs/Growler_AEA_Script.lua').read_bytes())
            archive.writestr('l10n/DEFAULT/Growler_ESM_Test.lua',old)
        result=self.run_update(mission)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        with ZipFile(mission) as archive:
            self.assertEqual(archive.read('mission'),b'preserve custom mission')
            self.assertEqual(archive.read('l10n/DEFAULT/Growler_ESM_Test.lua'),prefix+(self.root/'dcs/Growler_ESM_Test.lua').read_bytes())

    def test_integrated_script_can_be_updated_again_after_gameplay_changes(self):
        mission=self.folder/'Already updated.miz'
        current=(self.root/'dcs/Growler_AEA_Script.lua').read_bytes()
        previous=current.replace(b'local VR_MISSION_VERSION = "1.22"',
                                 b'local VR_MISSION_VERSION = "1.0"')
        with ZipFile(mission,'w') as archive:
            archive.writestr('l10n/DEFAULT/Growler_AEA_Script.lua',previous)
            archive.writestr('mission',b'preserve mission')
        for _ in range(2):
            result=self.run_update(mission)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            with ZipFile(mission) as archive:
                self.assertEqual(archive.read('l10n/DEFAULT/Growler_AEA_Script.lua'),current)
                self.assertEqual(archive.read('mission'),b'preserve mission')

    def test_matching_filename_without_growler_code_is_not_replaced(self):
        mission=self.folder/'Unrelated.miz'
        with ZipFile(mission,'w') as archive:
            archive.writestr('l10n/DEFAULT/Growler_AEA_Script.lua',b'-- unrelated script')
        before=mission.read_bytes()
        result=self.run_update(mission)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(mission.read_bytes(),before)

    def test_running_dcs_blocks_unattended_installation(self):
        self.wrapper.write_text(self.wrapper.read_text().replace(
            'param($Name,$ErrorAction) }',
            'param($Name,$ErrorAction) [pscustomobject]@{ Id=123 } }'))
        result=self.run_update()
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Close DCS/DCS Server',result.stderr)
        self.assertEqual((self.profile/'Scripts/Hooks/Growler_AEA_Hook.lua').read_text(),'old hook')
