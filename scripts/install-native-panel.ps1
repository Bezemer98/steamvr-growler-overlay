param(
  [string]$DcsProfile = (Join-Path $env:USERPROFILE 'Saved Games\DCS'),
  [string]$RelayConfigFolder,
  [string]$DcsExecutable,
  [string]$ProfileSelector,
  [string]$Python,
  [string]$Connection
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $DcsProfile -PathType Container)) {
  throw 'DCS profile not found. Supply -DcsProfile with your actual Saved Games DCS path.'
}
if (Get-Process -Name DCS -ErrorAction SilentlyContinue) {
  throw 'Close DCS on the VR PC before installing the native panel.'
}
$projectRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'growler-task.ps1')
$DcsProfile = (Resolve-Path -LiteralPath $DcsProfile).ProviderPath
$configFolder = if ($Connection) {
  Split-Path -Parent (Resolve-Path -LiteralPath $Connection).ProviderPath
} elseif ($RelayConfigFolder) { $RelayConfigFolder } else { Join-Path $projectRoot 'config' }
if ($Connection -and $RelayConfigFolder) { throw 'Specify either -Connection or -RelayConfigFolder.' }
$selectedConnection = if ($Connection) { $Connection } else { Join-Path $configFolder 'connection.session.json' }
$transport = 'dcs-session'
if (Test-Path -LiteralPath $selectedConnection -PathType Leaf) {
  $connectionData = Get-Content -LiteralPath $selectedConnection -Raw | ConvertFrom-Json
  if ($connectionData.transport) { $transport = $connectionData.transport }
}
if ($transport -cne 'dcs-session') { throw 'Invalid client EW transport.' }
$managedConfig = Join-Path $projectRoot 'config\growler-client.local.json'
if (Test-Path -LiteralPath $managedConfig) {
  $previous = Get-Content -LiteralPath $managedConfig -Raw | ConvertFrom-Json
  if ($previous.dcs_profile -ine $DcsProfile) { throw 'Uninstall automation for the previous profile before installing another one.' }
}
$scriptsFolder = Join-Path $DcsProfile 'Scripts'
$hooksFolder = Join-Path $scriptsFolder 'Hooks'
$panelFolder = Join-Path $scriptsFolder 'GrowlerNativePanel'
$vendorFolder = Join-Path $panelFolder 'vendor\dcs-dtc'
$backupFolder = Join-Path $scriptsFolder 'GrowlerVRBackups'
New-Item -ItemType Directory -Path $hooksFolder,$panelFolder,$backupFolder,$vendorFolder -Force | Out-Null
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
  @{Source='dcs\Growler_JetExport.lua'; Target=(Join-Path $panelFolder 'Growler_JetExport.lua')},
  @{Source='dcs\vendor\dcs-dtc\HornetWaypointHelpers.lua'; Target=(Join-Path $vendorFolder 'HornetWaypointHelpers.lua')},
  @{Source='dcs\vendor\dcs-dtc\LICENSE'; Target=(Join-Path $vendorFolder 'LICENSE')},
  @{Source='dcs\vendor\dcs-dtc\NOTICE.md'; Target=(Join-Path $vendorFolder 'NOTICE.md')},
  @{Source='dcs\Growler_MapRenderer.lua'; Target=(Join-Path $panelFolder 'Growler_MapRenderer.lua')},
  @{Source='dcs\Growler_LocalFrames.lua'; Target=(Join-Path $panelFolder 'Growler_LocalFrames.lua')},
  @{Source='dcs\Growler_MapBackground.lua'; Target=(Join-Path $panelFolder 'Growler_MapBackground.lua')},
  @{Source='dcs\Growler_MapPixel.png'; Target=(Join-Path $panelFolder 'Growler_MapPixel.png')},
  @{Source='dcs\Growler_TacticalMap.lua'; Target=(Join-Path $panelFolder 'Growler_TacticalMap.lua')}
)) {
  if (Test-Path -LiteralPath $entry.Target) {
    Copy-Item -LiteralPath $entry.Target -Destination (Join-Path $backupFolder ($stamp + '.' + (Split-Path -Leaf $entry.Target)))
  }
  Copy-Item -LiteralPath (Join-Path $projectRoot $entry.Source) -Destination $entry.Target
}
# Append our own loader once. Preserve existing exporter bytes, including any
# SRS, Tacview or independently installed DCS-DTC loader. Do not replace them.
$exportPath = Join-Path $scriptsFolder 'Export.lua'
$exportText = if (Test-Path -LiteralPath $exportPath) { [IO.File]::ReadAllText($exportPath) } else { '' }
if (-not $exportText.Contains('-- BEGIN GROWLER WAYPOINT EXPORT')) {
  $encoding = New-Object Text.UTF8Encoding($false)
  if (Test-Path -LiteralPath $exportPath) {
    Copy-Item -LiteralPath $exportPath -Destination (Join-Path $backupFolder ($stamp + '.Export.lua'))
    $existingBytes = [IO.File]::ReadAllBytes($exportPath)
    if ($existingBytes.Length -ge 2) {
      if ($existingBytes[0] -eq 255 -and $existingBytes[1] -eq 254) { $encoding = [Text.Encoding]::Unicode }
      elseif ($existingBytes[0] -eq 254 -and $existingBytes[1] -eq 255) { $encoding = [Text.Encoding]::BigEndianUnicode }
    }
  }
  $loader = @'

-- BEGIN GROWLER WAYPOINT EXPORT
do
  local ok,err=pcall(dofile,lfs.writedir()..'Scripts/GrowlerNativePanel/Growler_JetExport.lua')
  if not ok then log.write('GrowlerJetExport',log.ERROR,tostring(err)) end
end
-- END GROWLER WAYPOINT EXPORT
'@
  [IO.File]::AppendAllText($exportPath, "`r`n" + $loader.Replace("`r`n", "`n").Replace("`n", "`r`n") + "`r`n", $encoding)
}
# Retire only this project's old mouse-disabling hook; unrelated hooks stay put.
$oldGate = Join-Path $hooksFolder 'Growler_VR_MouseGate.lua'
if (Test-Path -LiteralPath $oldGate) {
  Move-Item -LiteralPath $oldGate -Destination (Join-Path $backupFolder ($stamp + '.Growler_VR_MouseGate.lua'))
}
New-Item -ItemType Directory -Path $configFolder -Force | Out-Null
@{token=$nativeToken} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $configFolder 'native-panel.local.json') -Encoding UTF8
Write-Output ('Native DCS panel installed in: ' + $DcsProfile)
if ($DcsExecutable) {
  & (Join-Path $PSScriptRoot 'install-network-automation.ps1') -Role Client -DcsExecutable $DcsExecutable -DcsProfile $DcsProfile -ProfileSelector $ProfileSelector -Python $Python -Connection $selectedConnection -Transport $transport
} else {
  Set-GrowlerTransport (Join-Path $panelFolder 'transport') $transport
  Write-Output 'Hook files installed. Supply -DcsExecutable to also register automatic relay startup.'
}
Write-Output 'In DCS: Ctrl+Shift+J shows/hides the native panel. Use the normal DCS mouse.'
Write-Output 'Hornet waypoint export is bundled and installed. A separate DCS-DTC installation is unnecessary.'
