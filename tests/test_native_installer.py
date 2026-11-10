"""Test client installation in disposable profiles, preserving real user config."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(os.name=='nt','Windows installer')
class NativeInstallerTests(unittest.TestCase):
    def test_python_bootstrap_rejects_bad_download_and_installs_verified_copy(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            wrapper = folder / "bootstrap-test.ps1"
            wrapper.write_text(r"""
param($Helper)
$ErrorActionPreference = 'Stop'
. $Helper
$script:hash = 'bad'
$script:started = 0
function Invoke-WebRequest {
    param([switch]$UseBasicParsing, $Uri, $OutFile, $TimeoutSec)
    if ($Uri -notlike 'https://www.python.org/ftp/python/*-amd64.exe') { throw 'Wrong installer source' }
    $script:download = $OutFile
    [IO.File]::WriteAllText($OutFile, 'test fixture')
}
function Get-FileHash { param($LiteralPath, $Algorithm) [pscustomobject]@{Hash=$script:hash} }
function Test-GrowlerPython { param($Executable) Test-Path -LiteralPath $Executable -PathType Leaf }
function Start-Process {
    param($FilePath, $ArgumentList, [switch]$Wait, [switch]$PassThru, $WindowStyle)
    foreach ($option in @('InstallAllUsers=0','PrependPath=0','AppendPath=0','Include_launcher=0','/quiet')) {
        if ($option -notin $ArgumentList) { throw "Missing installer option: $option" }
    }
    $script:started++
    New-Item -ItemType Directory -Path $target -Force | Out-Null
    New-Item -ItemType File -Path (Join-Path $target 'python.exe') | Out-Null
    [pscustomobject]@{ExitCode=0}
}
$runtime = Join-Path $PSScriptRoot 'Growler'
$target = Join-Path $runtime 'python314'
try {
    Install-GrowlerPython $runtime
    throw 'Expected hash rejection'
} catch {
    if ($_.Exception.Message -notlike '*SHA-256 check*') { throw }
}
if ($script:started -ne 0 -or (Test-Path -LiteralPath $script:download)) {
    throw 'Invalid download was not safely rejected'
}
$script:hash = '92480239264744fe0386a1bd8275786fefa126e3129e56a68e22b52c73329965'
$expected = Join-Path $target 'python.exe'
if ((Install-GrowlerPython $runtime) -ne $expected -or $script:started -ne 1 -or
    (Test-Path -LiteralPath $script:download)) { throw 'Verified installer did not complete' }
if ((Install-GrowlerPython $runtime) -ne $expected -or $script:started -ne 1) {
    throw 'Existing runtime was not reused'
}
""")
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper),
                 "-Helper", str(root / "scripts/client-python.ps1")],
                capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_autoinstall_finds_custom_executable_from_openbeta_profile_log(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            scripts = folder / "scripts"
            scripts.mkdir()
            shutil.copyfile(root / "scripts/autoinstall-client.ps1", scripts / "autoinstall-client.ps1")
            shutil.copyfile(root / "scripts/growler-task.ps1", scripts / "growler-task.ps1")
            shutil.copyfile(root / "scripts/client-python.ps1", scripts / "client-python.ps1")
            profile = folder / "Saved Games/DCS.openbeta"
            (profile / "Logs").mkdir(parents=True)
            exe = folder / "Custom Game/bin/DCS.exe"
            exe.parent.mkdir(parents=True)
            exe.touch()
            (profile / "Logs/dcs.log").write_text(f'INFO APP (Main): Command line: "{exe}"\n')
            (folder / "config").mkdir()
            (folder / "config/connection.session.json").touch()
            runtime = folder / "app/Growler/native-venv"
            subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(runtime)], check=True)
            fake_pip = folder / "modules/pip"
            fake_pip.mkdir(parents=True)
            (fake_pip / "__init__.py").touch()
            (fake_pip / "__main__.py").write_text('import sys; assert sys.argv[1:3] == ["install", "-r"]')
            fake_overlay = folder / "overlay"
            fake_overlay.mkdir()
            (fake_overlay / "__init__.py").touch()
            (fake_overlay / "hotas_setup.py").write_text(
                'import sys; from pathlib import Path; '
                'assert Path(sys.argv[1]).name == "connection.session.json"; print("Opened controller setup")')
            (scripts / "install-native-panel.ps1").write_text("""
