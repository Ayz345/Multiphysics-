<#
.SYNOPSIS
    Downloads, builds, and installs Geant4 on Windows.

.DESCRIPTION
    Automates the parts of the Geant4 Windows install that CAN be scripted:
    downloading the source, configuring with CMake, building with MSBuild,
    installing, and downloading the physics data libraries.

    It CANNOT install Visual Studio's C++ Build Tools for you (Microsoft's
    installer is a GUI-only product; there's no reliable silent one-liner for
    the exact workload we need). The script checks for the compiler and CMake
    first and tells you exactly what to install if they're missing, then you
    just re-run this script.

.NOTES
    - This is a big build. Expect 30-90 minutes depending on your machine.
    - Run this from a normal PowerShell window, NOT inside Visual Studio's
      "Developer PowerShell" (the script finds the compiler itself).
    - You may need to allow script execution first (one-time, current user):
          Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
      Then run:
          .\install_geant4_windows.ps1
#>

$ErrorActionPreference = "Stop"

# ---------------------------------------------------------------------------
# Configuration - edit these if you want a different version/location.
# ---------------------------------------------------------------------------
$Geant4Version   = "11.4.2"
$WorkDir         = "$env:USERPROFILE\Geant4"
$SourceZip       = "$WorkDir\geant4-v$Geant4Version.zip"
$ExtractTempDir  = "$WorkDir\_extract_temp"
$SourceDir       = "$WorkDir\geant4-v$Geant4Version"
$BuildDir        = "$WorkDir\geant4-v$Geant4Version-build"
$InstallDir      = "$WorkDir\install"
# GitHub doesn't publish a custom-named zip asset for Geant4 releases - use the
# auto-generated "source code (zip)" archive for the tag instead. This works
# for any tag/version, unlike guessing a release-asset filename.
$DownloadUrl     = "https://github.com/Geant4/geant4/archive/refs/tags/v$Geant4Version.zip"

function Write-Step($msg) {
    Write-Host ""
    Write-Host "==> $msg" -ForegroundColor Cyan
}

function Write-Warn2($msg) {
    Write-Host "!!  $msg" -ForegroundColor Yellow
}

function Fail($msg) {
    Write-Host ""
    Write-Host "ERROR: $msg" -ForegroundColor Red
    exit 1
}

# ---------------------------------------------------------------------------
# 1. Check prerequisites: C++ compiler (via vswhere) and CMake.
# ---------------------------------------------------------------------------
Write-Step "Checking prerequisites"

$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vsInstallPath = $null
if (Test-Path $vswhere) {
    $vsInstallPath = & $vswhere -latest -products * `
        -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
        -property installationPath
}

if (-not $vsInstallPath) {
    Write-Warn2 "Visual Studio C++ Build Tools not found."
    Write-Host @"

    You need the "Desktop development with C++" workload. Get it free here:
        https://visualstudio.microsoft.com/visual-cpp-build-tools/

    In the installer, check "Desktop development with C++", install, then
    re-run this script.
"@
    Fail "Missing C++ Build Tools."
}
Write-Host "Found Visual Studio C++ tools at: $vsInstallPath"

$cmakeCmd = Get-Command cmake -ErrorAction SilentlyContinue
if (-not $cmakeCmd) {
    Write-Warn2 "CMake not found on PATH."
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host "Attempting to install CMake via winget..."
        winget install --id Kitware.CMake -e --accept-source-agreements --accept-package-agreements
        Write-Warn2 "CMake was just installed. Close this window, open a NEW PowerShell window (so PATH updates), and re-run this script."
        exit 0
    } else {
        Write-Host @"

    Install CMake manually from:
        https://cmake.org/download/

    During install, choose "Add CMake to the system PATH for all users".
    Then close this window, open a new PowerShell window, and re-run this script.
"@
        Fail "Missing CMake."
    }
}
Write-Host "Found CMake: $($cmakeCmd.Source)"

# ---------------------------------------------------------------------------
# 2. Download Geant4 source.
# ---------------------------------------------------------------------------
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null

if (Test-Path $SourceDir) {
    Write-Step "Source already present at $SourceDir, skipping download."
} else {
    Write-Step "Downloading Geant4 $Geant4Version source (roughly 100-150 MB)..."
    try {
        Invoke-WebRequest -Uri $DownloadUrl -OutFile $SourceZip -UseBasicParsing
    } catch {
        Fail "Download failed from:`n  $DownloadUrl`nCheck your internet connection, or verify the tag exists at:`n  https://github.com/Geant4/geant4/tags`nand update `$Geant4Version` at the top of this script."
    }

    Write-Step "Extracting source..."
    if (Test-Path $ExtractTempDir) { Remove-Item -Recurse -Force $ExtractTempDir }
    New-Item -ItemType Directory -Force -Path $ExtractTempDir | Out-Null
    Expand-Archive -Path $SourceZip -DestinationPath $ExtractTempDir -Force

    # GitHub's auto-generated archive extracts into a single top-level folder
    # whose exact name varies by tag format - detect it instead of guessing.
    $extractedFolder = Get-ChildItem -Path $ExtractTempDir -Directory | Select-Object -First 1
    if (-not $extractedFolder) {
        Fail "Extraction produced no folder inside $ExtractTempDir - the download may be corrupt. Delete $SourceZip and re-run this script."
    }
    Move-Item -Path $extractedFolder.FullName -Destination $SourceDir
    Remove-Item -Recurse -Force $ExtractTempDir

    if (-not (Test-Path $SourceDir)) {
        Fail "Could not set up source folder at: $SourceDir"
    }
}

