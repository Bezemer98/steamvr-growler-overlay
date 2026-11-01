param(
    [string]$DcsProfile = (Join-Path $env:USERPROFILE 'Saved Games\DCS.release_server'),
    [string]$Mission,
    [switch]$SkipPull,
    [switch]$NoPrompt
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# Update this project's integration only. Keep other hooks, keys, config and
# the separately managed TLS bridge intact.
function Get-RunningDcs {
    @(Get-Process -Name DCS,DCS_server -ErrorAction SilentlyContinue)
}

function Update-GrowlerMission([string]$MissionPath, [string]$SourcePath, [string]$BaselinePath, [string]$Stamp) {
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $resolvedMission = (Resolve-Path -LiteralPath $MissionPath).ProviderPath
    if ([IO.Path]::GetExtension($resolvedMission) -ine '.miz') { throw 'Mission must be an existing .miz file.' }
    $baseline = [IO.File]::ReadAllText($BaselinePath).Replace("`r`n", "`n").TrimStart([char]0xFEFF)
    # Integrated releases may intentionally change gameplay below this marker.
    # Identify those by the original prefix plus the project's control API.
    $heatMarker = $baseline.IndexOf('-- Heat model', [StringComparison]::Ordinal)
    if ($heatMarker -lt 1000) { throw 'Supplied Growler baseline has no valid heat marker.' }
    $gameplayPrefix = $baseline.Substring(0, $heatMarker)
    $archive = [IO.Compression.ZipFile]::OpenRead($resolvedMission)
    $matches = @()
    try {
        foreach ($entry in $archive.Entries) {
            if ([IO.Path]::GetExtension($entry.FullName) -ine '.lua') { continue }
            # Read archive members without extracting untrusted archive paths.
            if ($entry.Length -gt 2MB) { continue }
            $reader = New-Object IO.StreamReader($entry.Open())
            try { $content = $reader.ReadToEnd().Replace("`r`n", "`n").TrimStart([char]0xFEFF) }
            finally { $reader.Dispose() }
            $original = $content.StartsWith($baseline, [StringComparison]::Ordinal)
            $integrated = $content.StartsWith($gameplayPrefix, [StringComparison]::Ordinal) -and
                $content.Contains('local function ensureJammerState(unit)') -and
                $content.Contains('local VR_MISSION_VERSION = ') -and
                $content.Contains('GROWLER_AEA_VR_API={')
            if ($original -or $integrated) { $matches += $entry.FullName }
        }
    } finally { $archive.Dispose() }
    if ($matches.Count -ne 1) {
        throw "Expected exactly one embedded copy of the supplied Growler gameplay script in '$resolvedMission'; found $($matches.Count). Use Mission Editor to update this mission."
    }
    $backupPath = $resolvedMission + '.' + $Stamp + '.bak'
    $temporaryPath = Join-Path (Split-Path -Parent $resolvedMission) ('.growler-' + [Guid]::NewGuid().ToString('N') + '.tmp')
    Copy-Item -LiteralPath $resolvedMission -Destination $backupPath
    Copy-Item -LiteralPath $resolvedMission -Destination $temporaryPath
    try {
        $archive = [IO.Compression.ZipFile]::Open($temporaryPath, [IO.Compression.ZipArchiveMode]::Update)
        try {
            $archive.GetEntry($matches[0]).Delete()
            $entry = $archive.CreateEntry($matches[0], [IO.Compression.CompressionLevel]::Optimal)
            $stream = $entry.Open()
            try {
                $bytes = [IO.File]::ReadAllBytes($SourcePath)
                $stream.Write($bytes, 0, $bytes.Length)
            } finally { $stream.Dispose() }
        } finally { $archive.Dispose() }
        # The original stays intact until the replacement archive is complete.
        Copy-Item -LiteralPath $temporaryPath -Destination $resolvedMission
    } finally {
        if (Test-Path -LiteralPath $temporaryPath) { Remove-Item -LiteralPath $temporaryPath }
    }
    Write-Output ('Updated embedded mission script: ' + $resolvedMission)
    Write-Output ('Mission backup: ' + $backupPath)
}

try {
    $projectRoot = Split-Path -Parent $PSScriptRoot
    if (-not (Test-Path -LiteralPath $DcsProfile -PathType Container)) {
        throw 'Dedicated-server profile not found. Supply -DcsProfile with the actual Saved Games profile.'
    }
    $DcsProfile = (Resolve-Path -LiteralPath $DcsProfile).ProviderPath
    if ($Mission -and -not (Test-Path -LiteralPath $Mission -PathType Leaf)) { throw 'The supplied mission file does not exist.' }

    while (@(Get-RunningDcs).Count -gt 0) {
        if ($NoPrompt) { throw 'Close DCS/DCS Server before updating its hook or mission.' }
        Write-Host 'DCS is running. Close DCS Server yourself; this updater will not stop it.'
        [void](Read-Host 'Press Enter after DCS has closed, or Ctrl+C to cancel')
    }

    Push-Location -LiteralPath $projectRoot
    try {
        if (-not $SkipPull) {
            if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git is not installed or is not on PATH.' }
            & git pull --ff-only
            if ($LASTEXITCODE -ne 0) { throw 'Git pull failed. Resolve the reported issue and rerun; no DCS files were installed.' }
        }
        $hookSource = Join-Path $projectRoot 'dcs\Growler_AEA_Hook.lua'
        $missionSource = Join-Path $projectRoot 'dcs\Growler_AEA_Script.lua'
        $baselineSource = Join-Path $projectRoot 'Growler_AEA_Script_v2_0_jam_rework.lua'
        foreach ($source in @($hookSource, $missionSource, $baselineSource)) {
            if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw ('Missing source: ' + $source) }
        }
        $versionMatch = [regex]::Match([IO.File]::ReadAllText($missionSource), 'local VR_MISSION_VERSION\s*=\s*"([0-9]+\.[0-9]+)"')
        if (-not $versionMatch.Success) { throw 'Mission adapter has no valid version stamp.' }
        $missionVersion = $versionMatch.Groups[1].Value
        Write-Output ('Prepared mission adapter v' + $missionVersion)
        if (@(Get-RunningDcs).Count -gt 0) { throw 'DCS started during preparation. Close it and rerun.' }

        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
        # Validate and prepare the optional archive before installing the hook.
        if ($Mission) { Update-GrowlerMission $Mission $missionSource $baselineSource $stamp }
        $hooksFolder = Join-Path $DcsProfile 'Scripts\Hooks'
        $sourceFolder = Join-Path $DcsProfile 'Scripts\GrowlerAEA'
        $backupFolder = Join-Path $DcsProfile ('Scripts\GrowlerBackups\' + $stamp)
        New-Item -ItemType Directory -Path $hooksFolder,$sourceFolder,$backupFolder -Force | Out-Null
        foreach ($item in @(
            @{ Source=$hookSource; Target=(Join-Path $hooksFolder 'Growler_AEA_Hook.lua') },
            @{ Source=$missionSource; Target=(Join-Path $sourceFolder 'Growler_AEA_Script.lua') }
        )) {
            if (Test-Path -LiteralPath $item.Target) {
                Copy-Item -LiteralPath $item.Target -Destination (Join-Path $backupFolder (Split-Path -Leaf $item.Target))
            }
            Copy-Item -LiteralPath $item.Source -Destination $item.Target
            $expected = [Convert]::ToBase64String([IO.File]::ReadAllBytes($item.Source))
            $installed = [Convert]::ToBase64String([IO.File]::ReadAllBytes($item.Target))
            if ($expected -cne $installed) {
                throw ('Installed file verification failed: ' + $item.Target)
            }
        }
        Write-Output ('Server hook updated: ' + (Join-Path $hooksFolder 'Growler_AEA_Hook.lua'))
        Write-Output ('Previous integration files backed up to: ' + $backupFolder)
        Write-Output ('Installed mission adapter source: v' + $missionVersion)
        if (-not $Mission) {
            Write-Output ''
            Write-Output 'MISSION ACTION REQUIRED: update each mission using Growler.'
            Write-Output ('In Mission Editor, reselect this DO SCRIPT FILE source and save: ' + (Join-Path $sourceFolder 'Growler_AEA_Script.lua'))
            Write-Output 'Or rerun with -Mission "C:\path\mission.miz" to replace its existing embedded Growler script.'
            Write-Output 'Copying this Lua file alone does not update an embedded mission script.'
        }
        Write-Output ''
        Write-Output 'Start DCS Server and load the updated mission. Leave the existing TLS bridge running.'
        Write-Output 'Check dcs.log for: Mission sandbox/API round trip verified'
        Write-Output ('Confirm dcs.log says: [GrowlerAEA] Mission adapter v' + $missionVersion + ' loaded')
        Write-Output 'After a server restart, pilots may need to pair again through /growler in chat.'
    } finally { Pop-Location }
} catch {
    Write-Error -Message $_.Exception.Message -ErrorAction Continue
    exit 1
}
