param([string]$DcsProfile = (Join-Path $env:USERPROFILE 'Saved Games\DCS'))
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $DcsProfile -PathType Container)) {
  throw 'DCS profile not found. Run again with -DcsProfile followed by your actual Saved Games DCS profile path.'
}
$projectRoot = Split-Path -Parent $PSScriptRoot
$scriptsFolder = Join-Path $DcsProfile 'Scripts'
$hooksFolder = Join-Path $scriptsFolder 'Hooks'
New-Item -ItemType Directory -Path $hooksFolder -Force | Out-Null
$keyPath = Join-Path $scriptsFolder 'Growler_VR_MouseGate.key'
if (Test-Path -LiteralPath $keyPath) {
  $gateToken = (Get-Content -LiteralPath $keyPath -Raw).Trim()
  if ($gateToken -notmatch '^[a-f0-9]{64}$') { throw 'Existing mouse-gate key is invalid; preserve it and inspect before retrying.' }
} else {
  $bytes = New-Object byte[] 32
  $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  try { $random.GetBytes($bytes) } finally { $random.Dispose() }
  $gateToken = -join ($bytes | ForEach-Object { $_.ToString('x2') })
  [System.IO.File]::WriteAllText($keyPath, $gateToken)
}
$targetHook = Join-Path $hooksFolder 'Growler_VR_MouseGate.lua'
if (Test-Path -LiteralPath $targetHook) {
  $backupFolder = Join-Path $scriptsFolder 'GrowlerVRBackups'
  New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
  Copy-Item -LiteralPath $targetHook -Destination (Join-Path $backupFolder ('MouseGate.' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.lua'))
}
Copy-Item -LiteralPath (Join-Path $projectRoot 'dcs\Growler_VR_MouseGate.lua') -Destination $targetHook
$configFolder = Join-Path $projectRoot 'config'
New-Item -ItemType Directory -Path $configFolder -Force | Out-Null
@{token=$gateToken} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $configFolder 'input-gate.local.json') -Encoding UTF8
Write-Output ('Client mouse helper installed in: ' + $targetHook)
Write-Output 'Restart DCS on THIS VR PC. No dedicated-server or mission changes are needed. Keep the generated key and config private.'
