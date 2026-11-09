param([string]$DcsProfile, [string]$Mission)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'growler-task.ps1')

if (Get-Process -Name DCS,DCS_server -ErrorAction SilentlyContinue) {
    throw 'Close DCS Server and rerun autoinstall-server.bat.'
}

if (-not $DcsProfile) {
    $profiles = @(Get-ChildItem -LiteralPath (Get-GrowlerSavedGames) -Directory |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'Config\serverSettings.lua') -PathType Leaf } |
        Select-Object -ExpandProperty FullName)
    $DcsProfile = Select-GrowlerCandidate $profiles 'DCS server profile'
}
$DcsProfile = (Resolve-Path -LiteralPath $DcsProfile).ProviderPath

if (-not $Mission) {
    $settingsPath = Join-Path $DcsProfile 'Config\serverSettings.lua'
    if (Test-Path -LiteralPath $settingsPath -PathType Leaf) {
        # Read DCS's generated table as text. Never execute the settings file.
        $settings = [IO.File]::ReadAllText($settingsPath)
        $start = [regex]::Match($settings, '(?m)^\s*\["listStartIndex"\]\s*=\s*(\d+)')
        $list = [regex]::Match($settings, '(?ms)^\s*\["missionList"\]\s*=\s*\{(.*?)^\s*\}')
        $available = @()
        foreach ($entry in [regex]::Matches($list.Groups[1].Value, '(?m)^\s*\[(\d+)\]\s*=\s*"((?:[^"\\]|\\.)*)"')) {
            $path = $entry.Groups[2].Value.Replace('\\', '\')
            if ([IO.Path]::IsPathRooted($path) -and [IO.Path]::GetExtension($path) -ieq '.miz' -and
                (Test-Path -LiteralPath $path -PathType Leaf)) {
                if ($start.Success -and $start.Groups[1].Value -eq $entry.Groups[1].Value) { $Mission = $path }
                $available += $path
            }
        }
        if (-not $Mission -and $available.Count) {
            $Mission = Select-GrowlerCandidate @($available | Sort-Object -Unique) 'DCS server mission'
        }
    }
    if (-not $Mission) {
        throw 'No configured mission could be read. Rerun autoinstall-server.bat with -Mission and the path to the Growler .miz.'
    }
}
$Mission = (Resolve-Path -LiteralPath $Mission).ProviderPath
Write-Output "DCS server profile: $DcsProfile"
Write-Output "DCS server mission: $Mission"
& (Join-Path $PSScriptRoot 'update-dcs-server.ps1') -DcsProfile $DcsProfile -Mission $Mission -Transport dcs-session -SkipPull -NoPrompt
