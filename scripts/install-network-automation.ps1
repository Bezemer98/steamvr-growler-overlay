param(
    [Parameter(Mandatory)][ValidateSet('Client','Server')][string]$Role,
    [ValidateSet('Install','Uninstall')][string]$Action = 'Install',
    [ValidateSet('tls','dcs-session')][string]$Transport,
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
$profile = Resolve-GrowlerPath $DcsProfile 'Saved Games profile' 'Container'
if ($Role -eq 'Server') {
    $hookFolder = Join-Path $profile 'Scripts\Hooks'
    $transportPath = Join-Path $hookFolder 'Growler_EW.transport'
    if (-not $Transport) {
        $Transport = if (Test-Path -LiteralPath $transportPath) { [IO.File]::ReadAllText($transportPath).Trim() } else { 'tls' }
    }
    if ($Transport -notin @('tls','dcs-session')) { throw 'Invalid installed server EW transport.' }
    $Transport = $Transport.ToLowerInvariant()
    if ($PSBoundParameters.ContainsKey('Transport') -and (Get-Process -Name DCS,DCS_server -ErrorAction SilentlyContinue)) {
        throw 'Close DCS before switching EW transport.'
    }
    if ($task) {
        $previous = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
        if ($previous.dcs_profile -ine $profile -or $previous.owner -ine $account.User.Value) {
            throw 'The registered server task belongs to another profile or account.'
        }
    }
    if ($Transport -eq 'dcs-session') {
        $hook = Join-Path $hookFolder 'Growler_AEA_Hook.lua'
        if (-not (Test-Path -LiteralPath $hook -PathType Leaf) -or
            -not [IO.File]::ReadAllText($hook).Contains('GrowlerEWRequestV1')) {
            throw 'Update the server hook before selecting dcs-session.'
        }
        if ($task) { Suspend-GrowlerTask $task $configPath }
        Set-GrowlerTransport $transportPath $Transport
        Write-Output 'Experimental DCS session transport enabled. No Growler bridge task is required.'
        return
    }
}
if (-not $Python) {
    $venv = if ($Role -eq 'Server') { '.venv-server' } else { '.venv-client' }
    $Python = Join-Path $root "$venv\Scripts\python.exe"
}
$exe = Resolve-GrowlerPath $DcsExecutable 'DCS executable'
$pythonExe = Resolve-GrowlerPath $Python 'Python runtime'
if ((Split-Path -Leaf $pythonExe) -ine 'python.exe') { throw 'Supply the environment console runtime python.exe.' }
$pythonw = Resolve-GrowlerPath (Join-Path (Split-Path -Parent $pythonExe) 'pythonw.exe') 'Windowless Python runtime'
if ((Split-Path -Leaf $exe) -notin @('DCS.exe','DCS_server.exe')) { throw 'Use the actual DCS.exe or DCS_server.exe binary.' }
if ($Role -eq 'Client' -and (Split-Path -Leaf $exe) -ine 'DCS.exe') { throw 'The client relay requires DCS.exe.' }
if ($ProfileSelector) {
    if ($ProfileSelector -ine (Split-Path -Leaf $profile)) { throw 'ProfileSelector must match the Saved Games profile directory name used with -w.' }
} elseif ((Split-Path -Leaf $profile) -ine $defaultProfile) {
    if ($Role -eq 'Server') { throw 'For a non-default server profile, supply -ProfileSelector and launch DCS with that -w option.' }
    $ProfileSelector = Split-Path -Leaf $profile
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
    $connectionData = Get-Content -LiteralPath $config.connection -Raw | ConvertFrom-Json
    $clientMode = if ($connectionData.transport) { $connectionData.transport } else { 'tls' }
    if ($clientMode -cnotin @('tls','dcs-session') -or ($Transport -and $clientMode -cne $Transport)) {
        throw 'The client connection profile and selected EW transport must agree.'
    }
    $clientMarker = Join-Path $profile 'Scripts\GrowlerNativePanel\transport'
    $installedMode = if (Test-Path -LiteralPath $clientMarker) { [IO.File]::ReadAllText($clientMarker).Trim() } else { 'tls' }
    if ($clientMode -cne $installedMode -and (Get-Process -Name DCS -ErrorAction SilentlyContinue)) {
        throw 'Close DCS before switching EW transport.'
    }
    if ($clientMode -eq 'dcs-session' -and -not (Test-Path -LiteralPath (Split-Path -Parent $clientMarker))) {
        throw 'Install the native panel before selecting dcs-session.'
    }
    [void](Resolve-GrowlerPath (Join-Path (Split-Path -Parent $config.connection) 'native-panel.local.json') 'Native panel key')
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $account.Name
    $principal = New-ScheduledTaskPrincipal -UserId $account.Name -LogonType Interactive -RunLevel Limited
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
if ($Role -eq 'Server' -and (Test-Path -LiteralPath $hookFolder)) { Set-GrowlerTransport $transportPath 'tls' }
if ($Role -eq 'Client' -and (Test-Path -LiteralPath (Split-Path -Parent $clientMarker))) {
    Set-GrowlerTransport $clientMarker $clientMode
}
Start-ScheduledTask -TaskPath '\' -TaskName "Growler-DCS-$Role"
Write-Output "Growler $Role automation installed. Launch DCS normally. Logs are alongside $configPath."
