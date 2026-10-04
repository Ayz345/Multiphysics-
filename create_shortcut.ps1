<#
.SYNOPSIS
    Creates Desktop and Start Menu shortcuts for the two programs - Radiation
    Tools (the Geant4 project builder and NAA) and Multiphysics - using the app
    icon, so you can launch them like any other Windows program.

.DESCRIPTION
    Points each shortcut at pythonw.exe (the console-less Python launcher)
    running a launcher from this folder - Geant4Builder.pyw for Radiation Tools,
    Multiphysics.pyw for Multiphysics - with app_icon.ico as the icon. A
    shortcut made earlier under the old name "Geant4 Project Builder" still
    works and opens Radiation Tools.

    Run it once, from this folder:
        powershell -ExecutionPolicy Bypass -File .\create_shortcut.ps1

    Nothing is installed and nothing outside your user profile is touched -
    removing the shortcuts is enough to undo it.
#>

$ErrorActionPreference = "Stop"

function Write-Step($m) { Write-Host ""; Write-Host "==> $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host ""; Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$IconPath = Join-Path $Here "app_icon.ico"

# Each program: its shortcut's name, its launcher, and what the shortcut says.
$Programs = @(
    @{ Name = "Radiation Tools"; Launcher = "Geant4Builder.pyw";
       Description = "Build Geant4 simulation projects and NAA spectra from a GUI" },
    @{ Name = "Multiphysics"; Launcher = "Multiphysics.pyw";
       Description = "Describe a physical system and evolve it in time" }
)

Write-Step "Checking files"
foreach ($p in $Programs) {
    if (-not (Test-Path (Join-Path $Here $p.Launcher))) {
        Fail "$($p.Launcher) not found in $Here. Keep all the app files together."
    }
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

foreach ($p in $Programs) {
    $launcher = Join-Path $Here $p.Launcher
    $targets = @(
        (Join-Path ([Environment]::GetFolderPath("Desktop")) "$($p.Name).lnk"),
        (Join-Path ([Environment]::GetFolderPath("StartMenu")) "Programs\$($p.Name).lnk")
    )

    foreach ($lnkPath in $targets) {
        $parent = Split-Path -Parent $lnkPath
        if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }

        $sc = $shell.CreateShortcut($lnkPath)
        $sc.TargetPath = $pythonw
        $sc.Arguments = "`"$launcher`""
        $sc.WorkingDirectory = $Here
        $sc.Description = $p.Description
        if (Test-Path $IconPath) { $sc.IconLocation = $IconPath }
        $sc.Save()
        Write-Host "  Created: $lnkPath"
    }
}

Write-Host ""
Write-Host "=========================================================" -ForegroundColor Green
Write-Host " Done. Look for 'Radiation Tools' and 'Multiphysics' on your Desktop" -ForegroundColor Green
Write-Host " and in the Start Menu." -ForegroundColor Green
Write-Host "=========================================================" -ForegroundColor Green
Write-Host ""
Write-Host "Tip: you can right-click the taskbar icon while it's running"
Write-Host "and choose 'Pin to taskbar'."
Write-Host ""
