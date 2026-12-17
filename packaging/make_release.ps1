# LiCeR-720+ release: build the setup exe, then publish a GitHub Release.
# Installed apps check /releases/latest (licer/updater.py), so publishing
# here is the ONLY step needed for every user to get the update - no manual
# setup downloads ever again.
#
# Usage:  powershell -File packaging\make_release.ps1 1.2.00 "Release notes here"
# Requires: gh CLI authed (Bag-5), Inno Setup 6, .build-venv (see build_installer.ps1).
$ErrorActionPreference = 'Stop'
$Version = if ($args.Count -ge 1) { $args[0] } else { '1.1.00' }
$Notes = if ($args.Count -ge 2) { $args[1] } else { "LiCeR-720+ $Version" }
$Root = Split-Path -Parent $PSScriptRoot
$Tag = 'v' + $Version.TrimStart('v')
# app VERSION is x.y.z form in licer/config.py - keep them in step manually.

& "$PSScriptRoot\build_installer.ps1" $Version
if ($LASTEXITCODE) { throw "build failed ($LASTEXITCODE)" }

$Setup = Join-Path $env:USERPROFILE "Downloads\LiCeR-720-Plus-Setup-$Version.exe"
if (-not (Test-Path $Setup)) { throw "setup exe not found at $Setup" }
$Hash = (Get-FileHash $Setup -Algorithm SHA256).Hash.ToLower()
Write-Host "SHA256 $Hash"

$NotesFile = Join-Path $env:TEMP "licer-release-notes-$Version.md"
@"
$Notes

Installer SHA-256: $Hash
Upgrade is automatic: existing installs check here on startup and update in place (data untouched).
"@ | Set-Content $NotesFile -Encoding utf8

gh release create $Tag $Setup --repo alfredarthur0576-arch/LiCeR-720-Plus_10 `
  --title "LiCeR-720+ $Tag" --notes-file $NotesFile
if ($LASTEXITCODE) { throw "gh release create failed - setup exe is built at $Setup (upload it manually)" }
Write-Host "RELEASED $Tag - users will be offered the update automatically."
