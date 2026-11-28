"""Capture official KARDS pages through the system HTTP stack (Invoke-WebRequest).

web_fetch cannot reach kards.com from this machine, but the OS HTTP stack can, so the
capture goes through PowerShell and stores raw bytes + receipts for hash-bound replay.
"""
param(
    [string]$OutDir = 'artifacts/mechanics/sources/round2',
    [string]$Manifest = 'artifacts/mechanics/sources/round2-receipts.json'
)
$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$headers = @{
    'User-Agent'      = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
    'Accept'          = 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8'
    'Accept-Language' = 'en-US,en;q=0.9'
}
$targets = [ordered]@{
    'help-articles-api'   = 'https://support.kards.com/api/v2/help_center/en-us/articles.json?per_page=100'
    'help-sections-api'   = 'https://support.kards.com/api/v2/help_center/en-us/sections.json?per_page=100'
    'how-to-play'         = 'https://www.kards.com/how-to-play'
    'combat-keywords'     = 'https://www.kards.com/news/homefront-combat-keywords'
    'news-index'          = 'https://www.kards.com/news'
    'kards-home'          = 'https://www.kards.com/'
}
$receipts = @()
foreach ($name in $targets.Keys) {
    $url = $targets[$name]
    $file = Join-Path $OutDir ($name + '.raw')
    try {
        $r = Invoke-WebRequest -Uri $url -Headers $headers -TimeoutSec 45 -UseBasicParsing -MaximumRedirection 5 -ErrorAction Stop
        [System.IO.File]::WriteAllBytes((Resolve-Path -LiteralPath $OutDir).Path + '\' + $name + '.raw', $r.Content)
        $bytes = $r.Content
        $sha = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLower()
        $receipts += [ordered]@{
            source = $name; url = $url; http_status = [int]$r.StatusCode; bytes = $bytes.Length
            sha256 = $sha; captured_at = (Get-Date).ToUniversalTime().ToString('o')
            content_type = [string]$r.Headers['Content-Type']
        }
        Write-Output "OK  $name $($r.StatusCode) $($bytes.Length) $sha"
    } catch {
        $receipts += [ordered]@{
            source = $name; url = $url; http_status = -1; bytes = 0; sha256 = $null
            captured_at = (Get-Date).ToUniversalTime().ToString('o')
            error = $_.Exception.Message.Split([char]10)[0]
        }
        Write-Output "ERR $name $($_.Exception.Message.Split([char]10)[0])"
    }
}
$receipts | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $Manifest -Encoding UTF8
Write-Output "receipts -> $Manifest"
