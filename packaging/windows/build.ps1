# Run from any working directory on Windows x64 with uv on PATH.
[CmdletBinding()]
param([switch]$SkipSdist, [string]$OutputRoot)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$build = Join-Path $repo 'outputs/build-specharness-windows'
$builder = Join-Path $build 'env'
$python = Join-Path $builder 'Scripts/python.exe'
$spec = Join-Path $build 'spec'
$work = Join-Path $build 'work'

function Invoke-Checked([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "$program exited with code $LASTEXITCODE" }
}

Push-Location $repo
$oldEpoch = $env:SOURCE_DATE_EPOCH
$oldSeed = $env:PYTHONHASHSEED
$oldConfig = $env:PYINSTALLER_CONFIG_DIR
try {
    $env:SOURCE_DATE_EPOCH = '1609459200'
    $env:PYTHONHASHSEED = '0'
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $build 'cache'
    $null = New-Item -ItemType Directory -Force -Path $build, $spec
    if (-not (Test-Path -LiteralPath $python)) {
        Invoke-Checked 'uv' @('venv', '--python', '3.11.16', $builder)
    }
    Invoke-Checked $python @('-c', "import platform, sys; assert sys.version_info[:3] == (3, 11, 16) and platform.machine().upper() == 'AMD64', 'Build requires 64-bit CPython 3.11.16'")
    Invoke-Checked 'uv' @('pip', 'install', '--python', $python, '-r', (Join-Path $PSScriptRoot 'build-requirements.txt'))
    $version = (& $python -m hatchling version).Trim()
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') { throw "Expected a three-part release version, got '$version'" }
    if (-not $OutputRoot) { $OutputRoot = Join-Path $repo 'outputs/product' }
    $null = New-Item -ItemType Directory -Force -Path $OutputRoot
    $output = (Resolve-Path -LiteralPath $OutputRoot).Path
    $published = Join-Path $output "SpecHarness-$version"
    if (Test-Path -LiteralPath $published) {
        throw "Release already exists: $published. Use another -OutputRoot to verify a rebuild."
    }
    $product = Join-Path $output ('.build-' + $version + '-' + [Guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $product
    $targets = @('-t', 'wheel')
    if (-not $SkipSdist) { $targets += @('-t', 'sdist') }
    Invoke-Checked $python (@('-m', 'hatchling', 'build') + $targets + @('-d', $product))
    $wheel = Join-Path $product "specharness-$version-py3-none-any.whl"
    Invoke-Checked 'uv' @('pip', 'install', '--python', $python, '--reinstall-package', 'specharness', '--no-deps', $wheel)
    $peVersion = Join-Path $spec 'version-info.txt'
    $versionTemplate = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'version-info.template') -Raw
    $peFields = ($version -replace '\.', ', ') + ', 0'
    [IO.File]::WriteAllText($peVersion, $versionTemplate.Replace('@PE_VERSION@', $peFields).Replace('@VERSION@', $version))
    Invoke-Checked $python @(
        '-m', 'PyInstaller', '--clean', '--noconfirm', '--noupx', '--onefile', '--console', '--hide-console', 'hide-early',
        '--python-option', 'X utf8',
        '--name', 'SpecHarness', '--icon', (Join-Path $PSScriptRoot 'SpecHarness.ico'), '--version-file', $peVersion,
        '--specpath', $spec, '--workpath', $work, '--distpath', $product,
        '--collect-data', 'specharness', '--copy-metadata', 'specharness',
        '--collect-data', 'specagent', '--collect-data', 'jsonschema',
        '--collect-data', 'jsonschema_specifications', '--hidden-import', 'specharness.compare',
        '--hidden-import', 'specharness.lab', '--hidden-import', 'specharness.lab_live',
        (Join-Path $repo 'packaging/launch.py')
    )
    Copy-Item -LiteralPath (Join-Path $repo 'docs/guide.md') -Destination (Join-Path $product 'specharness.md') -Force
    Copy-Item -LiteralPath (Join-Path $repo 'LICENSE'), (Join-Path $repo 'NOTICE') -Destination $product -Force
    Invoke-Checked $python @((Join-Path $repo 'packaging/bundle.py'), $product, $version)
    [IO.Directory]::Move($product, $published)
    Get-ChildItem -LiteralPath $published -File | Where-Object { $_.Extension -in '.exe', '.whl', '.zip' -or (-not $SkipSdist -and $_.Name.EndsWith('.tar.gz')) } |
        ForEach-Object { [PSCustomObject]@{
            Name = $_.Name; Bytes = $_.Length; SHA256 = (Get-FileHash -LiteralPath $_.FullName).Hash
        } } | Format-List
} finally {
    $env:SOURCE_DATE_EPOCH = $oldEpoch
    $env:PYTHONHASHSEED = $oldSeed
    $env:PYINSTALLER_CONFIG_DIR = $oldConfig
    Pop-Location
}
