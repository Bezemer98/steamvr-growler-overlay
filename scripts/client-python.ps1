function Get-GrowlerArchiveHash([string]$Path) {
    $stream = [IO.File]::OpenRead($Path)
    try {
        $sha256 = [Security.Cryptography.SHA256]::Create()
        try { [BitConverter]::ToString($sha256.ComputeHash($stream)).Replace('-', '') }
        finally { $sha256.Dispose() }
    } finally { $stream.Dispose() }
}

function Get-GrowlerUv([string]$RuntimeRoot) {
    $installed = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($installed) { return $installed.Source }

    $localUv = Join-Path $RuntimeRoot 'uv.exe'
    if (Test-Path -LiteralPath $localUv -PathType Leaf) { return $localUv }

    $version = '0.13.6'
    $hash = 'a2a8820d5eea32f08ef467ef3b7f66883a9b076d5737a2fc2fbb5f458d1bb50f'
    $id = [Guid]::NewGuid().ToString('N')
    $download = Join-Path ([IO.Path]::GetTempPath()) "growler-uv-$id.zip"
    $staged = Join-Path $RuntimeRoot "uv-$id.tmp"
    try {
        Write-Host "Downloading 64-bit Windows uv $version from Astral..."
        $uri = "https://github.com/astral-sh/uv/releases/download/$version/uv-x86_64-pc-windows-msvc.zip"
        Invoke-WebRequest -UseBasicParsing -Uri $uri -OutFile $download -TimeoutSec 120
        if ((Get-GrowlerArchiveHash $download) -ine $hash) {
            throw 'uv download failed the SHA-256 check. The archive was not extracted.'
        }

        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archive = [IO.Compression.ZipFile]::OpenRead($download)
        try {
            $entries = @($archive.Entries | Where-Object { $_.Name -ceq 'uv.exe' })
            if ($entries.Count -ne 1) { throw 'The uv archive did not contain exactly one uv.exe.' }
            New-Item -ItemType Directory -Path $RuntimeRoot -Force | Out-Null
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entries[0], $staged)
        } finally { $archive.Dispose() }
        try {
            [IO.File]::Move($staged, $localUv)
        } catch [IO.IOException] {
            if (-not (Test-Path -LiteralPath $localUv -PathType Leaf)) { throw }
        }
        return $localUv
    } finally {
        foreach ($path in @($download, $staged)) {
            if (Test-Path -LiteralPath $path -PathType Leaf) { Remove-Item -LiteralPath $path -ErrorAction SilentlyContinue }
        }
    }
}

function Initialize-GrowlerClientPython([string]$Requirements) {
    if (-not $env:LOCALAPPDATA) { throw 'Run this installer as your usual DCS Windows user.' }
    $runtimeRoot = Join-Path $env:LOCALAPPDATA 'Growler'
    $runtime = Join-Path $runtimeRoot 'native-venv'
    $python = Join-Path $runtime 'Scripts\python.exe'
    $existing = Join-Path $runtimeRoot 'native-venv312\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $existing)) { $python = $existing }
    $uv = Get-GrowlerUv $runtimeRoot
    if (-not (Test-Path -LiteralPath $python)) {
        & $uv venv --python 3.12 --managed-python $runtime | Out-Host
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $python -PathType Leaf)) {
            throw 'uv could not create the native relay environment.'
        }
    }
    & $uv pip install --python $python -r $Requirements | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'uv could not install the native relay dependencies.' }
    return $python
}
