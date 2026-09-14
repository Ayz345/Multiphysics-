<#
.SYNOPSIS
    Packages the Geant4 Project Builder into a single standalone .exe.

.DESCRIPTION
    Optional. The shortcut created by create_shortcut.ps1 is enough for normal
    use and needs no packaging step. Use this only if you want a self-contained
    .exe that runs on machines without Python installed - for example to hand
    the tool to a colleague.

    Run from this folder:
        powershell -ExecutionPolicy Bypass -File .\build_exe.ps1

    The result lands in dist\Geant4ProjectBuilder.exe (roughly 15-30 MB, since
    it bundles the Python runtime and tkinter).

    Note: the .exe still only GENERATES projects. Building and running the
    generated Geant4 code needs Geant4 and CMake installed on that machine.
#>

$ErrorActionPreference = "Stop"

function Write-Step($m) { Write-Host ""; Write-Host "==> $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host ""; Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $Here

try {
    Write-Step "Checking Python"
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        Fail "Python not found on PATH. Install from https://python.org/downloads (tick 'Add python.exe to PATH')."
    }

    Write-Step "Making sure PyInstaller and Pillow are installed"
    python -m pip install --upgrade pyinstaller pillow numpy scipy
    if ($LASTEXITCODE -ne 0) { Fail "pip install failed - see errors above." }

    if (-not (Test-Path (Join-Path $Here "app_icon.ico"))) {
        Write-Step "Generating the icon"
        python make_icon.py
    }

    Write-Step "Packaging (this takes a couple of minutes)"
    # --onefile   : single self-contained exe
    # --windowed  : no console window behind the GUI
    # --add-data  : bundle the icon so the window icon works inside the exe
    python -m PyInstaller `
        --noconfirm `
        --onefile `
        --windowed `
        --name Geant4ProjectBuilder `
        --icon app_icon.ico `
        --add-data "app_icon.ico;." `
        --add-data "app_icon.png;." `
        Geant4Builder.pyw

    if ($LASTEXITCODE -ne 0) { Fail "PyInstaller failed - see errors above." }

    $exe = Join-Path $Here "dist\Geant4ProjectBuilder.exe"
    if (-not (Test-Path $exe)) { Fail "Build finished but $exe wasn't produced." }

    Write-Host ""
    Write-Host "=========================================================" -ForegroundColor Green
    Write-Host " Built: $exe" -ForegroundColor Green
    Write-Host "=========================================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "You can copy that single file anywhere. Windows SmartScreen may"
    Write-Host "warn on first run because the exe isn't code-signed - choose"
    Write-Host "'More info' then 'Run anyway'."
    Write-Host ""
}
finally {
    Pop-Location
}
