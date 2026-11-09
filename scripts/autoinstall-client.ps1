$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$connection = Join-Path $root 'config\connection.session.json'
if (-not (Test-Path -LiteralPath $connection -PathType Leaf)) { throw 'The DCS session connection profile is missing.' }

function Select-GrowlerCandidate([string[]]$Items, [string]$Label) {
    if ($Items.Count -eq 0) { throw "No $Label found. Launch DCS once, or use install.bat native with explicit paths." }
    if ($Items.Count -eq 1) { return $Items[0] }
    Write-Host "Select the $Label you normally use."
    for ($i = 0; $i -lt $Items.Count; $i++) { Write-Host "[$($i + 1)] $($Items[$i])" }
    $choice = 0
    if (-not [int]::TryParse((Read-Host 'Number'), [ref]$choice) -or $choice -lt 1 -or $choice -gt $Items.Count) {
        throw 'Invalid selection. Rerun the installer to select a path.'
    }
    return $Items[$choice - 1]
}

$savedGames = Join-Path $env:USERPROFILE 'Saved Games'
$folderSettings = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders' -ErrorAction SilentlyContinue
$redirected = $folderSettings.'{4C5C32FF-BB9D-43B0-BF7D-1D2E2B764E7A}'
if ($redirected) { $savedGames = [Environment]::ExpandEnvironmentVariables($redirected) }
$profiles = @(Get-ChildItem -LiteralPath $savedGames -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -notlike 'DCS*server*' -and ($_.Name -like 'DCS*' -or
        (Test-Path -LiteralPath (Join-Path $_.FullName 'Logs\dcs.log'))) })

# The DCS log records the actual executable even on a custom drive or Steam library.
$logged = @{}
foreach ($profile in $profiles) {
    $log = Join-Path $profile.FullName 'Logs\dcs.log'
    if (-not (Test-Path -LiteralPath $log -PathType Leaf)) { continue }
    foreach ($line in (Get-Content -LiteralPath $log -TotalCount 100)) {
        if ($line -match 'Command line:\s*"?([^"]*?[/\\]DCS\.exe)(?:"|\s|$)' -and
            (Test-Path -LiteralPath $Matches[1] -PathType Leaf)) {
            $logged[$profile.FullName] = (Resolve-Path -LiteralPath $Matches[1]).ProviderPath
            break
        }
    }
}

$candidates = @($logged.Values)
$registered = @(Get-ItemProperty -Path 'HKCU:\Software\Eagle Dynamics\*',
    'HKLM:\SOFTWARE\Eagle Dynamics\*','HKLM:\SOFTWARE\WOW6432Node\Eagle Dynamics\*',
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 223750' -ErrorAction SilentlyContinue)
$roots = @($registered | ForEach-Object { $_.Path; $_.InstallPath; $_.InstallLocation })
foreach ($drive in (Get-PSDrive -PSProvider FileSystem)) {
    foreach ($parent in @($drive.Root, (Join-Path $drive.Root 'Eagle Dynamics'),
        (Join-Path $drive.Root 'Program Files\Eagle Dynamics'), (Join-Path $drive.Root 'Program Files (x86)\Eagle Dynamics'),
        (Join-Path $drive.Root 'Program Files (x86)\Steam\steamapps\common'),
        (Join-Path $drive.Root 'SteamLibrary\steamapps\common'))) {
        $roots += @(Get-ChildItem -LiteralPath $parent -Directory -Filter 'DCS World*' -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty FullName)
    }
}
foreach ($path in ($roots | Where-Object { $_ } | Sort-Object -Unique)) {
    foreach ($relative in @('bin\DCS.exe','bin-mt\DCS.exe')) {
        $candidate = Join-Path $path $relative
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            $candidates += (Resolve-Path -LiteralPath $candidate).ProviderPath
            break
        }
    }
}
$exe = Select-GrowlerCandidate @($candidates | Sort-Object -Unique) 'DCS executable'
$matching = @($logged.Keys | Where-Object { $logged[$_] -ieq $exe })
if (-not $matching.Count) { $matching = @($profiles | Select-Object -ExpandProperty FullName) }
$profilePath = Select-GrowlerCandidate @($matching | Sort-Object) 'Saved Games profile'
if (Get-Process -Name DCS -ErrorAction SilentlyContinue) { throw 'Close DCS and rerun autoinstall.bat.' }
Write-Host "DCS executable: $exe"
Write-Host "Saved Games profile: $profilePath"

if (-not $env:LOCALAPPDATA) { throw 'Run this installer as your usual DCS Windows user.' }
$runtime = Join-Path $env:LOCALAPPDATA 'Growler\native-venv'
$python = Join-Path $runtime 'Scripts\python.exe'
$existingPython = Join-Path $env:LOCALAPPDATA 'Growler\native-venv312\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $existingPython)) { $python = $existingPython }
$uv = Get-Command uv.exe -ErrorAction SilentlyContinue
if (-not (Test-Path -LiteralPath $python)) {
    if ($uv) {
        & $uv.Source venv --python 3.12 $runtime
    } elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
        & py.exe -3 -m venv $runtime
    } elseif (Get-Command python.exe -ErrorAction SilentlyContinue) {
        & python.exe -c 'import sys; sys.exit(not (sys.platform == "win32" and sys.version_info >= (3, 11) and sys.maxsize > 2**32))'
        if ($LASTEXITCODE -ne 0) { throw 'Install 64-bit Windows Python 3.11 or newer, or add uv to PATH.' }
        & python.exe -m venv $runtime
    } else {
        throw 'Install 64-bit Windows Python 3.11 or newer, or add uv to PATH.'
    }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the native relay environment.' }
}
$requirements = Join-Path $root 'requirements.txt'
if ($uv) { & $uv.Source pip install --python $python -r $requirements }
else { & $python -m pip install -r $requirements }
if ($LASTEXITCODE -ne 0) { throw 'Could not install the native relay dependencies.' }

& (Join-Path $PSScriptRoot 'install-native-panel.ps1') -DcsExecutable $exe -DcsProfile $profilePath -Python $python -Connection $connection
