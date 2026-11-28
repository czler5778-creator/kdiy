param([ValidateSet('collab','cards')][string]$App = 'collab', [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$pythonRuntime = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
if ($App -eq 'collab') {
    $port = 8766
    $entry = Join-Path $projectRoot 'collab-system/platform/server.py'
    $identityRoute = 'api/project'
    $arguments = @('-X','utf8',('"' + $entry + '"'),[string]$port,'--no-browser')
} else {
    $port = 8767
    $entry = Join-Path $projectRoot 'tools/mvp/server.py'
    $identityRoute = 'api/config'
    $arguments = @('-X','utf8',('"' + $entry + '"'),'--port',[string]$port)
}
$address = "http://127.0.0.1:$port/"
function Get-ServiceIdentity {
    try { return Invoke-RestMethod -Uri ($address + $identityRoute) -TimeoutSec 5 } catch { return $null }
}
$identity = Get-ServiceIdentity
if ($null -eq $identity) {
    $listeners = @(netstat -ano -p tcp | Select-String (':' + $port + '\s+.*LISTENING'))
    if ($listeners.Count -gt 0) { throw "Port $port is occupied by an unavailable or different service. No process was stopped." }
    if (-not (Test-Path -LiteralPath $pythonRuntime)) { throw "Python runtime missing: $pythonRuntime" }
    $logRoot = Join-Path $projectRoot ('artifacts/launchers/' + $App)
    New-Item -ItemType Directory -Path $logRoot -Force | Out-Null
    $child = Start-Process -FilePath $pythonRuntime -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logRoot 'stdout.log') -RedirectStandardError (Join-Path $logRoot 'stderr.log') -PassThru
    $child.Id | Set-Content -LiteralPath (Join-Path $logRoot 'server.pid')
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Milliseconds 250
        $identity = Get-ServiceIdentity
        if ($null -ne $identity) { break }
        if ($child.HasExited) { throw "Service exited. See $logRoot/stderr.log" }
    }
    if ($null -eq $identity) { throw "Service did not become ready. See $logRoot/stderr.log" }
}
if ($App -eq 'collab') {
    $expectedSystem = Join-Path $projectRoot 'collab-system/platform'
    if (-not $identity.bound -or $identity.restartRequired -or $identity.projectRoot -ne $projectRoot -or [IO.Path]::GetFullPath($identity.systemRoot) -ne [IO.Path]::GetFullPath($expectedSystem)) { throw 'Collaboration service identity mismatch or restart required. No process was stopped.' }
    $data = Invoke-RestMethod -Uri ($address + 'api/data') -TimeoutSec 30
    if ($null -eq $data.items -or $null -eq $data.project) { throw 'Collaboration data contract is incomplete.' }
    Write-Output ("Collaboration platform ready: $address ; items=" + @($data.items).Count)
} else {
    if ($identity.game_version -ne 218 -or $identity.model_storage -notin @('session_memory','windows_user_encrypted')) { throw 'Card service identity mismatch. No process was stopped.' }
    Write-Output "Card application ready: $address"
}
if (-not $NoBrowser) { Start-Process $address }
