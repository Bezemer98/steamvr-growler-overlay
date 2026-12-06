param([string]$DcsProfile, [switch]$ForReinstall)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'growler-task.ps1')
if (Get-Process -Name DCS -ErrorAction SilentlyContinue) { throw 'Close DCS and rerun uninstall.bat.' }

$configPath = Get-GrowlerTaskConfig $root Client
$task = Get-OwnedGrowlerTask Client $configPath
$config = $null
if (Test-Path -LiteralPath $configPath -PathType Leaf) {
    $contents = Get-Content -LiteralPath $configPath -Raw
    try {
        $config = ConvertFrom-Json -InputObject $contents
    } catch {
        if (-not $ForReinstall) { throw }
    }
    if ($config.role -ne 'client' -or $config.owner -ne [Security.Principal.WindowsIdentity]::GetCurrent().User.Value -or
        $config.dcs_profile -isnot [string] -or $config.dcs_profile -notmatch '^[a-zA-Z]:[\\/]') {
        if (-not $ForReinstall) { throw 'The relay configuration does not identify a client profile owned by this Windows user.' }
        Write-Output 'Discarding a stale local relay record. Its profile paths will not be used.'
        $config = $null
    }
}
if ($config) {
    if ($DcsProfile -and [IO.Path]::GetFullPath($DcsProfile).TrimEnd('\') -ine $config.dcs_profile.TrimEnd('\')) {
        throw 'The selected profile differs from the managed relay profile. Uninstall the managed profile first.'
    }
    $DcsProfile = $config.dcs_profile
}
if (-not $DcsProfile -and -not $ForReinstall) {
    $profiles = @(Get-ChildItem -LiteralPath (Get-GrowlerSavedGames) -Directory -ErrorAction SilentlyContinue |
        Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName 'Scripts\GrowlerNativePanel')) -or
            (Test-Path -LiteralPath (Join-Path $_.FullName 'Scripts\Hooks\Growler_NativePanel.lua')) -or
            (Test-Path -LiteralPath (Join-Path $_.FullName 'Scripts\Hooks\Growler_EWSessionProbe.lua')) -or
            (Test-Path -LiteralPath (Join-Path $_.FullName 'Scripts\Hooks\Growler_VR_MouseGate.lua'))
        } | Select-Object -ExpandProperty FullName)
    if ($profiles.Count) { $DcsProfile = Select-GrowlerCandidate $profiles 'Saved Games profile to uninstall' }
}

# Check directory links before changing anything in the selected profile.
$panel = $null
if ($DcsProfile -and (Test-Path -LiteralPath $DcsProfile -PathType Container)) {
    $profile = (Resolve-Path -LiteralPath $DcsProfile).ProviderPath
    $scripts = Join-Path $profile 'Scripts'
    $hooks = Join-Path $scripts 'Hooks'
    $panel = Join-Path $scripts 'GrowlerNativePanel'
    foreach ($path in @($profile, $scripts, $hooks, $panel, (Join-Path $panel 'vendor'), (Join-Path $panel 'vendor\dcs-dtc'))) {
        $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Cannot uninstall through a directory link: $path"
        }
    }
}

