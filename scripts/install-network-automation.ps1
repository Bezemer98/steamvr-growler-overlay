param(
    [Parameter(Mandatory)][ValidateSet('Client','Server')][string]$Role,
    [ValidateSet('Install','Uninstall')][string]$Action = 'Install',
    [ValidateSet('dcs-session')][string]$Transport,
    [string]$DcsExecutable,
    [string]$DcsProfile,
    [string]$ProfileSelector,
    [string]$Python,
    [string]$Connection
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'growler-task.ps1')
$configPath = Get-GrowlerTaskConfig $root $Role
$task = Get-OwnedGrowlerTask $Role $configPath

if ($Action -eq 'Uninstall') {
    if ($task) {
        Suspend-GrowlerTask $task $configPath
        Unregister-ScheduledTask -InputObject $task -Confirm:$false
    }
    if (Test-Path -LiteralPath $configPath) { Remove-Item -LiteralPath $configPath }
    Write-Output "Growler $Role automation removed."
    return
}

function Resolve-GrowlerPath([string]$Path, [string]$Label, [string]$Kind = 'Leaf') {
    if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType $Kind)) { throw "$Label not found. Supply its existing local path." }
    $resolved = (Resolve-Path -LiteralPath $Path).ProviderPath
    if ($resolved -notmatch '^[a-zA-Z]:\\') { throw "$Label must be on a local drive." }
    $resolved
}

$account = [Security.Principal.WindowsIdentity]::GetCurrent()
$defaultProfile = if ($Role -eq 'Server') { 'DCS.release_server' } else { 'DCS' }
if (-not $DcsProfile) { $DcsProfile = Join-Path $env:USERPROFILE "Saved Games\$defaultProfile" }
$profile = Resolve-GrowlerPath $DcsProfile 'Saved Games profile' 'Container'
if ($Role -eq 'Server') {
    $hookFolder = Join-Path $profile 'Scripts\Hooks'
    $transportPath = Join-Path $hookFolder 'Growler_EW.transport'
    if (Get-Process -Name DCS,DCS_server -ErrorAction SilentlyContinue) {
        throw 'Close DCS before updating EW transport.'
    }
    if ($task) {
        $previous = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
        if ($previous.dcs_profile -ine $profile -or $previous.owner -ine $account.User.Value) {
            throw 'The registered server task belongs to another profile or account.'
        }
    }
    $hook = Join-Path $hookFolder 'Growler_AEA_Hook.lua'
    if (-not (Test-Path -LiteralPath $hook -PathType Leaf) -or
        -not [IO.File]::ReadAllText($hook).Contains('GrowlerEWRequestV1')) {
        throw 'Update the server hook before selecting dcs-session.'
    }
    if ($task) {
        Suspend-GrowlerTask $task $configPath
        Unregister-ScheduledTask -InputObject $task -Confirm:$false
    }
    if (Test-Path -LiteralPath $configPath -PathType Leaf) { Remove-Item -LiteralPath $configPath }
    Set-GrowlerTransport $transportPath dcs-session
    Write-Output 'DCS session transport enabled. No Growler bridge task is required.'
    return
}
if (-not $Python) {
    $Python = Join-Path $root '.venv-client\Scripts\python.exe'
}
$exe = Resolve-GrowlerPath $DcsExecutable 'DCS executable'
$pythonExe = Resolve-GrowlerPath $Python 'Python runtime'
if ((Split-Path -Leaf $pythonExe) -ine 'python.exe') { throw 'Supply the environment console runtime python.exe.' }
$pythonw = Resolve-GrowlerPath (Join-Path (Split-Path -Parent $pythonExe) 'pythonw.exe') 'Windowless Python runtime'
if ((Split-Path -Leaf $exe) -ine 'DCS.exe') { throw 'The client relay requires DCS.exe.' }
if ($ProfileSelector) {
    if ($ProfileSelector -ine (Split-Path -Leaf $profile)) { throw 'ProfileSelector must match the Saved Games profile directory name used with -w.' }
} elseif ((Split-Path -Leaf $profile) -ine $defaultProfile) {
    $ProfileSelector = Split-Path -Leaf $profile
}
if ($task -and (Test-Path -LiteralPath $configPath)) {
    $previous = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
    if ($previous.dcs_profile -ine $profile -or $previous.owner -ine $account.User.Value) {
        throw 'A different profile or account already owns this role. Uninstall that registration before switching.'
    }
}

$config = @{
    role=$Role.ToLowerInvariant(); working_directory=$root; dcs_executable=$exe
    dcs_profile=$profile; profile_selector=$ProfileSelector; owner=$account.User.Value; python=$pythonExe
}
if (-not $Connection) { $Connection = Join-Path $root 'config\connection.session.json' }
$config.connection = Resolve-GrowlerPath $Connection 'Client connection configuration'
$connectionData = Get-Content -LiteralPath $config.connection -Raw | ConvertFrom-Json
if ($connectionData.transport -cne 'dcs-session') {
    throw 'The client connection profile and selected EW transport must agree.'
}
$clientMarker = Join-Path $profile 'Scripts\GrowlerNativePanel\transport'
$installedMode = if (Test-Path -LiteralPath $clientMarker) { [IO.File]::ReadAllText($clientMarker).Trim() } else { '' }
if ('dcs-session' -cne $installedMode -and (Get-Process -Name DCS -ErrorAction SilentlyContinue)) {
    throw 'Close DCS before switching EW transport.'
}
if (-not (Test-Path -LiteralPath (Split-Path -Parent $clientMarker))) {
    throw 'Install the native panel before selecting dcs-session.'
}
[void](Resolve-GrowlerPath (Join-Path (Split-Path -Parent $config.connection) 'native-panel.local.json') 'Native panel key')
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $account.Name
$principal = New-ScheduledTaskPrincipal -UserId $account.Name -LogonType Interactive -RunLevel Limited

$taskAction = New-ScheduledTaskAction -Execute $pythonw -Argument ('-m overlay.supervisor "' + $configPath + '"') -WorkingDirectory $root
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -RestartCount 10 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
if ($task) { Suspend-GrowlerTask $task $configPath }
$temporary = $configPath + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
try {
    [IO.File]::WriteAllText($temporary, ($config | ConvertTo-Json), (New-Object Text.UTF8Encoding($false)))
    if (Test-Path -LiteralPath $configPath) { [IO.File]::Replace($temporary, $configPath, [NullString]::Value) }
    else { [IO.File]::Move($temporary, $configPath) }
} finally {
    if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
}
Register-ScheduledTask -TaskPath '\' -TaskName "Growler-DCS-$Role" -Action $taskAction -Trigger $trigger -Principal $principal -Settings $settings -Description "Growler $Role automation for $profile" -Force | Out-Null
if ($Role -eq 'Client' -and (Test-Path -LiteralPath (Split-Path -Parent $clientMarker))) {
    Set-GrowlerTransport $clientMarker dcs-session
}
Start-ScheduledTask -TaskPath '\' -TaskName "Growler-DCS-$Role"
Write-Output "Growler $Role automation installed. Launch DCS normally. Logs are alongside $configPath."