param($DcsExecutable, $DcsProfile, $Python, $Connection)
if ($DcsExecutable -ine $env:EXPECTED_DCS -or $DcsProfile -ine $env:EXPECTED_PROFILE -or
    $Python -ine $env:EXPECTED_PYTHON -or (Split-Path -Leaf $Connection) -ne 'connection.session.json') {
    throw 'Unexpected autoinstall selection'
}
Write-Output 'Selected expected DCS installation'
""")
            wrapper = folder / "invoke.ps1"
            wrapper.write_text("""
function global:Get-ItemProperty {}
function global:Get-PSDrive {}
function global:Get-Process {}
function global:Get-Command {}
& (Join-Path $PSScriptRoot 'scripts/autoinstall-client.ps1')
""")
            env = dict(os.environ, USERPROFILE=str(folder), LOCALAPPDATA=str(folder / "app"),
                       PYTHONPATH=str(fake_pip.parent), EXPECTED_DCS=str(exe), EXPECTED_PROFILE=str(profile),
                       EXPECTED_PYTHON=str(runtime / "Scripts/python.exe"))
            result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)],
                                    capture_output=True, text=True, timeout=30, env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Selected expected DCS installation", result.stdout)
            self.assertIn("Opened controller setup", result.stdout)

    def test_automation_repair_and_uninstall_preserve_credentials(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            folder = Path(temporary)
            scripts = folder / "scripts"
            scripts.mkdir()
            for name in ("install-network-automation.ps1", "growler-task.ps1"):
                shutil.copyfile(root / "scripts" / name, scripts / name)
            with (scripts / "growler-task.ps1").open("a") as file:
                file.write("\nfunction Suspend-GrowlerTask($Task, $ConfigPath) { $global:paused++ }\n")
            profile = folder / "DCS.release_server"
            (profile / "Scripts/Hooks").mkdir(parents=True)
            (profile / "Scripts/Hooks/Growler_AEA_Hook.lua").write_text("GrowlerEWRequestV1")
            client_panel = folder / "DCS/Scripts/GrowlerNativePanel"
            client_panel.mkdir(parents=True)
            config = folder / "config"
            config.mkdir()
            (config / "connection.session.json").write_text('{"transport":"dcs-session"}')
            (config / "native-panel.local.json").touch()
            for name in ("DCS.exe", "DCS_server.exe", "python.exe", "pythonw.exe", "server.crt", "server.key"):
                (folder / name).write_text("test file")
            wrapper = folder / "task-test.ps1"
            wrapper.write_text(r"""
