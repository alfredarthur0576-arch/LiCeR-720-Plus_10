# LiCeR-720+ installer build - frozen PySide6 app + Inno Setup.
# Mirrors the Bagini-X flow: PyInstaller -> stage -> ISCC -> Downloads\LiCeR-720-Plus-Setup-*.exe
# Run from anywhere:  powershell -File packaging\build_installer.ps1
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root '.build-venv\Scripts\python.exe'
$Iscc = Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'
if (-not (Test-Path $Py)) { throw "Build venv missing at $Py - create it: py -3.12 -m venv .build-venv; .\.build-venv\Scripts\pip install -r requirements.txt pyinstaller pillow" }
if (-not (Test-Path $Iscc)) { $Iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source }
if (-not $Iscc -or -not (Test-Path $Iscc)) { throw 'ISCC.exe not found (Inno Setup 6). Install it or add it to PATH.' }
$Version = if ($args.Count -ge 1) { $args[0] } else { '1.0.00' }
$Iss = Join-Path $PSScriptRoot "LiCeR-720-Plus-$Version.iss"
if (-not (Test-Path $Iss)) { throw "No .iss for version $Version at $Iss" }

Write-Host '== icon =='
# Pillow only lives on the global 3.12 here (not the build venv) - use it if present.
$IcoPy = $Py
if (-not (Test-Path "$Root\.build-venv\Lib\site-packages\PIL")) { $IcoPy = 'py' }
if ($IcoPy -eq 'py') { & py -3.12 "$PSScriptRoot\build_ico.py" } else { & $IcoPy "$PSScriptRoot\build_ico.py" }
if ($LASTEXITCODE) { throw 'build_ico failed' }
Write-Host '== PyInstaller =='
Push-Location $Root
& $Py -m PyInstaller --noconfirm --clean "$PSScriptRoot\licer.spec"; $rc = $LASTEXITCODE
Pop-Location
if ($rc) { throw "PyInstaller failed ($rc)" }
Write-Host '== stage =='
& $Py "$PSScriptRoot\stage_distribution.py"; if ($LASTEXITCODE) { throw 'staging failed' }
Write-Host '== Inno Setup =='
& $Iscc $Iss; if ($LASTEXITCODE) { throw "ISCC failed ($LASTEXITCODE)" }
$Out = Join-Path ([Environment]::GetFolderPath('Desktop') -replace 'Desktop$','Downloads') "LiCeR-720-Plus-Setup-$Version.exe"
# Downloads is a sibling of Desktop under the user profile.
$Out = Join-Path $env:USERPROFILE "Downloads\LiCeR-720-Plus-Setup-$Version.exe"
Write-Host "DONE: $Out"
