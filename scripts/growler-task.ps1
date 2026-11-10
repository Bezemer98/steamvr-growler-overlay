# Shared helpers for the Growler-only Task Scheduler registrations.
function Get-GrowlerTaskConfig([string]$Root, [string]$Role) {
    Join-Path $Root ('config\growler-' + $Role.ToLowerInvariant() + '.local.json')
}

function Get-GrowlerSavedGames {
    $settings = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders' -ErrorAction SilentlyContinue
    $redirected = $settings.'{4C5C32FF-BB9D-43B0-BF7D-1D2E2B764E7A}'
    if ($redirected) { return [Environment]::ExpandEnvironmentVariables($redirected) }
    Join-Path $env:USERPROFILE 'Saved Games'
}

function Select-GrowlerCandidate([string[]]$Items, [string]$Label) {
    if ($Items.Count -eq 0) { throw "No $Label found. Supply its path explicitly." }
    if ($Items.Count -eq 1) { return $Items[0] }
    Write-Host "Select the $Label."
    for ($i = 0; $i -lt $Items.Count; $i++) { Write-Host "[$($i + 1)] $($Items[$i])" }
    $choice = 0
    if (-not [int]::TryParse((Read-Host 'Number'), [ref]$choice) -or $choice -lt 1 -or $choice -gt $Items.Count) {
        throw 'Invalid selection. Rerun to select a path.'
    }
    $Items[$choice - 1]
}

function Get-OwnedGrowlerTask([string]$Role, [string]$ConfigPath) {
    $lookupErrors = @()
    $task = Get-ScheduledTask -TaskPath '\' -TaskName "Growler-DCS-$Role" -ErrorAction SilentlyContinue -ErrorVariable lookupErrors
    foreach ($failure in $lookupErrors) {
        if ($failure.CategoryInfo.Category -ne 'ObjectNotFound') {
            throw "Could not inspect the Growler $Role task in Task Scheduler. $($failure.Exception.Message)"
        }
    }
    if ($task -and (@($task.Actions).Count -ne 1 -or
        $task.Actions[0].Arguments -ine ('-m overlay.supervisor "' + $ConfigPath + '"'))) {
        throw "Growler-DCS-$Role is registered from a different location. Use that installation to uninstall it first."
    }
    if ($task -and $Role -eq 'Client') {
        $account = [Security.Principal.WindowsIdentity]::GetCurrent()
        $taskUser = $task.Principal.UserId
        if ($taskUser -and $taskUser -notmatch '^S-\d-') {
            try {
                $taskUser = [Security.Principal.NTAccount]::new($taskUser).Translate([Security.Principal.SecurityIdentifier]).Value
            } catch [Security.Principal.IdentityNotMappedException] {
                throw 'Windows could not resolve the Growler client task account.'
            }
        }
        if ($taskUser -ne $account.User.Value) {
            throw 'The Growler client task runs under another Windows account. Use that account to uninstall it first.'
        }
    }
    $task
}

function Suspend-GrowlerTask($Task, [string]$ConfigPath) {
    # Query running instances separately: the task definition can show Disabled
    # while its previously started action is still winding down.
    $service = New-Object -ComObject 'Schedule.Service'
    $service.Connect()
    $registered = $service.GetFolder('\').GetTask($Task.TaskName)
    Disable-ScheduledTask -InputObject $Task | Out-Null
    $stopPath = [IO.Path]::ChangeExtension($ConfigPath, '.stop')
    [IO.File]::WriteAllText($stopPath, '')
    try {
        $deadline = [DateTime]::UtcNow.AddSeconds(25)
        while ($registered.GetInstances(0).Count -gt 0) {
            if ([DateTime]::UtcNow -ge $deadline) {
                $registered.Stop(0)
                Start-Sleep -Milliseconds 500
                if ($registered.GetInstances(0).Count -gt 0) { throw "Unable to stop $($Task.TaskName)." }
                break
            }
            Start-Sleep -Milliseconds 250
        }
    } finally {
        Remove-Item -LiteralPath $stopPath -ErrorAction SilentlyContinue
    }
}

function Resume-GrowlerTask($Task) {
    Enable-ScheduledTask -InputObject $Task | Out-Null
    Start-ScheduledTask -InputObject $Task
}

function Set-GrowlerTransport([string]$Path, [string]$Transport) {
    $temporary = $Path + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
    try {
        [IO.File]::WriteAllText($temporary, $Transport, [Text.Encoding]::ASCII)
        if (Test-Path -LiteralPath $Path) { [IO.File]::Replace($temporary, $Path, [NullString]::Value) }
        else { [IO.File]::Move($temporary, $Path) }
    } finally {
        if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
    }
}
