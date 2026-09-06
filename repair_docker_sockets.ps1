# Run manually only for the Docker Desktop stale-socket startup error.
# Docker Desktop must be closed. Existing directories are backed up, never deleted.
[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = 'Stop'
if (Get-Process -Name 'com.docker.backend', 'Docker Desktop' -ErrorAction SilentlyContinue) {
    throw 'Quit Docker Desktop before running this repair. No processes were stopped.'
}
$localRoot = [IO.Path]::GetFullPath($env:LOCALAPPDATA)
$targets = @(
    @{ Relative = 'Docker\run'; Names = @('dockerInference', 'dockerEthernetVfkit', 'userAnalyticsOtlpHttp.sock') },
    @{ Relative = 'docker-secrets-engine'; Names = @('engine.sock') }
)
# Validate every target before making any changes.
$pending = @()
foreach ($target in $targets) {
    $expected = [IO.Path]::GetFullPath((Join-Path $localRoot $target.Relative))
    if (-not $expected.StartsWith($localRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Target is outside LocalAppData.'
    }
    if (-not (Test-Path -LiteralPath $expected)) { continue }
    $directory = Get-Item -LiteralPath $expected -Force
    if (-not $directory.PSIsContainer -or ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected directory type: $expected"
    }
    if ((Resolve-Path -LiteralPath $expected).Path -ne $expected) { throw 'Unexpected resolved path.' }
    foreach ($item in @(Get-ChildItem -LiteralPath $expected -Force)) {
        if ($item.PSIsContainer -or $item.Length -ne 0 -or $item.Name -notin $target.Names) {
            throw "Unrecognized contents in $expected; inspect manually. Nothing has been changed."
        }
    }
    $backup = $directory.Name + '.codex-backup-' + [Guid]::NewGuid().ToString('N')
    $pending += @{ Path = $expected; Backup = $backup }
}
foreach ($entry in $pending) {
    if (Get-Process -Name 'com.docker.backend', 'Docker Desktop' -ErrorAction SilentlyContinue) {
        throw 'Docker started during repair; stopping further changes.'
    }
    if ($PSCmdlet.ShouldProcess($entry.Path, "Rename to $($entry.Backup)")) {
        Rename-Item -LiteralPath $entry.Path -NewName $entry.Backup
        Write-Output "Backed up $($entry.Path) to $($entry.Backup)"
    }
}
Write-Output 'Repair finished. Start Docker Desktop and verify with docker info.'
