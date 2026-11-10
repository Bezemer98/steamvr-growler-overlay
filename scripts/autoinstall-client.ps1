param([string]$DcsExecutable, [string]$DcsProfile)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'growler-task.ps1')
. (Join-Path $PSScriptRoot 'client-python.ps1')
$connection = Join-Path $root 'config\connection.session.json'
if (-not (Test-Path -LiteralPath $connection -PathType Leaf)) { throw 'The DCS session connection profile is missing.' }

if ($DcsExecutable -or $DcsProfile) {
    if (-not $DcsExecutable -or -not $DcsProfile -or
        (Split-Path -Leaf $DcsExecutable) -ine 'DCS.exe' -or
        -not (Test-Path -LiteralPath $DcsExecutable -PathType Leaf) -or
        -not (Test-Path -LiteralPath $DcsProfile -PathType Container)) {
        throw 'Supply both the DCS.exe file and the active Saved Games profile folder.'
    }
    $exe = (Resolve-Path -LiteralPath $DcsExecutable).ProviderPath
    $profilePath = (Resolve-Path -LiteralPath $DcsProfile).ProviderPath
} else {
    $savedGames = Get-GrowlerSavedGames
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
}
if (Get-Process -Name DCS -ErrorAction SilentlyContinue) { throw 'Close DCS and rerun autoinstall.bat.' }
Write-Host "DCS executable: $exe"
Write-Host "Saved Games profile: $profilePath"

& (Join-Path $PSScriptRoot 'uninstall-native-panel.ps1') -ForReinstall
$python = Initialize-GrowlerClientPython (Join-Path $root 'requirements.txt')

Push-Location -LiteralPath $root
try {
    & $python -m overlay.hotas_setup $connection
    if ($LASTEXITCODE -ne 0) { throw 'Could not open the controller binding dialog.' }
} finally { Pop-Location }

& (Join-Path $PSScriptRoot 'install-native-panel.ps1') -DcsExecutable $exe -DcsProfile $profilePath -Python $python -Connection $connection