$ErrorActionPreference = 'Stop'
$global:registered = $null
$global:paused = 0
$global:started = 0
function global:Get-ScheduledTask { param($TaskPath,$TaskName,$ErrorAction) $global:registered }
function global:Get-Process { param($Name,$ErrorAction) }
function global:New-ScheduledTaskTrigger {
    param([switch]$AtStartup,[switch]$AtLogOn,$User)
    if ($AtLogOn -and $User -ceq [Security.Principal.WindowsIdentity]::GetCurrent().Name) { return }
    if (-not $AtStartup) { throw 'Expected a boot trigger or a named user logon trigger' }
}
function global:New-ScheduledTaskPrincipal {
    param($UserId,$LogonType,$RunLevel)
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if ($RunLevel -eq 'Limited' -and (
        ($LogonType -eq 'S4U' -and $UserId -ceq $identity.User.Value) -or
        ($LogonType -eq 'Interactive' -and $UserId -ceq $identity.Name)
    )) { return }
    throw 'Unexpected task principal'
}
function global:New-ScheduledTaskAction {
    param($Execute,$Argument,$WorkingDirectory)
    [pscustomobject]@{ Arguments=$Argument; Execute=$Execute; WorkingDirectory=$WorkingDirectory }
}
function global:New-ScheduledTaskSettingsSet {
    param($MultipleInstances,$ExecutionTimeLimit,$RestartCount,$RestartInterval,[switch]$StartWhenAvailable,
          [switch]$AllowStartIfOnBatteries,[switch]$DontStopIfGoingOnBatteries)
    if ($MultipleInstances -ne 'IgnoreNew' -or $ExecutionTimeLimit -ne [TimeSpan]::Zero) { throw 'Invalid task settings' }
}
function global:Register-ScheduledTask {
    param($TaskPath,$TaskName,$Action,$Trigger,$Principal,$Settings,$Description,[switch]$Force)
    $global:registered = [pscustomobject]@{ TaskName=$TaskName; Actions=@($Action) }
}
function global:Start-ScheduledTask { param($TaskPath,$TaskName) $global:started++ }
function global:Unregister-ScheduledTask { param($InputObject,$Confirm) $global:registered = $null }
$installer = Join-Path $PSScriptRoot 'scripts/install-network-automation.ps1'
$serverConfig = Join-Path $PSScriptRoot 'config/growler-server.local.json'
$serverConfig = (Resolve-Path -LiteralPath (Split-Path -Parent $serverConfig)).ProviderPath + '\growler-server.local.json'
$serverProfile = Join-Path $PSScriptRoot 'DCS.release_server'
@{
    dcs_profile=$serverProfile
    owner=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
} | ConvertTo-Json | Set-Content -LiteralPath $serverConfig
$global:registered = [pscustomobject]@{
    TaskName='Growler-DCS-Server'
    Actions=@([pscustomobject]@{Arguments=('-m overlay.supervisor "' + $serverConfig + '"')})
}
& $installer -Role Server -DcsProfile $serverProfile -Transport dcs-session
if ($global:registered -or $global:paused -ne 1 -or $global:started -ne 0) {
    throw 'Server migration did not remove the old owned task'
}
$client = @{
    DcsExecutable=(Join-Path $PSScriptRoot 'DCS.exe')
    DcsProfile=(Join-Path $PSScriptRoot 'DCS')
    Python=(Join-Path $PSScriptRoot 'python.exe')
    Connection=(Join-Path $PSScriptRoot 'config/connection.session.json')
}
& $installer -Role Client @client
if ($global:registered.TaskName -ne 'Growler-DCS-Client' -or $global:started -ne 1) {
    throw 'Client task was not registered and started'
}
""")
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((folder / "server.key").read_text(), "test file")
            self.assertFalse((config / "growler-server.local.json").exists())
            self.assertEqual((client_panel / "transport").read_text(), "dcs-session")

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

            uninstall_scripts = folder / 'scripts'
            uninstall_scripts.mkdir()
            for name in ('growler-task.ps1', 'uninstall-native-panel.ps1'):
                shutil.copyfile(root / 'scripts' / name, uninstall_scripts / name)
            (folder / 'config').mkdir()
            (scripts / 'Hooks/SRS.lua').write_text('unrelated hook')
            (profile / 'options.lua').write_text('user options')
            (scripts / 'Hooks/Growler_EWSessionProbe.lua').touch()
            runtime = folder / 'app/Growler/native-venv312'
            runtime.mkdir(parents=True)
            (runtime / 'pyvenv.cfg').touch()
            wrapper.write_text(r"""
$ErrorActionPreference = 'Stop'
function global:Get-Process {}
function global:Get-ScheduledTask {}
@{
    role='client'
    owner=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    dcs_profile=$env:TEST_DCS_PROFILE
    connection=(Join-Path $PSScriptRoot 'relay-config/connection.session.json')
} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'config/growler-client.local.json')
& (Join-Path $PSScriptRoot 'scripts/uninstall-native-panel.ps1')
& (Join-Path $PSScriptRoot 'scripts/uninstall-native-panel.ps1') -DcsProfile $env:TEST_DCS_PROFILE
""")
            env = dict(os.environ, LOCALAPPDATA=str(folder / 'app'), TEST_DCS_PROFILE=str(profile))
            result = subprocess.run(
                ['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(wrapper)],
                capture_output=True,text=True,timeout=30,env=env)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual((scripts/'Export.lua').read_bytes(), existing)
            self.assertTrue((scripts/'Hooks/SRS.lua').is_file())
            self.assertTrue((profile/'options.lua').is_file())
            self.assertFalse((scripts/'Hooks/Growler_NativePanel.lua').exists())
            self.assertFalse((scripts/'Hooks/Growler_EWSessionProbe.lua').exists())
            self.assertFalse((config/'native-panel.local.json').exists())
            self.assertFalse(panel.exists())
            self.assertFalse(runtime.exists())
