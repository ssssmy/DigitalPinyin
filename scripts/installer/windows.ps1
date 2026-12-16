# Run from the checked-out application source after scripts/package.py.
$ErrorActionPreference = 'Stop'
$root = (Get-Location).Path
$hosted = $env:GITHUB_ACTIONS -eq 'true' -and $env:RUNNER_ENVIRONMENT -eq 'github-hosted'
if (-not (Test-Path -LiteralPath 'dist\DigitalPinyin\DigitalPinyin.exe' -PathType Leaf)) {
    throw 'Build the Windows PyInstaller folder first.'
}

$version = python -I -B -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])"
if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') {
    throw 'Expected a three-part project version in pyproject.toml.'
}

function Find-InnoCompiler {
    $paths = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
        (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
    )
    foreach ($path in $paths) {
        if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) {
            $info = (Get-Item -LiteralPath $path).VersionInfo
            if ($info.FileMajorPart -eq 6 -and $info.FileMinorPart -ge 3) { return $path }
        }
    }
}

$iscc = Find-InnoCompiler
if (-not $iscc -and $hosted) {
    choco install innosetup '--version=6.7.1' --yes --no-progress '--source=https://community.chocolatey.org/api/v2/'
    if ($LASTEXITCODE -ne 0) { throw 'Could not install Inno Setup 6.' }
    $iscc = Find-InnoCompiler
}
if (-not $iscc) { throw 'Inno Setup 6.3 or newer in the 6.x series is required.' }

$installer = Join-Path $root "release\DigitalPinyin-$version-Windows-x64-Setup.exe"
& $iscc "/DProjectRoot=$root" "/DProductVersion=$version" (Join-Path $PSScriptRoot 'windows.iss')
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $installer -PathType Leaf)) {
    throw 'Inno Setup did not produce the expected installer.'
}

# Never install the app or touch an existing user installation outside a hosted runner.
if (-not $hosted) { return }
function Invoke-CheckedProcess([string]$Path, [string]$Arguments) {
    $process = Start-Process -FilePath $Path -ArgumentList $Arguments -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "$Path exited with code $($process.ExitCode)." }
}

$destination = Join-Path $env:RUNNER_TEMP ("DigitalPinyin test " + [guid]::NewGuid())
$uninstaller = Join-Path $destination 'unins000.exe'
$registration = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\io.github.ssssmy.DigitalPinyin_is1'
if (Test-Path -LiteralPath $registration) { throw 'A previous installation already exists.' }
$silent = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
try {
    Invoke-CheckedProcess $installer ('/SP- ' + $silent + ' /DIR="' + $destination + '"')
    foreach ($file in 'DigitalPinyin.exe', 'unins000.exe', 'LICENSE', 'licenses\README.txt', 'licenses\NOTICE.txt') {
        if (-not (Test-Path -LiteralPath (Join-Path $destination $file) -PathType Leaf)) {
            throw "Missing installed file $file"
        }
    }
    if (-not (Test-Path -LiteralPath $registration)) { throw 'No per-user uninstall registration.' }
    Invoke-CheckedProcess (Join-Path $destination 'DigitalPinyin.exe') '--self-test'
} finally {
    if (Test-Path -LiteralPath $uninstaller) { Invoke-CheckedProcess $uninstaller $silent }
}
if ((Test-Path -LiteralPath $destination) -or (Test-Path -LiteralPath $registration)) {
    throw 'Uninstallation left files or a registry entry behind.'
}
Write-Host "Verified per-user installation, self-test and removal of DigitalPinyin $version."
