# Local read-only router inventory. No inference, key creation, route change,
# credential copy, account activation, firewall change or service restart.
$ErrorActionPreference = 'Stop'
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Router-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$stage = 'local configuration'
$cfg = $null
$key = $null
$headers = $null
try {
    Note 'Kino Lab - existing router and HTTPS inventory'
    Note 'Read-only: no chat completions or production configuration changes.'
    $account = Get-LocalUser -Name kinolab
    Note ('Lab account enabled: ' + $account.Enabled)
    if ($account.Enabled) { throw 'Expected disabled Lab account.' }
    $p = 'C:\ProgramData\kino_secret\freellmapi.json'
    $item = Get-Item -LiteralPath $p -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Length -gt 16384) { throw 'Unexpected router configuration file.' }
    $cfg = Get-Content -LiteralPath $p -Raw | ConvertFrom-Json
    $key = [string]$cfg.key
    if (-not $key.Trim() -or $key.Length -gt 1024 -or $key -match '[\r\n]') { throw 'Router credential absent or invalid.' }
    $base = if ($cfg.url) { ([string]$cfg.url).TrimEnd('/') } else { 'http://localhost:3001/v1' }
    # Never send the saved key to an arbitrary host, or follow redirects.
    if ($base -notin @('http://localhost:3001/v1','http://127.0.0.1:3001/v1','http://[::1]:3001/v1')) { throw 'Router endpoint not the expected local service.' }
    $base = if ($base -eq 'http://[::1]:3001/v1') { $base } else { 'http://127.0.0.1:3001/v1' }
    Note 'Existing local router configuration present (key not shown or copied).'
    $stage = 'read model catalog'
    Add-Type -AssemblyName System.Net.Http
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.UseProxy = $false
    $handler.AllowAutoRedirect = $false
    $client = New-Object System.Net.Http.HttpClient($handler)
    $response = $null
    try {
        $client.Timeout = [TimeSpan]::FromSeconds(10)
        $client.DefaultRequestHeaders.Authorization = New-Object System.Net.Http.Headers.AuthenticationHeaderValue('Bearer',$key)
        $response = $client.GetAsync(($base + '/models'),[System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
        Note ('Router model catalog HTTP status: ' + [int]$response.StatusCode)
        if (-not $response.IsSuccessStatusCode) { throw 'Catalog request failed.' }
        $stream = $response.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
        $buffer = New-Object byte[] 8192
        $mem = New-Object IO.MemoryStream
        try {
            do {
                $read = $stream.Read($buffer,0,$buffer.Length)
                if ($mem.Length + $read -gt 2097152) { throw 'Model catalog too large.' }
                $mem.Write($buffer,0,$read)
            } while ($read -gt 0)
            $catalog = [Text.Encoding]::UTF8.GetString($mem.ToArray()) | ConvertFrom-Json
        } finally { $stream.Dispose(); $mem.Dispose() }
        $ids = @($catalog.data | ForEach-Object { [string]$_.id } | Where-Object {
            $_ -match '^[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}$' -and $_ -notmatch '^(freellmapi-|sk-|AIza)' -and $_ -notlike ('*' + $key + '*')
        } | Sort-Object -Unique)
        Note ('Safe model IDs returned: ' + $ids.Count)
        $free = @($ids | Where-Object { $_ -match ':free$' })
        Note ('Explicit :free model labels: ' + $free.Count)
        foreach ($id in ($free | Select-Object -First 40)) { Note ('FREE-LABEL: ' + $id) }
        if (-not $free.Count) {
            foreach ($id in ($ids | Select-Object -First 35)) { Note ('MODEL: ' + $id) }
        }
        Note 'Catalog labels do not establish active quota, price or fallback policy.'
    } finally { if ($response) { $response.Dispose() }; $client.Dispose() }
    $stage = 'HTTPS prerequisites'
    $records = @(Resolve-DnsName -Name lab.kinoverseai.com -Type A -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress })
    $v6 = @(Resolve-DnsName -Name lab.kinoverseai.com -Type AAAA -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress })
    Note ('Lab DNS A records: ' + $records.Count)
    Note ('Lab DNS AAAA records: ' + $v6.Count)
    $local = @(Get-NetIPAddress | Select-Object -ExpandProperty IPAddress)
    Note ('DNS matches a local interface: ' + (@(($records + $v6) | Where-Object { $_.IPAddress -in $local }).Count -gt 0))
    Note ('HTTPS listener present: ' + [bool](Get-NetTCPConnection -State Listen -LocalPort 443 -ErrorAction SilentlyContinue | Select-Object -First 1))
    Note 'STATUS: ROUTER_INVENTORY_READY'
    Note 'No inference was requested. Verify free-only route and provider terms before activation.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    Note 'Raw exception text withheld to avoid exposing credentials.'
} finally {
    $key = $null
    $cfg = $null
    $headers = $null
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
