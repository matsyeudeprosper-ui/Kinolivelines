# Owner-authorized HTTPS dashboard setup. No backend port or firewall changes.
# Stops if DNS, active Caddyfile, or loopback-only backend cannot be verified.
# Run from downloaded file, in elevated Windows PowerShell. Never share password.
$ErrorActionPreference = 'Stop'
$hostname = 'router.owltrader.duckdns.org'
$parentHost = 'owltrader.duckdns.org'
$stage = 'preflight'
$candidate = $null
$backup = $null
$changed = $false
$secret = $null
$plain = $null
$client = $null
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Router-HTTPS-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')

function Run-Local([string]$exe,[string[]]$arguments,[string]$stdin = '',[int]$timeout = 45) {
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = (($arguments | ForEach-Object {
        if ($_ -match '["\r\n]') { throw 'Unexpected command argument.' }
        '"' + $_ + '"'
    }) -join ' ')
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $p = [Diagnostics.Process]::Start($psi)
    try {
        $o = $p.StandardOutput.ReadToEndAsync()
        $e = $p.StandardError.ReadToEndAsync()
        if ($stdin) { $p.StandardInput.WriteLine($stdin) }
        $p.StandardInput.Close()
        if (-not $p.WaitForExit($timeout * 1000)) { $p.Kill(); $p.WaitForExit(); throw 'Local command timeout.' }
        if (-not $o.Wait(3000) -or -not $e.Wait(3000)) { throw 'Local command output incomplete.' }
        if ($p.ExitCode -ne 0) { throw ('Local command failed, exit code ' + $p.ExitCode) }
        return $o.Result
    } finally { $p.Dispose() }
}

function Get-ActiveConfig {
    $r = $client.GetAsync('http://127.0.0.1:2019/config/').GetAwaiter().GetResult()
    try {
        if (-not $r.IsSuccessStatusCode) { throw 'Cannot verify active Caddy configuration.' }
        return $r.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    } finally { $r.Dispose() }
}

function Assert-EqualJson([string]$a,[string]$b) {
    $inputJson = ConvertTo-Json -InputObject @($a,$b) -Compress
    [void](Run-Local $python @('-I','-S','-B','-c','import json,sys; a,b=json.load(sys.stdin); sys.exit(0 if json.loads(a)==json.loads(b) else 1)') $inputJson)
}

