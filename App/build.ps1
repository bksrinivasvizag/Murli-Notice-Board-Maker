# Tests the app and makes "Installer\Murli Notice Board Maker Setup.exe".
# Needs Python 3 (python.org) and Inno Setup 6 (jrsoftware.org) on this PC.
param([switch]$SkipTests)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = '.\.venv\Scripts\python.exe'

function Assert-Ok($step) { if ($LASTEXITCODE -ne 0) { throw "$step failed" } }

if (-not (Test-Path $python)) { py -3 -m venv .venv; Assert-Ok 'Creating the Python environment' }
& $python -m pip install --quiet --disable-pip-version-check -r requirements-build.txt
Assert-Ok 'Installing the libraries'

if (-not $SkipTests) {
    # The groups do not depend on each other, so run them side by side.
    $runs = Get-ChildItem tests\test_*.py | ForEach-Object {
        $run = Start-Process (Resolve-Path $python) '-B', "tests\$($_.Name)" -PassThru -NoNewWindow
        $null = $run.Handle         # without this, Windows PowerShell forgets the exit code
        $run
    }
    $runs | Wait-Process
    if ($runs | Where-Object { $_.ExitCode -ne 0 }) { throw 'Tests failed' }
}

& $python -m PyInstaller --noconfirm --log-level WARN --workpath build\work --distpath build\dist NoticeBoardMaker.spec
Assert-Ok 'Packaging'

# Start the packaged app with Python hidden from it, as on a PC that does not have Python.
$path = $env:PATH
$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
try { $check = Start-Process '.\build\dist\Murli Notice Board Maker\Murli Notice Board Maker.exe' '--check' -PassThru -Wait }
finally { $env:PATH = $path }
if ($check.ExitCode -ne 0) { throw 'The packaged app is missing a library. See the warnings above.' }

$inno = @("${env:ProgramFiles(x86)}", $env:ProgramFiles, "$env:LOCALAPPDATA\Programs") |
    ForEach-Object { Join-Path $_ 'Inno Setup 6\ISCC.exe' } | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $inno) { throw 'Inno Setup 6 is not installed (jrsoftware.org).' }
$version = [regex]::Match((Get-Content window.py -Raw -Encoding UTF8), "(?m)^VERSION = '(.+?)'").Groups[1].Value
& $inno /Qp "/DAppVersion=$version" installer.iss
Assert-Ok 'Making the installer'
# The loose app in here cannot run when copied alone, so leave only the installer to pick up.
Remove-Item build -Recurse -Force
Get-Item '..\Installer\Murli Notice Board Maker Setup.exe'
