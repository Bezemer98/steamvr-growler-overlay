param([string]$DcsProfile = (Join-Path $env:USERPROFILE 'Saved Games\DCS'))
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $DcsProfile -PathType Container)) {
  throw 'DCS profile not found. Supply -DcsProfile with your actual Saved Games DCS path.'
}
if (Get-Process -Name DCS -ErrorAction SilentlyContinue) {
  throw 'Close DCS on the VR PC before installing the native panel.'
}
$projectRoot = Split-Path -Parent $PSScriptRoot
$scriptsFolder = Join-Path $DcsProfile 'Scripts'
$hooksFolder = Join-Path $scriptsFolder 'Hooks'
$panelFolder = Join-Path $scriptsFolder 'GrowlerNativePanel'
$backupFolder = Join-Path $scriptsFolder 'GrowlerVRBackups'
New-Item -ItemType Directory -Path $hooksFolder,$panelFolder,$backupFolder -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$keyPath = Join-Path $panelFolder 'local.key'
if (Test-Path -LiteralPath $keyPath) {
  $nativeToken = (Get-Content -LiteralPath $keyPath -Raw).Trim()
  if ($nativeToken -notmatch '^[a-f0-9]{64}$') { throw 'Existing native panel key is invalid.' }
} else {
  $bytes = New-Object byte[] 32
  $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  try { $random.GetBytes($bytes) } finally { $random.Dispose() }
  $nativeToken = -join ($bytes | ForEach-Object { $_.ToString('x2') })
  [System.IO.File]::WriteAllText($keyPath, $nativeToken)
}
foreach ($entry in @(
  @{Source='dcs\Growler_NativePanel.lua'; Target=(Join-Path $hooksFolder 'Growler_NativePanel.lua')},
  @{Source='dcs\Growler_NativePanel.dlg'; Target=(Join-Path $panelFolder 'Growler_NativePanel.dlg')},
  @{Source='dcs\Growler_NativeTheme.lua'; Target=(Join-Path $panelFolder 'Growler_NativeTheme.lua')},
  @{Source='dcs\Growler_JetUpload.lua'; Target=(Join-Path $panelFolder 'Growler_JetUpload.lua')},
  @{Source='dcs\Growler_MapRenderer.lua'; Target=(Join-Path $panelFolder 'Growler_MapRenderer.lua')},
  @{Source='dcs\Growler_MapPixel.png'; Target=(Join-Path $panelFolder 'Growler_MapPixel.png')},
  @{Source='dcs\Growler_TacticalMap.lua'; Target=(Join-Path $panelFolder 'Growler_TacticalMap.lua')}
)) {
  if (Test-Path -LiteralPath $entry.Target) {
    Copy-Item -LiteralPath $entry.Target -Destination (Join-Path $backupFolder ($stamp + '.' + (Split-Path -Leaf $entry.Target)))
  }
  Copy-Item -LiteralPath (Join-Path $projectRoot $entry.Source) -Destination $entry.Target
}
# Retire only this project's old mouse-disabling hook; unrelated hooks stay put.
$oldGate = Join-Path $hooksFolder 'Growler_VR_MouseGate.lua'
if (Test-Path -LiteralPath $oldGate) {
  Move-Item -LiteralPath $oldGate -Destination (Join-Path $backupFolder ($stamp + '.Growler_VR_MouseGate.lua'))
}
$configFolder = Join-Path $projectRoot 'config'
New-Item -ItemType Directory -Path $configFolder -Force | Out-Null
@{token=$nativeToken} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $configFolder 'native-panel.local.json') -Encoding UTF8
Write-Output ('Native DCS panel installed in: ' + $DcsProfile)
Write-Output 'Close the old overlay. Restart DCS and run: python -m overlay.native_panel --config config/connection.lan.json'
Write-Output 'In DCS: Ctrl+Shift+J shows/hides the native panel. Use the normal DCS mouse.'
