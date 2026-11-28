"""Search the official help center through its API (Invoke-WebRequest works where web_fetch does not)."""
param([string]$OutDir = 'artifacts/mechanics/sources/round2')
$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$full = (Resolve-Path -LiteralPath $OutDir).Path
$headers = @{
    'User-Agent' = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
    'Accept'     = 'application/json'
}
$queries = [ordered]@{
    'search-hq-en'      = 'https://support.kards.com/api/v2/help_center/articles/search.json?query=headquarters&per_page=50'
    'search-hq20-en'    = 'https://support.kards.com/api/v2/help_center/articles/search.json?query=HQ%20defense&per_page=50'
    'search-initial-en' = 'https://support.kards.com/api/v2/help_center/articles/search.json?query=initial%20defense&per_page=50'
    'search-attack-en'  = 'https://support.kards.com/api/v2/help_center/articles/search.json?query=attack%20unit&per_page=50'
    'search-counter-en' = 'https://support.kards.com/api/v2/help_center/articles/search.json?query=counterattack&per_page=50'
    'search-zh-hq'      = 'https://support.kards.com/api/v2/help_center/zh-cn/articles/search.json?query=%E6%80%BB%E9%83%A8&per_page=50'
}
$receipts = @()
foreach ($name in $queries.Keys) {
    $url = $queries[$name]
    try {
        $r = Invoke-WebRequest -Uri $url -Headers $headers -TimeoutSec 40 -UseBasicParsing -ErrorAction Stop
        $bytes = [System.Text.Encoding]::UTF8.GetBytes([string]$r.Content)
        $path = Join-Path $full ($name + '.json')
        [System.IO.File]::WriteAllBytes($path, $bytes)
        $sha = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
        $obj = [string]$r.Content | ConvertFrom-Json
        $ids = @($obj.results | ForEach-Object { "$($_.id):$($_.title)" })
        Write-Output ("OK  {0} status={1} hits={2} sha={3}" -f $name, [int]$r.StatusCode, $obj.count, $sha.Substring(0,12))
        Write-Output ("     " + ($ids -join ' | '))
        $receipts += [ordered]@{source=$name;url=$url;http_status=[int]$r.StatusCode;bytes=$bytes.Length;sha256=$sha;
            captured_at=(Get-Date).ToUniversalTime().ToString('o');hits=[int]$obj.count;titles=$ids}
    } catch {
        Write-Output ("ERR {0} {1}" -f $name, $_.Exception.Message.Split([char]10)[0])
        $receipts += [ordered]@{source=$name;url=$url;http_status=-1;bytes=0;sha256=$null;error=$_.Exception.Message.Split([char]10)[0]}
    }
}
$receipts | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $full 'search-receipts.json') -Encoding UTF8
Write-Output 'search receipts written'
