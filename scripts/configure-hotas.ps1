$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'growler-task.ps1')
$configPath = Get-GrowlerTaskConfig $root Client
[void](Get-OwnedGrowlerTask Client $configPath)
if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) {
    throw 'Growler client setup is missing. Run autoinstall.bat first.'
}
$config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
if ($config.role -ne 'client' -or $config.owner -ne [Security.Principal.WindowsIdentity]::GetCurrent().User.Value -or
    -not $config.python -or -not $config.connection -or
    -not (Test-Path -LiteralPath $config.python -PathType Leaf) -or
    -not (Test-Path -LiteralPath $config.connection -PathType Leaf)) {
    throw 'Growler client setup is incomplete. Run autoinstall.bat to repair it.'
}

Push-Location -LiteralPath $root
try {
    & $config.python -m overlay.hotas_setup $config.connection
    if ($LASTEXITCODE -ne 0) { throw 'Could not open the controller binding dialog.' }
} finally { Pop-Location }
