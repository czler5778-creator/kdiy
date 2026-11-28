param(
  [int]$Width = 2560,
  [int]$Height = 1440,
  [string]$LogPath = (Join-Path $env:LOCALAPPDATA 'KardsDisplayGuard\display-guard.log')
)

# One-shot: force the primary display to the requested resolution.
# Exit codes: 0 = already correct or fixed; 1 = no primary display; 2 = mode apply failed.

. (Join-Path $PSScriptRoot 'display-lib.ps1')

function Write-Log([string]$Message) {
  if ($LogPath) {
    $dir = Split-Path -Parent $LogPath
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    "$(Get-Date -Format o) $Message" | Add-Content -Path $LogPath -Encoding UTF8
  }
}

$p = Get-PrimaryDisplay
if (-not $p) {
  Write-Log 'no attached primary display'
  exit 1
}

if ($p.CurrentWidth -eq $Width -and $p.CurrentHeight -eq $Height) {
  Write-Log ("ok: {0} already {1}x{2}@{3}Hz" -f $p.DeviceName, $p.CurrentWidth, $p.CurrentHeight, $p.CurrentHz)
  exit 0
}

$r = Set-PrimaryResolution -Width $Width -Height $Height
if ($r.ok -and $r.changed) {
  Write-Log ("fixed {0}: {1} -> {2}" -f $r.device, $r.from, $r.to)
  exit 0
}

Write-Log ("failed on {0}: {1} (was {2})" -f $p.DeviceName, $r.reason, "$($p.CurrentWidth)x$($p.CurrentHeight)")
exit 2
