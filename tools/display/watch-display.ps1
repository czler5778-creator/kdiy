param(
  [int]$Width = 2560,
  [int]$Height = 1440,
  [int]$MinWidth = 1920,
  [int]$MinHeight = 1080,
  [int]$IntervalSeconds = 2,
  [string]$LogPath = (Join-Path $env:LOCALAPPDATA 'KardsDisplayGuard\display-guard.log')
)

# KARDS display guard: keeps the primary display at 2560x1440.
# GameViewer (UU Remote) occasionally drops the display to 1024x768; this watcher
# restores the native mode and logs every correction.
# Pause: create the file %LOCALAPPDATA%\KardsDisplayGuard\paused

$ErrorActionPreference = 'Continue'

$mutex = New-Object System.Threading.Mutex($false, 'Local\KardsDisplayGuard')
if (-not $mutex.WaitOne(0)) { exit 0 }

$logDir = Split-Path -Parent $LogPath
if ($logDir -and -not (Test-Path $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
$pauseFile = Join-Path $logDir 'paused'

function Write-GuardLog([string]$Message) {
  try {
    "$(Get-Date -Format o) $Message" | Add-Content -Path $LogPath -Encoding UTF8
  } catch { }
}

. (Join-Path $PSScriptRoot 'display-lib.ps1')

Write-GuardLog "guard started (pid=$PID, target=${Width}x${Height}, min=${MinWidth}x${MinHeight}, interval=${IntervalSeconds}s)"

$fixTimes = New-Object System.Collections.ArrayList
while ($true) {
  try {
    if (Test-Path $pauseFile) {
      Start-Sleep -Seconds 5
      continue
    }

    $p = Get-PrimaryDisplay
    if ($p -and ($p.CurrentWidth -lt $MinWidth -or $p.CurrentHeight -lt $MinHeight)) {
      $r = Set-PrimaryResolution -Width $Width -Height $Height
      $null = $fixTimes.Add((Get-Date))
      while ($fixTimes.Count -gt 0 -and ((Get-Date) - $fixTimes[0]).TotalSeconds -gt 120) { $fixTimes.RemoveAt(0) }

      if ($r.ok -and $r.changed) {
        Write-GuardLog ("fixed {0}: {1} -> {2}" -f $r.device, $r.from, $r.to)
      } elseif (-not $r.ok) {
        Write-GuardLog ("fix failed on {0}: {1}" -f $r.device, $r.reason)
      }

      if ($fixTimes.Count -ge 5) {
        Write-GuardLog 'flapping detected (5+ fixes/2min); backing off 60s'
        Start-Sleep -Seconds 60
        $fixTimes.Clear()
      }
    }
  } catch {
    Write-GuardLog ("error: {0}" -f $_.Exception.Message)
    Start-Sleep -Seconds 5
  }

  Start-Sleep -Seconds $IntervalSeconds
}
