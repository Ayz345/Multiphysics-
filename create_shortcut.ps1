<#
.SYNOPSIS
    Creates Desktop and Start Menu shortcuts for the Geant4 Project Builder,
    using the app icon, so you can launch it like any other Windows program.

.DESCRIPTION
    Points a shortcut at pythonw.exe (the console-less Python launcher) running
    Geant4Builder.pyw from this folder, with app_icon.ico as the icon.

    Run it once, from this folder:
        powershell -ExecutionPolicy Bypass -File .\create_shortcut.ps1

    Nothing is installed and nothing outside your user profile is touched -
    removing the shortcuts is enough to undo it.
#>

$ErrorActionPreference = "Stop"

function Write-Step($m) { Write-Host ""; Write-Host "==> $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host ""; Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Launcher = Join-Path $Here "Geant4Builder.pyw"
$IconPath = Join-Path $Here "app_icon.ico"

Write-Step "Checking files"
if (-not (Test-Path $Launcher)) {
    Fail "Geant4Builder.pyw not found in $Here. Keep all the app files together."
}
if (-not (Test-Path $IconPath)) {
    Write-Host "app_icon.ico not found - generating it..."
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) {
        Push-Location $Here
        try { python make_icon.py } catch { Write-Host "  (icon generation failed; using default icon)" }
        Pop-Location
    }
}

Write-Step "Locating pythonw.exe"
# pythonw.exe launches a GUI app without a console window. Prefer it, but fall
# back to python.exe so a shortcut still works if pythonw is missing.
$pythonw = $null
$pyCmd = Get-Command pythonw -ErrorAction SilentlyContinue
if ($pyCmd) {
    $pythonw = $pyCmd.Source
} else {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pyCmd) {
        Fail "Python not found on PATH. Install Python from https://python.org/downloads and tick 'Add python.exe to PATH'."
    }
    $candidate = Join-Path (Split-Path -Parent $pyCmd.Source) "pythonw.exe"
    if (Test-Path $candidate) { $pythonw = $candidate } else { $pythonw = $pyCmd.Source }
}
Write-Host "Using: $pythonw"

Write-Step "Creating shortcuts"
$shell = New-Object -ComObject WScript.Shell

$targets = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "Geant4 Project Builder.lnk"),
    (Join-Path ([Environment]::GetFolderPath("StartMenu")) "Programs\Geant4 Project Builder.lnk")
)

foreach ($lnkPath in $targets) {
    $parent = Split-Path -Parent $lnkPath
    if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }

    $sc = $shell.CreateShortcut($lnkPath)
    $sc.TargetPath = $pythonw
    $sc.Arguments = "`"$Launcher`""
    $sc.WorkingDirectory = $Here
    $sc.Description = "Build Geant4 simulation projects from a GUI"
    if (Test-Path $IconPath) { $sc.IconLocation = $IconPath }
    $sc.Save()
    Write-Host "  Created: $lnkPath"
}

Write-Host ""
Write-Host "=========================================================" -ForegroundColor Green
Write-Host " Done. Look for 'Geant4 Project Builder' on your Desktop" -ForegroundColor Green
Write-Host " and in the Start Menu." -ForegroundColor Green
Write-Host "=========================================================" -ForegroundColor Green
Write-Host ""
Write-Host "Tip: you can right-click the taskbar icon while it's running"
Write-Host "and choose 'Pin to taskbar'."
Write-Host ""
