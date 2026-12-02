# Single owner-run preparation. No live model calls or production ACL changes.
# Embedded reviewed scripts; no downloaded script execution.
$ErrorActionPreference = 'Stop'
$combined = New-Object 'System.Collections.Generic.List[string]'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$combinedReport = Join-Path $desktop ('Kino-Lab-Combined-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$results = @()
try {
    Write-Host 'Kino Lab combined read-only inventory and disabled preparation.'
    Write-Host 'No inference, production permissions, firewall or scheduled tasks changed.'
    if ((Read-Host 'Type PREPARE to stage the disabled broker release and account') -cne 'PREPARE') { return }

    $before = $combined.Count
    & {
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
    foreach ($reportLine in $lines) { $combined.Add($reportLine) }
}

    }
    $part = @($combined | Select-Object -Skip $before)
    $ok = $part -contains 'STATUS: CHAIN_MEMBERS_REPORTED'
    $results += 'Inspect-KinoLabChain.ps1: ' + $ok

    $before = $combined.Count
    & {
# Kino Lab - install a pinned, source-only release; do not activate it.
# No production writes, credentials, account changes, service starts or firewall changes.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab\runtime'
$revision = 'fb3f4b129686e7960165b96c8c8410669b818315'
$release = Join-Path $root ('release-' + $revision.Substring(0,12))
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Release-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$stage = 'preflight'
$blobs = [ordered]@{
    'kino_one.py' = '2942a955788ef1ec2796ae0dcfaed78f4670b59a'
    'kino_places.py' = '07a4e968766554c8b673be02d6c1d985fcd9f5f1'
    'kino_read.py' = 'edfae5a5c1b65c9b3c9f4a67e442f7866b3e1fbb'
    'kino_lab_dialogue.py' = '8c4ed9453376d96dcaeb074525a6dc5d5bbfd951'
    'kino_lab_server.py' = '39239bbe2e82a903130631ccfdad0055c2f4a08f'
    'kino_lab_model.py' = '95e8da2a336da27bf306333bcd91901b667572f7'
    'kino_lab_launcher.py' = '58c9cd0cf04ed138641839d9aed1def653fa8e26'
    'kino_lab_assets.py' = '865f658743f545b8ee7ef8012ca29467e477a776'
    'kino_lab_broker.py' = 'e485d21bc437562708d6a51541fe9413500a9f84'
    'kino_lab_pipe.py' = 'ed2e2879a611a848dedb0b08d283e3d22885be4b'
    'kino_lab_broker_host.py' = 'ad10280a8f7ed6f3328bae9812f56ee1e9c24590'
    'kinolab_web/index.html' = 'b731c584b6cdfa88894248c3f9427fe6a1fc0f9f'
    'kinolab_web/lab.css' = '06068557ed07790bc2c7bd5d8c619b5d2ebc88be'
    'kinolab_web/lab.js' = '74cc615c96c212f66b51f9b76aa85cdf5b709430'
}
function Assert-PlainDirectory([string]$p) {
    $i = Get-Item -LiteralPath $p -Force
    if (-not $i.PSIsContainer -or ($i.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Unexpected linked or non-directory path.'
    }
}
function Assert-PrivateAcl([string]$p, [string[]]$expected, [bool]$protected) {
    $acl = Get-Acl -LiteralPath $p
    if ($protected -and -not $acl.AreAccessRulesProtected) { throw 'Expected protected directory ACL.' }
    $rules = @($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    if ($rules.Count -ne $expected.Count -or @($rules | Where-Object {
        $_.AccessControlType -ne 'Allow' -or $_.IdentityReference.Value -notin $expected
    }).Count -ne 0) { throw 'Unexpected directory ACL.' }
    foreach ($s in $expected) {
        if (@($rules | Where-Object { $_.IdentityReference.Value -eq $s }).Count -ne 1) {
            throw 'Unexpected directory principal.'
        }
    }
    $labRule = $rules | Where-Object { $_.IdentityReference.Value -eq $account.SID.Value }
    if ($p -eq $root -or $p -eq $release -or $p -eq (Join-Path $release 'kinolab_web')) {
        $writeMask = [Security.AccessControl.FileSystemRights]'WriteData,AppendData,Delete,DeleteSubdirectoriesAndFiles,ChangePermissions,TakeOwnership'
        if ($labRule.FileSystemRights -band $writeMask) { throw 'Lab must not write runtime code.' }
    }
}
try {
    Note 'Kino Lab - pinned source release preparation'
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator rights required.' }
    if ((Get-PSDrive C).Free -lt 8GB) { throw 'Insufficient free disk.' }
    $account = Get-LocalUser -Name kinolab
    if ($account.Enabled) { throw 'Lab account must be disabled.' }
    $administrators = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    if (Get-LocalGroupMember -SID $administrators | Where-Object { $_.SID -eq $account.SID }) { throw 'Lab account is an administrator.' }
    foreach ($dir in @('C:\KinoLab',$root,(Join-Path $root 'data'),(Join-Path $root 'logs'))) { Assert-PlainDirectory $dir }
    $expected = @('S-1-5-32-544','S-1-5-18',$account.SID.Value)
    foreach ($dir in @($root,(Join-Path $root 'data'),(Join-Path $root 'logs'))) { Assert-PrivateAcl $dir $expected $true }
    $existing = Test-Path -LiteralPath $release
    if (Get-NetTCPConnection -State Listen -LocalPort 18787 -ErrorAction SilentlyContinue) { throw 'Lab port already in use.' }
    $git = Get-Command git -CommandType Application -ErrorAction Stop | Select-Object -First 1
    Note 'Disabled account and private runtime directory ACLs confirmed.'
    $stage = 'pinned source download'
    if (-not $existing) {
        New-Item -ItemType Directory -Path $release | Out-Null
        New-Item -ItemType Directory -Path (Join-Path $release 'kinolab_web') | Out-Null
    }
    foreach ($dir in @($release,(Join-Path $release 'kinolab_web'))) {
        Assert-PlainDirectory $dir
        Assert-PrivateAcl $dir $expected $false
    }
    foreach ($rel in $blobs.Keys) {
        $dest = Join-Path $release $rel
        if (-not $existing) {
            $url = 'https://raw.githubusercontent.com/matsyeudeprosper-ui/Kinolivelines/' + $revision + '/live/robots/' + $rel
            Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $dest -TimeoutSec 45 -MaximumRedirection 0
        }
        $item = Get-Item -LiteralPath $dest -Force
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected release file.' }
        Assert-PrivateAcl $dest $expected $false
        $labAce = (Get-Acl -LiteralPath $dest).GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]) | Where-Object { $_.IdentityReference.Value -eq $account.SID.Value }
        $mask = [Security.AccessControl.FileSystemRights]'WriteData,AppendData,Delete,DeleteSubdirectoriesAndFiles,ChangePermissions,TakeOwnership'
        if ($labAce.FileSystemRights -band $mask) { throw 'Lab must not write release files.' }
        $actual = (& $git.Source hash-object --no-filters -- $dest).Trim()
        if ($LASTEXITCODE -ne 0 -or $actual -ne $blobs[$rel]) { throw 'Source blob fingerprint mismatch.' }
        Note ('Verified: ' + $rel)
    }
    $top = @(Get-ChildItem -LiteralPath $release -Force)
    $web = @(Get-ChildItem -LiteralPath (Join-Path $release 'kinolab_web') -Force)
    if (@($top | Where-Object PSIsContainer).Count -ne 1 -or $top.Count -ne ($blobs.Count - 2) -or $web.Count -ne 3 -or @($web | Where-Object PSIsContainer).Count) { throw 'Unexpected release file set.' }
    if ($existing) { Note 'Existing complete pinned release verified without rewriting it.' }
    $stage = 'Python runtime inventory'
    $exe = Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1
    # No imported repository modules, no site initialization.
    $info = @(& $exe.Source -I -S -B -c "import sys; print(sys.base_prefix); print(sys.version_info.major,sys.version_info.minor)")
    if ($LASTEXITCODE -ne 0 -or $info.Count -ne 2 -or $info[1] -ne '3 11') { throw 'Expected installed Python 3.11.' }
    Note ('Existing Python base: ' + $info[0])
    Note ('Existing Python executable: ' + $exe.Source)
    Note ('Free disk GB: ' + [math]::Round((Get-PSDrive C).Free/1GB,2))
    Note ('Release: ' + $revision)
    Note 'STATUS: BROKER_RELEASE_STAGED_DISABLED'
    Note 'No code from the release was executed. Account remains disabled.'
    Note 'Effective access tests, a dedicated Python runtime, local configuration, HTTPS and APK remain pending.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    Note ('Error ID: ' + $_.FullyQualifiedErrorId)
    Note ('Script line: ' + $_.InvocationInfo.ScriptLineNumber)
    Note 'Partial release may exist; report before retrying.'
} finally {
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    foreach ($reportLine in $lines) { $combined.Add($reportLine) }
}

    }
    $part = @($combined | Select-Object -Skip $before)
    $ok = $part -contains 'STATUS: BROKER_RELEASE_STAGED_DISABLED'
    $results += 'Stage-KinoLabBrokerRelease.ps1: ' + $ok
    if (-not $ok) { throw 'Release staging failed; broker account not created.' }

    $before = $combined.Count
    & {
# Prepare a disabled non-admin broker identity and private synthetic test area.
# No production credentials, service startup, network rules or production ACL changes.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab\broker'
$runtime = 'C:\KinoLab\runtime'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Broker-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$stage = 'preflight'
$password = $null
$created = $false
$rootCreated = $false
$success = $false
$broker = $null
function PlainDir([string]$path) {
    $i = Get-Item -LiteralPath $path -Force
    if (-not $i.PSIsContainer -or ($i.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected directory type.' }
}
function Set-PrivateDirectory([string]$path,[string]$rights) {
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true,$false)
    $admin = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    $acl.SetOwner($admin)
    foreach ($id in @('S-1-5-18','S-1-5-32-544',$broker.SID.Value)) {
        $identity = New-Object Security.Principal.SecurityIdentifier($id)
        $access = if ($id -eq $broker.SID.Value) { $rights } else { 'FullControl' }
        $rule = New-Object Security.AccessControl.FileSystemAccessRule($identity,$access,'ContainerInherit,ObjectInherit','None','Allow')
        $acl.AddAccessRule($rule)
    }
    # Create with its final DACL, not a temporarily shared inherited DACL.
    [void][IO.Directory]::CreateDirectory($path,$acl)
    PlainDir $path
    $actual = Get-Acl -LiteralPath $path
    $rules = @($actual.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    $expected = @('S-1-5-18','S-1-5-32-544',$broker.SID.Value)
    if (-not $actual.AreAccessRulesProtected -or $rules.Count -ne 3 -or @($rules | Where-Object { $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow' }).Count) { throw 'Unexpected broker directory ACL.' }
    foreach ($id in $expected) {
        if (@($rules | Where-Object { $_.IdentityReference.Value -eq $id }).Count -ne 1) { throw 'Unexpected broker principal.' }
    }
    $owner = $actual.GetOwner([Security.Principal.SecurityIdentifier]).Value
    if ($owner -ne 'S-1-5-32-544') { throw 'Unexpected broker directory owner.' }
    $entry = $rules | Where-Object { $_.IdentityReference.Value -eq $broker.SID.Value }
    $mask = [Security.AccessControl.FileSystemRights]'ChangePermissions,TakeOwnership'
    if ($rights -eq 'ReadAndExecute') { $mask = $mask -bor [Security.AccessControl.FileSystemRights]'WriteData,AppendData,Delete,DeleteSubdirectoriesAndFiles' }
    if ($entry.FileSystemRights -band $mask) { throw 'Broker directory rights too broad.' }
}
try {
    Note 'Kino Lab - prepare disabled private model broker'
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator required.' }
    $lab = Get-LocalUser -Name kinolab
    if ($lab.Enabled) { throw 'Expected disabled Lab account.' }
    $admins = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    if (Get-LocalGroupMember -SID $admins | Where-Object { $_.SID.Value -eq $lab.SID.Value }) { throw 'Unexpected Lab admin membership.' }
    foreach ($dir in @('C:\KinoLab',$runtime,(Join-Path $runtime 'python311'))) { PlainDir $dir }
    $rootAcl = Get-Acl -LiteralPath $runtime
    $expected = @('S-1-5-18','S-1-5-32-544',$lab.SID.Value)
    $rules = @($rootAcl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    if (-not $rootAcl.AreAccessRulesProtected -or $rules.Count -ne 3 -or @($rules | Where-Object { $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow' }).Count) { throw 'Existing Lab runtime isolation not confirmed.' }
    if (Get-LocalUser -Name kinolabbroker -ErrorAction SilentlyContinue) { throw 'Broker account already exists; review before rerun.' }
    if (Test-Path -LiteralPath $root) { throw 'Broker directory already exists; review before rerun.' }
    if (Get-ScheduledTask -TaskName 'KinoLab-Broker-v1' -TaskPath '\' -ErrorAction SilentlyContinue) { throw 'Unexpected existing broker task.' }
    Note 'Creates only a disabled broker account and a private empty directory tree.'
    Note 'No production ACLs are changed. Production access isolation for the new broker remains unverified.'
    # Approval already collected by the outer combined preparation.
    $stage = 'disabled account'
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes); $password = ConvertTo-SecureString (([Convert]::ToBase64String($bytes)) + 'aA1!') -AsPlainText -Force }
    finally { [Array]::Clear($bytes,0,$bytes.Length); $rng.Dispose() }
    $broker = New-LocalUser -Name kinolabbroker -Password $password -Disabled -Description 'Kino Lab dedicated model broker; disabled until reviewed activation'
    $created = $true
    if ((Get-LocalUser -Name kinolabbroker).Enabled -or (Get-LocalGroupMember -SID $admins | Where-Object { $_.SID.Value -eq $broker.SID.Value })) { throw 'Unexpected broker account state.' }
    $users = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-545')
    if (-not (Get-LocalGroupMember -SID $users | Where-Object { $_.SID.Value -eq $broker.SID.Value })) { Add-LocalGroupMember -SID $users -Member $broker }
    $stage = 'private directory creation'
    Set-PrivateDirectory $root 'ReadAndExecute'
    $rootCreated = $true
    foreach ($name in @('code','data','logs')) {
        $rights = if ($name -eq 'code') { 'ReadAndExecute' } else { 'Modify' }
        Set-PrivateDirectory (Join-Path $root $name) $rights
    }
    Note 'Broker root and code: read/execute only for broker.'
    Note 'Broker data and logs: modify for broker only; Lab not granted access.'
    Note 'No credential copied. No Python or broker code executed.'
    Note 'STATUS: BROKER_PREPARED_DISABLED'
    $success = $true
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    Note ('Script line: ' + $_.InvocationInfo.ScriptLineNumber)
    Note 'Review partial account or directory state before retrying.'
} finally {
    if ($password) { $password.Dispose() }
    if ($created) {
        try { Disable-LocalUser -Name kinolabbroker; Note ('Final broker account enabled: ' + (Get-LocalUser -Name kinolabbroker).Enabled) }
        catch { Note 'WARNING: broker account state needs review.' }
    }
    if (-not $success -and $rootCreated) { Note 'New empty directory tree retained for inspection; no automatic deletion.' }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    foreach ($reportLine in $lines) { $combined.Add($reportLine) }
}

    }
    $part = @($combined | Select-Object -Skip $before)
    $ok = $part -contains 'STATUS: BROKER_PREPARED_DISABLED'
    $results += 'Prepare-KinoLabBroker.ps1: ' + $ok

} catch {
    $combined.Add('Combined preparation stopped: ' + $_.Exception.GetType().Name)
} finally {
    $combined.Add('--- Summary ---')
    foreach ($r in $results) { $combined.Add($r) }
    $combined.Add('Live model use remains disabled. No credential copied.')
    $combined | Set-Content -LiteralPath $combinedReport -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $combinedReport + '"')
}