try {
    Note 'Kino - owner-only FreeLLMAPI HTTPS dashboard'
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator required.' }
    $stage = 'DNS and local listeners'
    $base = @(Resolve-DnsName -Name $parentHost -Type A -ErrorAction Stop | Where-Object IPAddress | Select-Object -ExpandProperty IPAddress)
    $new = @(Resolve-DnsName -Name $hostname -Type A -ErrorAction Stop | Where-Object IPAddress | Select-Object -ExpandProperty IPAddress)
    if (-not $base.Count -or -not $new.Count -or @($new | Where-Object { $_ -notin $base }).Count) { throw 'New hostname does not resolve to the existing DuckDNS host.' }
    $base6 = @(Resolve-DnsName -Name $parentHost -Type AAAA -ErrorAction SilentlyContinue | Where-Object IPAddress | Select-Object -ExpandProperty IPAddress)
    $new6 = @(Resolve-DnsName -Name $hostname -Type AAAA -ErrorAction SilentlyContinue | Where-Object IPAddress | Select-Object -ExpandProperty IPAddress)
    if (@($new6 | Where-Object { $_ -notin $base6 }).Count) { throw 'Unexpected new hostname IPv6 address.' }
    Note 'New hostname resolves to existing DuckDNS destination.'
    $backend = @(Get-NetTCPConnection -State Listen -LocalPort 3001 -ErrorAction Stop)
    if (-not $backend.Count -or @($backend | Where-Object { $_.LocalAddress -notin @('127.0.0.1','::1') }).Count) { throw 'Router is not verified as loopback-only.' }
    if ('127.0.0.1' -notin $backend.LocalAddress) { throw 'Expected IPv4 backend missing.' }
    $https = @(Get-NetTCPConnection -State Listen -LocalPort 443 -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess -Unique)
    if ($https.Count -ne 1) { throw 'HTTPS owner ambiguous.' }
    $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $https[0])
    if ($proc.Name -ne 'caddy.exe' -or -not $proc.ExecutablePath) { throw 'Existing HTTPS listener is not verified Caddy.' }
    $caddy = $proc.ExecutablePath
    $admin = @(Get-NetTCPConnection -State Listen -LocalPort 2019 -ErrorAction Stop)
    if (-not $admin.Count -or @($admin | Where-Object { $_.OwningProcess -ne $https[0] -or $_.LocalAddress -notin @('127.0.0.1','::1') }).Count) { throw 'Caddy admin listener not verified local.' }
    $match = [regex]::Match($proc.CommandLine,'(?:^|\s)--config(?:=|\s+)(?:"([^"]+)"|([^\s"]+))')
    if (-not $match.Success -or $proc.CommandLine -match '(?:^|\s)--resume(?:\s|$)') { throw 'Cannot identify persistent active Caddyfile.' }
    $config = if ($match.Groups[1].Success) { $match.Groups[1].Value } else { $match.Groups[2].Value }
    if (-not [IO.Path]::IsPathRooted($config)) { throw 'Relative active Caddyfile requires manual review.' }
    $item = Get-Item -LiteralPath $config -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Length -gt 2097152) { throw 'Unexpected active Caddyfile.' }
    $dir = $item.DirectoryName
    $python = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    $stage = 'verify persistent configuration matches active Caddy'
    Add-Type -AssemblyName System.Net.Http
    $handler = New-Object Net.Http.HttpClientHandler
    $handler.UseProxy = $false
    $handler.AllowAutoRedirect = $false
    $client = New-Object Net.Http.HttpClient($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(10)
    $client.MaxResponseContentBufferSize = 4194304
    $original = [IO.File]::ReadAllBytes($config)
    $originalHash = (Get-FileHash -LiteralPath $config -Algorithm SHA256).Hash
    $utf8 = New-Object Text.UTF8Encoding($false,$true)
    $originalText = $utf8.GetString($original)
    if ($originalText -match [regex]::Escape($hostname)) { throw 'Hostname already present in Caddyfile; review existing configuration.' }
    # Adapt and compare without printing existing configuration or its secrets.
    $oldJson = Run-Local $caddy @('adapt','--config',$config,'--adapter','caddyfile')
    Assert-EqualJson $oldJson (Get-ActiveConfig)
    Note 'Existing Caddyfile matches active configuration; router listens locally only.'
    Note ('Proposed URL: https://' + $hostname)
    Note 'Adds one password-protected site to Caddy; no direct port 3001 exposure.'
    Note 'This will reload the shared reverse proxy, after configuration validation.'
    if ((Read-Host 'Type PUBLISH to approve the new HTTPS dashboard') -cne 'PUBLISH') { Note 'STATUS: CANCELLED'; return }
    $stage = 'create local dashboard password'
    $secret = Read-Host 'Choose a unique dashboard password (at least 20 ASCII characters)' -AsSecureString
    if ($secret.Length -lt 20 -or $secret.Length -gt 64) { throw 'Password must be 20-64 characters.' }
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    if ($plain -notmatch '^[!-~]{20,64}$') { throw 'Use printable ASCII without spaces.' }
    $hash = (Run-Local $caddy @('hash-password','--algorithm','bcrypt') $plain 60).Trim()
    $plain = $null
    $secret.Dispose()
    $secret = $null
    if ($hash -notmatch '^\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}$') { throw 'Unexpected password hash format.' }
    $site = @'
router.owltrader.duckdns.org {
    route {
        basic_auth {
            routeradmin __HASH__
        }
        @inference path /v1 /v1/* /mcp /mcp/*
        respond @inference 404
        @crossWrite {
            method POST PUT PATCH DELETE
            not header Origin https://router.owltrader.duckdns.org
        }
        respond @crossWrite 403
        header {
            Cache-Control "no-store"
            X-Content-Type-Options "nosniff"
            Referrer-Policy "no-referrer"
            X-Frame-Options "DENY"
        }
        reverse_proxy 127.0.0.1:3001 {
            header_up -Authorization
        }
    }
}
'@
    $site = $site.Replace('__HASH__',$hash)
    $stage = 'validate proposed configuration'
    $suffix = [guid]::NewGuid().ToString('N')
    $candidate = Join-Path $dir ('.kino-router-' + $suffix + '.candidate')
    $backup = Join-Path $dir ('.kino-router-' + $suffix + '.backup')
    New-Item -ItemType File -Path $candidate | Out-Null
    Set-Acl -LiteralPath $candidate -AclObject (Get-Acl -LiteralPath $config)
    $newBytes = $utf8.GetBytes($originalText + [Environment]::NewLine + [Environment]::NewLine + $site + [Environment]::NewLine)
    [IO.File]::WriteAllBytes($candidate,$newBytes)
    $newJson = Run-Local $caddy @('adapt','--config',$candidate,'--adapter','caddyfile','--validate')
    # Verify both the file and running config still match the preflight.
    if ((Get-FileHash -LiteralPath $config -Algorithm SHA256).Hash -ne $originalHash) { throw 'Caddyfile changed during preparation.' }
    Assert-EqualJson $oldJson (Get-ActiveConfig)
    $stage = 'apply and reload validated site'
    [IO.File]::Replace($candidate,$config,$backup)
    $changed = $true
    try {
        [void](Run-Local $caddy @('reload','--config',$config,'--adapter','caddyfile','--address','127.0.0.1:2019'))
        Assert-EqualJson $newJson (Get-ActiveConfig)
    } catch {
        # Restore only our own replacement, never overwrite a concurrent edit.
        if ([Convert]::ToBase64String([IO.File]::ReadAllBytes($config)) -eq [Convert]::ToBase64String($newBytes)) {
            [IO.File]::Replace($backup,$config,$null)
            $changed = $false
            [void](Run-Local $caddy @('reload','--config',$config,'--adapter','caddyfile','--address','127.0.0.1:2019'))
            Assert-EqualJson $oldJson (Get-ActiveConfig)
            Note 'Original configuration restored and verified.'
        }
        throw 'Caddy reload or active configuration verification failed.'
    }
    Note 'New Caddy configuration loaded; original file backed up locally.'
    Note 'STATUS: ROUTER_SITE_CONFIGURED_TLS_UNVERIFIED'
    Note ('URL: https://' + $hostname + '/models/chat')
    Note 'Username: routeradmin. Use the password you entered locally.'
    Note 'Verify HTTPS and the password challenge from your phone before entering any credentials.'
    Note 'Dashboard compatibility and existing site health still require verification.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    Note 'Raw errors withheld because Caddy configuration can contain secrets.'
    if ($changed) { Note 'WARNING: configuration changed; review before rerunning.' }
} finally {
    $plain = $null
    if ($secret) { $secret.Dispose() }
    if ($client) { $client.Dispose() }
    if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) { Remove-Item -LiteralPath $candidate -Force -ErrorAction SilentlyContinue }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