# ---------------------------------------------------------------------------
# 3. Configure with CMake.
# ---------------------------------------------------------------------------
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null

Write-Step "Configuring build with CMake (installing to $InstallDir)"
Write-Host "This also enables:"
Write-Host "  - physics datasets (GEANT4_INSTALL_DATA)"
Write-Host "  - multithreading"
Write-Host "  - the OpenGL visualization driver"
Write-Host "  - parallel MSVC compilation"

Push-Location $BuildDir
try {
    cmake -DCMAKE_INSTALL_PREFIX="$InstallDir" `
          -DGEANT4_INSTALL_DATA=ON `
          -DGEANT4_BUILD_MULTITHREADED=ON `
          -DGEANT4_USE_OPENGL_WIN32=ON `
          -DGEANT4_BUILD_MSVC_MP=ON `
          "$SourceDir"
    if ($LASTEXITCODE -ne 0) { Fail "CMake configure step failed - see errors above." }
} finally {
    Pop-Location
}

# ---------------------------------------------------------------------------
# 4. Build. This is the slow part.
# ---------------------------------------------------------------------------
Write-Step "Building Geant4 (Release config) - this can take 30-90 minutes"
Push-Location $BuildDir
try {
    cmake --build . --config Release
    if ($LASTEXITCODE -ne 0) { Fail "Build failed - scroll up for the first compiler error." }
} finally {
    Pop-Location
}

# ---------------------------------------------------------------------------
# 5. Install.
# ---------------------------------------------------------------------------
Write-Step "Installing to $InstallDir"
Push-Location $BuildDir
try {
    cmake --build . --config Release --target install
    if ($LASTEXITCODE -ne 0) { Fail "Install step failed - see errors above." }
} finally {
    Pop-Location
}

# ---------------------------------------------------------------------------
# 6. Persist a GEANT4_DIR environment variable so CMake can find it later.
# ---------------------------------------------------------------------------
$geant4CmakeDir = Get-ChildItem -Path "$InstallDir\lib" -Directory -Filter "Geant4-*" -ErrorAction SilentlyContinue |
    Select-Object -First 1

if ($geant4CmakeDir) {
    $g4dir = $geant4CmakeDir.FullName
    [Environment]::SetEnvironmentVariable("Geant4_DIR", $g4dir, "User")
    Write-Step "Set persistent user environment variable Geant4_DIR = $g4dir"
} else {
    Write-Warn2 "Could not auto-detect the Geant4-<version> CMake config folder under $InstallDir\lib. You'll need to pass -DGeant4_DIR manually (see below)."
}

# ---------------------------------------------------------------------------
# Done.
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "=========================================================" -ForegroundColor Green
Write-Host " Geant4 $Geant4Version installed to: $InstallDir" -ForegroundColor Green
Write-Host "=========================================================" -ForegroundColor Green
Write-Host ""
Write-Host "IMPORTANT: open a NEW PowerShell window before building any Geant4"
Write-Host "project, so the Geant4_DIR environment variable takes effect."
Write-Host ""
Write-Host "To build a Geant4 project (e.g. one generated by the Geant4 Project"
Write-Host "Builder app), from that project's folder run:"
Write-Host ""
Write-Host "    mkdir build; cd build"
Write-Host "    cmake .. -DGeant4_DIR=`"$g4dir`""
Write-Host "    cmake --build . --config Release"
Write-Host "    .\Release\<YourProjectName>.exe"
Write-Host ""