if ($task) {
    Suspend-GrowlerTask $task $configPath
    Unregister-ScheduledTask -InputObject $task -Confirm:$false
}
if ($panel) {
    $keyFile = Join-Path $panel 'local.key'
    if ($config.connection -and (Test-Path -LiteralPath $keyFile -PathType Leaf)) {
        $relayKey = Join-Path (Split-Path -Parent $config.connection) 'native-panel.local.json'
        if (Test-Path -LiteralPath $relayKey -PathType Leaf) {
            $localToken = [IO.File]::ReadAllText($keyFile).Trim()
            $relayToken = (Get-Content -LiteralPath $relayKey -Raw | ConvertFrom-Json).token
            if ($localToken -cmatch '^[a-f0-9]{64}$' -and $relayToken -ceq $localToken) {
                Remove-Item -LiteralPath $relayKey
            }
        }
    }
    $export = Join-Path $scripts 'Export.lua'
    if (Test-Path -LiteralPath $export -PathType Leaf) {
        if ((Get-Item -LiteralPath $export -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Export.lua is a link. Remove the marked Growler export block manually.'
        }
        $bytes = [IO.File]::ReadAllBytes($export)
        # Latin-1 maps each byte directly so non-Growler UTF-8 or ANSI bytes survive.
        $encoding = [Text.Encoding]::GetEncoding(28591)
        if ($bytes.Length -ge 2) {
            if ($bytes[0] -eq 255 -and $bytes[1] -eq 254) { $encoding = [Text.Encoding]::Unicode }
            elseif ($bytes[0] -eq 254 -and $bytes[1] -eq 255) { $encoding = [Text.Encoding]::BigEndianUnicode }
        }
        $original = $encoding.GetString($bytes)
        $updated = [regex]::Replace($original,
            '(?ms)(?:\r?\n){0,2}^-- BEGIN GROWLER WAYPOINT EXPORT\r?\n.*?^-- END GROWLER WAYPOINT EXPORT(?:\r?\n|\z)', '')
        if ($updated -cne $original) {
            $temporary = $export + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
            try {
                [IO.File]::WriteAllBytes($temporary, $encoding.GetBytes($updated))
                [IO.File]::Replace($temporary, $export, [NullString]::Value)
            } finally {
                if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
            }
        }
    }

    foreach ($name in @('Growler_NativePanel.lua','Growler_EWSessionProbe.lua','Growler_VR_MouseGate.lua')) {
        $path = Join-Path $hooks $name
        if (Test-Path -LiteralPath $path -PathType Leaf) { Remove-Item -LiteralPath $path }
    }
    foreach ($name in @('Growler_NativePanel.dlg','Growler_NativeTheme.lua','Growler_JetUpload.lua','Growler_JetExport.lua',
        'Growler_MapRenderer.lua','Growler_LocalFrames.lua','Growler_MapBackground.lua','Growler_MapPixel.png','Growler_TacticalMap.lua','local.key','transport',
        'vendor\dcs-dtc\HornetWaypointHelpers.lua','vendor\dcs-dtc\LICENSE','vendor\dcs-dtc\NOTICE.md')) {
        $path = Join-Path $panel $name
        if (Test-Path -LiteralPath $path -PathType Leaf) { Remove-Item -LiteralPath $path }
    }
    foreach ($path in @((Join-Path $panel 'vendor\dcs-dtc'), (Join-Path $panel 'vendor'), $panel)) {
        if ((Test-Path -LiteralPath $path -PathType Container) -and -not (Get-ChildItem -LiteralPath $path -Force)) {
            Remove-Item -LiteralPath $path
        }
    }
    Write-Output "Removed Growler client hooks and panel data from $profile"
}

$configFolder = Split-Path -Parent $configPath
$localFiles = @('growler-client.local.json','growler-client.local.stop','native-panel.local.json')
if (-not $ForReinstall) { $localFiles += 'hotas.local.json' }
foreach ($name in $localFiles) {
    $path = Join-Path $configFolder $name
    if (Test-Path -LiteralPath $path -PathType Leaf) { Remove-Item -LiteralPath $path }
}
Get-ChildItem -LiteralPath $configFolder -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^growler-client\.local(?:\.runtime)?\.log(?:\.\d+)?$' } |
    Remove-Item

# Only remove the two dedicated environments used by the one-click installers.
if ($env:LOCALAPPDATA) {
    $runtimeRoot = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'Growler'))
    $localUv = Join-Path $runtimeRoot 'uv.exe'
    if (-not $ForReinstall -and (Test-Path -LiteralPath $localUv -PathType Leaf)) {
        if ((Get-Item -LiteralPath $runtimeRoot -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Cannot remove Growler's uv through a directory link: $runtimeRoot"
        }
        Remove-Item -LiteralPath $localUv
    }
    foreach ($name in @('native-venv','native-venv312')) {
        $path = Join-Path $runtimeRoot $name
        if (-not (Test-Path -LiteralPath $path -PathType Container)) { continue }
        if (-not $ForReinstall -and -not (Test-Path -LiteralPath (Join-Path $path 'pyvenv.cfg') -PathType Leaf)) { continue }
        $resolved = (Resolve-Path -LiteralPath $path).ProviderPath
        if ($resolved -ine $path -or (Split-Path -Parent $resolved) -ine $runtimeRoot -or
            ((Get-Item -LiteralPath $runtimeRoot -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            ((Get-Item -LiteralPath $resolved -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Cannot remove linked Growler Python environment: $path"
        }
        if (Get-ChildItem -LiteralPath $resolved -Directory -Recurse -Force |
            Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint } | Select-Object -First 1) {
            throw "Cannot remove a Growler Python environment containing directory links: $path"
        }
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
if ($ForReinstall) { Write-Output 'Growler client cleanup finished. Creating a fresh relay environment.' }
else { Write-Output 'Growler client uninstall finished. DCS settings and other exporters were preserved.' }
