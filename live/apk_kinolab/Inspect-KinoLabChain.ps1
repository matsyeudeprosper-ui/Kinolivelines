# Read-only named chain inspection. No inference, writes to router, or key copying.
# Reports only validated public model/provider identifiers and chain metadata.
$ErrorActionPreference = 'Stop'
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Chain-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$client = $null
$key = $null
$cfg = $null
$stage = 'local configuration'
function Read-LocalJson([string]$path,[bool]$authenticated) {
    if ($path -notmatch '^/(v1/models|api/profiles(/active|/[0-9]+/models)?)$') { throw 'Unexpected read endpoint.' }
    $req = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Get,('http://127.0.0.1:3001' + $path))
    $response = $null
    try {
        if ($authenticated) { $req.Headers.Authorization = New-Object System.Net.Http.Headers.AuthenticationHeaderValue('Bearer',$key) }
        $response = $client.SendAsync($req).GetAwaiter().GetResult()
        if (-not $response.IsSuccessStatusCode) {
            Note ('Read endpoint status: ' + [int]$response.StatusCode)
            throw 'Read endpoint not accessible.'
        }
        $body = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
        return (ConvertFrom-Json -InputObject $body)
    } finally { if ($response) { $response.Dispose() }; $req.Dispose() }
}
function SafeId([object]$value) {
    if ($value -isnot [string] -or $value -notmatch '^[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}$' -or $value -match '^(freellmapi-|sk-|AIza)' -or $value.Contains($key)) { throw 'Unexpected model or provider identifier.' }
    return $value
}
try {
    Note 'Kino Lab - curated chain inspection (no inference)'
    $p = 'C:\ProgramData\kino_secret\freellmapi.json'
    $item = Get-Item -LiteralPath $p -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Length -gt 16384) { throw 'Unexpected configuration file.' }
    $cfg = Get-Content -LiteralPath $p -Raw | ConvertFrom-Json
    $key = [string]$cfg.key
    if (-not $key.Trim() -or $key.Length -gt 1024 -or $key -match '[\r\n]') { throw 'Invalid router credential.' }
    $base = if ($cfg.url) { ([string]$cfg.url).TrimEnd('/') } else { 'http://localhost:3001/v1' }
    if ($base -notin @('http://localhost:3001/v1','http://127.0.0.1:3001/v1')) { throw 'Unexpected local router address.' }
    Add-Type -AssemblyName System.Net.Http
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.UseProxy = $false
    $handler.AllowAutoRedirect = $false
    $handler.UseCookies = $false
    $client = New-Object System.Net.Http.HttpClient($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(10)
    $client.MaxResponseContentBufferSize = 2097152
    $stage = 'named chain catalog'
    $catalog = Read-LocalJson '/v1/models' $true
    if (@($catalog.data | Where-Object { $_.id -ceq 'auto:kinolab' }).Count -ne 1) { throw 'Exact named chain not advertised.' }
    Note 'Exact auto:kinolab route advertised.'
    $stage = 'read profile metadata'
    # Dashboard auth differs by version. Do not fetch a dashboard session or
    # bypass authentication. A 401/403 stops the inspection safely.
    $profiles = @(Read-LocalJson '/api/profiles' $false)
    $lab = @($profiles | Where-Object { $_.name -ceq 'kinolab' })
    $default = @($profiles | Where-Object { $_.type -eq 'default' })
    if ($lab.Count -ne 1 -or $default.Count -ne 1 -or [string]$lab[0].id -notmatch '^[1-9][0-9]{0,9}$') { throw 'Unexpected profile metadata.' }
    $active = Read-LocalJson '/api/profiles/active' $false
    if ([string]$active.activeProfileId -ne [string]$default[0].id) { throw 'Default profile not confirmed active.' }
    Note 'Default profile active.'
    $stage = 'read curated model membership'
    $models = @(Read-LocalJson ('/api/profiles/' + $lab[0].id + '/models') $false)
    if (@($models | Where-Object { $_.enabled -isnot [bool] }).Count) { throw 'Unexpected membership schema.' }
    $enabled = @($models | Where-Object { $_.enabled -eq $true })
    if ($enabled.Count -ne 5) { throw 'Expected exactly five enabled provider-model rows; inspect dashboard.' }
    foreach ($row in $enabled) {
        $provider = SafeId $row.platform
        $model = SafeId $row.model_id
        Note ('MEMBER: ' + $provider + ' / ' + $model)
    }
    $stage = 'verify curated setting'
    if ($lab[0].PSObject.Properties.Name -contains 'auto_include_new_models') {
        if ($lab[0].auto_include_new_models -notin @(0,$false)) { throw 'Chain automatically includes new models.' }
        Note 'Auto-include new models: disabled.'
    } else {
        Note 'Auto-include policy unavailable in this API version; confirm Curated in dashboard.'
    }
    Note 'STATUS: CHAIN_MEMBERS_REPORTED'
    Note 'Model membership alone does not prove provider billing settings, hard spend caps, or free-only policy.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    Note 'Raw errors withheld. No router changes performed.'
} finally {
    $key = $null
    $cfg = $null
    if ($client) { $client.Dispose() }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
