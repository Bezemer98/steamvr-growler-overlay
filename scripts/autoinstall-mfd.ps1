param(
    [ValidateSet('install','check','remove')][string]$Mode = 'install',
    [string]$Player
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'growler-task.ps1')

function Get-MfdPlayerModules {
    $savedGames = Get-GrowlerSavedGames
    $profiles = Get-ChildItem -LiteralPath $savedGames -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -notlike '*server*' -and ($_.Name -like 'DCS*' -or
            (Test-Path -LiteralPath (Join-Path $_.FullName 'Logs\dcs.log') -PathType Leaf)) }
    $roots = foreach ($profile in $profiles) {
        $profile.FullName
        # A previous client run can identify a custom DCS or Steam library.
        $log = Join-Path $profile.FullName 'Logs\dcs.log'
        if (Test-Path -LiteralPath $log -PathType Leaf) {
            foreach ($line in (Get-Content -LiteralPath $log -TotalCount 100)) {
                if ($line -match 'Command line:\s*"?([A-Z]:[\\/][^"]*?)[\\/]bin(?:-mt)?[\\/]DCS\.exe(?:"|\s|$)') {
                    $Matches[1]
                    break
                }
            }
        }
    }
    $registered = Get-ItemProperty -Path 'HKCU:\Software\Eagle Dynamics\*',
        'HKLM:\SOFTWARE\Eagle Dynamics\*','HKLM:\SOFTWARE\WOW6432Node\Eagle Dynamics\*',
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 223750',
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\DCS World*' -ErrorAction SilentlyContinue
    $roots = @($roots) + @($registered | ForEach-Object { $_.Path; $_.InstallPath; $_.InstallLocation })
    foreach ($root in ($roots | Where-Object { $_ -match '^[A-Z]:[\\/]' -and $_ -notmatch 'server[\\/]*$' } | Sort-Object -Unique)) {
        $mods = Join-Path $root 'Mods\aircraft'
        foreach ($module in (Get-ChildItem -LiteralPath $mods -Directory -ErrorAction SilentlyContinue)) {
            $folder = $module.FullName
            if ((Test-Path -LiteralPath (Join-Path $folder 'Input\EA-18G') -PathType Container) -and
                (Test-Path -LiteralPath (Join-Path $folder 'Cockpit\Scripts\device_init.lua') -PathType Leaf) -and
                (Test-Path -LiteralPath (Join-Path $folder 'entry.lua') -PathType Leaf)) {
                $folder
            }
        }
    }
}

function Get-MfdPython {
    # Reuse the native panel's interpreter without changing its packages.
    $candidates = @(
        "$env:LOCALAPPDATA\Growler\native-venv\Scripts\python.exe"
        "$env:LOCALAPPDATA\Growler\native-venv312\Scripts\python.exe"
        Get-Command python.exe,py.exe -CommandType Application -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notlike '*\Microsoft\WindowsApps\python.exe' } |
            Select-Object -ExpandProperty Source
    )
    foreach ($exe in $candidates) {
        if (Test-Path -LiteralPath $exe -PathType Leaf) {
            $version = & $exe -I -c 'import sys; print(int(sys.version_info >= (3,10)))'
            if ($LASTEXITCODE -eq 0 -and $version -eq '1') { return $exe }
        }
    }
    throw 'Python 3.10+ is required. Install Python or run the native panel setup first.'
}

function Invoke-MfdSetup {
    Write-Host "Growler EA-18G MFD test / $Mode on $env:COMPUTERNAME"
    if (-not $Player) {
        $targets = @(Get-MfdPlayerModules | Sort-Object -Unique)
        Write-Host "Automatic discovery found $($targets.Count) Player Module candidates."
        if ($targets.Count) {
            $Player = Select-GrowlerCandidate $targets 'CJS Player Module'
        } else {
            $Player = (Read-Host 'No CJS Player Module detected. Enter its full folder path or press Enter to cancel').Trim('"')
        }
    }
    if ($Player -notmatch '^[A-Z]:[\\/]' -or -not (Test-Path -LiteralPath $Player -PathType Container)) {
        throw 'Select an existing local CJS Player Module folder.'
    }
    Write-Host "Player Module: $Player"
    $python = Get-MfdPython
    Write-Host "Python: $python"
    if ($Mode -ne 'check' -and (Get-Process -Name DCS -ErrorAction SilentlyContinue)) {
        throw 'Close DCS before changing the cockpit files.'
    }
    & $python -I -u (Join-Path $PSScriptRoot 'mfd_test.py') $Mode $Player | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "MFD patch failed (exit $LASTEXITCODE)." }
    if ($Mode -eq 'install') {
        Write-Host 'EA-18G test only. Check SCS Left, TDC and left MDI bindings. Open left TAC, press PB2, then SCS Left.'
        Write-Host 'To restore the original files, close DCS and run uninstall-mfd.bat.'
    }
}

$logPath = Join-Path (Split-Path -Parent $PSScriptRoot) "build\mfd-$Mode.log"
$recording = $false
try {
    [IO.Directory]::CreateDirectory((Split-Path -Parent $logPath)) | Out-Null
    Start-Transcript -LiteralPath $logPath -Force | Out-Null
    $recording = $true
    Write-Host "Setup log: $logPath"
} catch { Write-Warning "Console logging only. $($_.Exception.Message)" }
try {
    Invoke-MfdSetup
} catch {
    Write-Host "Setup stopped: $($_.Exception.Message)"
    throw
} finally {
    if ($recording) { Stop-Transcript | Out-Null }
}
