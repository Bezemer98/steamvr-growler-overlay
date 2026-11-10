function Test-GrowlerPython([string]$Executable, [string[]]$Arguments) {
    $check = 'import platform, sys, venv, ensurepip; sys.exit(not (sys.platform == "win32" and (3, 11) <= sys.version_info[:2] < (3, 16) and platform.machine().upper() == "AMD64"))'
    try {
        & $Executable @Arguments -c $check 2>$null | Out-Null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}

function Install-GrowlerPython([string]$RuntimeRoot) {
    $version = '3.14.10'
    $hash = '92480239264744fe0386a1bd8275786fefa126e3129e56a68e22b52c73329965'
    $target = Join-Path $RuntimeRoot 'python314'
    $python = Join-Path $target 'python.exe'
    if ((Test-Path -LiteralPath $python -PathType Leaf) -and (Test-GrowlerPython $python)) { return $python }

    $download = Join-Path ([IO.Path]::GetTempPath()) ("growler-python-" + [Guid]::NewGuid().ToString('N') + '.exe')
    try {
        Write-Host "Downloading 64-bit Python $version from python.org..."
        Invoke-WebRequest -UseBasicParsing -Uri "https://www.python.org/ftp/python/$version/python-$version-amd64.exe" -OutFile $download -TimeoutSec 120
        if ((Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash -ine $hash) {
            throw 'Python download failed the SHA-256 check. The installer was not run.'
        }
        Write-Host 'Installing Python for the current Windows user...'
        $process = Start-Process -FilePath $download -ArgumentList @(
            '/quiet', '/norestart', 'InstallAllUsers=0', ('TargetDir="' + $target + '"'),
            'PrependPath=0', 'AppendPath=0', 'Include_launcher=0', 'AssociateFiles=0',
            'Shortcuts=0', 'Include_test=0', 'Include_doc=0', 'Include_pip=1'
        ) -Wait -PassThru -WindowStyle Hidden
        if ($process.ExitCode -notin @(0, 3010) -or -not (Test-Path -LiteralPath $python -PathType Leaf) -or
            -not (Test-GrowlerPython $python)) {
            throw "Python setup did not produce a usable runtime (installer exit code $($process.ExitCode))."
        }
        return $python
    } finally {
        if (Test-Path -LiteralPath $download -PathType Leaf) { Remove-Item -LiteralPath $download -ErrorAction SilentlyContinue }
    }
}

function Initialize-GrowlerClientPython([string]$Requirements) {
    if (-not $env:LOCALAPPDATA) { throw 'Run this installer as your usual DCS Windows user.' }
    $runtimeRoot = Join-Path $env:LOCALAPPDATA 'Growler'
    $runtime = Join-Path $runtimeRoot 'native-venv'
    $python = Join-Path $runtime 'Scripts\python.exe'
    $existing = Join-Path $runtimeRoot 'native-venv312\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $existing)) { $python = $existing }
    $uv = Get-Command uv.exe -ErrorAction SilentlyContinue
    if (-not (Test-Path -LiteralPath $python)) {
        $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
        $system = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($uv) {
            & $uv.Source venv --python 3.12 $runtime | Out-Host
        } elseif ($launcher -and (Test-GrowlerPython $launcher.Source @('-3'))) {
            & $launcher.Source -3 -m venv $runtime | Out-Host
        } elseif ($system -and $system.Source -notlike '*\WindowsApps\python.exe' -and (Test-GrowlerPython $system.Source)) {
            & $system.Source -m venv $runtime | Out-Host
        } else {
            $base = $null
            foreach ($key in (Get-ItemProperty -Path 'HKCU:\Software\Python\PythonCore\*\InstallPath',
                'HKLM:\Software\Python\PythonCore\*\InstallPath' -ErrorAction SilentlyContinue)) {
                $candidate = $key.ExecutablePath
                if (-not $candidate -and $key.'(default)') { $candidate = Join-Path $key.'(default)' 'python.exe' }
                if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf) -and (Test-GrowlerPython $candidate)) {
                    $base = $candidate
                    break
                }
            }
            if (-not $base) { $base = Install-GrowlerPython $runtimeRoot }
            & $base -m venv $runtime | Out-Host
        }
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the native relay environment.' }
    }
    if ($uv) { & $uv.Source pip install --python $python -r $Requirements | Out-Host }
    else { & $python -m pip install -r $Requirements | Out-Host }
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the native relay dependencies.' }
    return $python
}
