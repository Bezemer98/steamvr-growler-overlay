param(
    [Parameter(Mandatory)][ValidateSet('Client','Server')][string]$Role,
    [ValidateSet('Install','Uninstall')][string]$Action = 'Install',
    [string]$DcsExecutable,
    [string]$DcsProfile,
    [string]$ProfileSelector,
    [string]$Python,
    [string]$Connection,
    [string]$Certificate,
    [string]$PrivateKey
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
if (-not $Python) {
    $venv = if ($Role -eq 'Server') { '.venv-server' } else { '.venv-client' }
    $Python = Join-Path $root "$venv\Scripts\python.exe"
}
$exe = Resolve-GrowlerPath $DcsExecutable 'DCS executable'
$profile = Resolve-GrowlerPath $DcsProfile 'Saved Games profile' 'Container'
$pythonExe = Resolve-GrowlerPath $Python 'Python runtime'
if ((Split-Path -Leaf $pythonExe) -ine 'python.exe') { throw 'Supply the environment console runtime python.exe.' }
$pythonw = Resolve-GrowlerPath (Join-Path (Split-Path -Parent $pythonExe) 'pythonw.exe') 'Windowless Python runtime'
if ((Split-Path -Leaf $exe) -notin @('DCS.exe','DCS_server.exe')) { throw 'Use the actual DCS.exe or DCS_server.exe binary.' }
if ($Role -eq 'Client' -and (Split-Path -Leaf $exe) -ine 'DCS.exe') { throw 'The client relay requires DCS.exe.' }
if ($ProfileSelector) {
    if ($ProfileSelector -ine (Split-Path -Leaf $profile)) { throw 'ProfileSelector must match the Saved Games profile directory name used with -w.' }
} elseif ((Split-Path -Leaf $profile) -ine $defaultProfile) {
    throw "For a non-default profile, supply -ProfileSelector and start DCS with the corresponding -w option."
}
if ($Role -eq 'Server' -and (Split-Path -Leaf $exe) -ieq 'DCS.exe' -and -not $ProfileSelector) {
    throw 'When hosting with DCS.exe, supply -ProfileSelector and run DCS with --server and the corresponding -w option.'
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
if ($Role -eq 'Server') {
    if (-not $Certificate) { $Certificate = Join-Path $root 'config\private\server.crt' }
    if (-not $PrivateKey) { $PrivateKey = Join-Path $root 'config\private\server.key' }
    $config.certificate = Resolve-GrowlerPath $Certificate 'TLS certificate'
    $config.private_key = Resolve-GrowlerPath $PrivateKey 'TLS private key'
    $stream = [IO.File]::OpenRead($config.private_key)
    $stream.Dispose()
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $principal = New-ScheduledTaskPrincipal -UserId $account.User.Value -LogonType S4U -RunLevel Limited
} else {
    if (-not $Connection) { $Connection = Join-Path $root 'config\connection.lan.json' }
    $config.connection = Resolve-GrowlerPath $Connection 'Client connection configuration'
    [void](Resolve-GrowlerPath (Join-Path (Split-Path -Parent $config.connection) 'native-panel.local.json') 'Native panel key')
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $account.Name
    $principal = New-ScheduledTaskPrincipal -UserId $account.User.Value -LogonType Interactive -RunLevel Limited
}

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
Start-ScheduledTask -TaskPath '\' -TaskName "Growler-DCS-$Role"
Write-Output "Growler $Role automation installed. Launch DCS normally. Logs are alongside $configPath."
