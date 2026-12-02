# Kino Lab runtime preparation. No live server, API key, production service restart,
# global firewall policy change or auto-deployment installation.
# Adds only user-scoped network restrictions after local confirmation.
# Run from the actual downloaded file in elevated Windows PowerShell.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab\runtime'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Runtime-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$stage = 'preflight'
$process = $null
$password = $null
$listener = $null
$probe = $null
$result = $null
$enabled = $false
$fwName = 'KinoLab-PrivateNetwork-v1'
$wfpName = 'KinoLab - no local services v1'
try {
    Note 'Kino Lab - resume runtime network preparation v2'
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator required.' }
    $account = Get-LocalUser -Name kinolab
    if ($account.Enabled) { throw 'Expected disabled Lab account.' }
    $sid = $account.SID.Value
    $administrators = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    if (Get-LocalGroupMember -SID $administrators | Where-Object { $_.SID.Value -eq $sid }) { throw 'Lab must not be administrator.' }
    foreach ($candidate in Get-CimInstance Win32_Process) {
        $owner = $null
        try { $owner = Invoke-CimMethod -InputObject $candidate -MethodName GetOwnerSid -ErrorAction Stop } catch { }
        if ($owner -and $owner.ReturnValue -eq 0 -and $owner.Sid -eq $sid) { throw 'Existing Lab process; review before proceeding.' }
    }
    $data = Join-Path $root 'data'
    $release = Join-Path $root 'release-7e8ed57295a0'
    $pythonDir = Join-Path $root 'python311'
    $netDir = Join-Path $root 'network-setup'
    foreach ($dir in @('C:\KinoLab',$root,$data,$release)) {
        $item = Get-Item -LiteralPath $dir -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected linked directory.' }
    }
    $acl = Get-Acl -LiteralPath $root
    $rules = @($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    $expected = @('S-1-5-32-544','S-1-5-18',$sid)
    if (-not $acl.AreAccessRulesProtected -or $rules.Count -ne 3 -or @($rules | Where-Object { $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow' }).Count -ne 0) { throw 'Unexpected runtime permissions.' }
    $mask = [Security.AccessControl.FileSystemRights]'WriteData,AppendData,Delete,DeleteSubdirectoriesAndFiles,ChangePermissions,TakeOwnership'
    if (($rules | Where-Object {$_.IdentityReference.Value -eq $sid}).FileSystemRights -band $mask) { throw 'Lab can write runtime root.' }
    if (@(Get-NetFirewallProfile -PolicyStore ActiveStore).Count -ne 3) { throw 'Firewall profile inventory incomplete.' }
    if ((Get-PSDrive C).Free -lt 8GB) { throw 'Less than 8 GB free.' }
    foreach ($dir in @($pythonDir,$netDir)) {
        $item = Get-Item -LiteralPath $dir -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Existing preparation directory missing or linked.' }
    }
    if (Get-NetFirewallRule -Name $fwName -ErrorAction SilentlyContinue) { throw 'Lab firewall rule already exists; review before retrying.' }
    if (@(Get-NetFirewallProfile -PolicyStore ActiveStore | Where-Object { $_.Enabled -ne 'True' }).Count) { throw 'Firewall is not enabled on all profiles.' }
    $adminPython = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    $base = (@(& $adminPython -I -S -B -c 'import sys; print(sys.base_prefix); print(sys.version_info.major,sys.version_info.minor)'))
    if ($LASTEXITCODE -ne 0 -or $base.Count -ne 2 -or $base[1] -ne '3 11') { throw 'Python 3.11 required.' }
    $src = $base[0]
    if (-not [IO.Path]::IsPathRooted($src) -or -not (Test-Path -LiteralPath (Join-Path $src 'python.exe')) -or -not (Test-Path -LiteralPath (Join-Path $src 'Lib\os.py'))) { throw 'Unexpected Python base installation.' }
    if ((Get-Item -LiteralPath $src -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Linked Python installation requires review.' }
    $git = (Get-Command git -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    Note 'This recovery reuses the installed Python and existing WFP filters; adds Lab-only firewall rules and runs an offline test.'
    Note 'No real API calls or application service startup.'
    if ((Read-Host 'Type RESUME to approve this step') -cne 'RESUME') { Note 'STATUS: CANCELLED'; return }
    $stage = 'verify existing dedicated Python'
    $labPython = Join-Path $pythonDir 'python.exe'
    if (-not (Test-Path -LiteralPath $labPython -PathType Leaf)) { throw 'Dedicated Python executable missing.' }
    $pyacl = Get-Acl -LiteralPath $pythonDir
    $pyrules = @($pyacl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    if ($pyrules.Count -ne 3 -or @($pyrules | Where-Object { $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow' }).Count -ne 0 -or (($pyrules | Where-Object {$_.IdentityReference.Value -eq $sid}).FileSystemRights -band $mask)) { throw 'Dedicated Python permissions unexpected.' }
    Note 'Existing dedicated Python directory verified.'
    $stage = 'pinned network helper'
    $helper = Join-Path $netDir 'kino_loopback_block.py'
    $actual = (& $git hash-object --no-filters -- $helper).Trim()
    if ($LASTEXITCODE -ne 0 -or $actual -ne 'f8db2cb98d373e66dd37e30947d0f59754a41b91') { throw 'Network helper fingerprint mismatch.' }
    # Reuse the reviewed existing Kino WFP implementation, for a different SID
    # and filter name. Only this pinned helper runs as administrator.
    $wrapper = @'
import runpy, sys
m = runpy.run_path(sys.argv[1])
name = "KinoLab - no local services v1"
if m["_sid"]("kinolab") != sys.argv[2]:
    raise RuntimeError("SID mismatch")
rows = m["_ours"](None, name)
if len(rows) != 2 or not all(row[0] for row in rows) or len({row[1] for row in rows}) != 2:
    raise RuntimeError("Expected two existing distinct Lab WFP filters; do not reinstall")
print("Existing Lab WFP filters found")
'@
    $wrapperFile = Join-Path $netDir 'verify_lab_loopback_v2.py'
    [IO.File]::WriteAllText($wrapperFile,$wrapper,(New-Object Text.UTF8Encoding($false)))
    $oldTemp = $env:TEMP
    $oldTmp = $env:TMP
    try {
        $env:TEMP = $netDir
        $env:TMP = $netDir
        & $adminPython -I -S -B $wrapperFile $helper $sid
        if ($LASTEXITCODE -ne 0) { throw 'WFP setup stopped; partial filters may exist.' }
    } finally { $env:TEMP = $oldTemp; $env:TMP = $oldTmp }
    Note 'Existing Lab loopback filters located; effective probe still required.'
    $stage = 'private and host network restrictions'
    # Use unicast subnet scopes supported by Windows. Loopback is handled
    # by the existing WFP filters, not the firewall address list.
    $scopes = @(
        @{Label='private-v4'; Addresses=@('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','100.64.0.0/10','169.254.0.0/16')},
        @{Label='private-v6'; Addresses=@('fc00::/7','fe80::/10')},
        @{Label='local-subnet'; Addresses=@('LocalSubnet')}
    )
    $hosts = @()
    foreach ($row in Get-NetIPAddress -ErrorAction Stop) {
        $ip = $null
        if (-not [Net.IPAddress]::TryParse(([string]$row.IPAddress -split '%')[0],[ref]$ip)) { throw 'Invalid host IP inventory.' }
        if ([Net.IPAddress]::IsLoopback($ip) -or $ip.Equals([Net.IPAddress]::Any) -or $ip.Equals([Net.IPAddress]::IPv6Any) -or $ip.IsIPv6Multicast -or $ip.IsIPv6LinkLocal) { continue }
        $bytes = $ip.GetAddressBytes()
        if ($ip.AddressFamily -eq [Net.Sockets.AddressFamily]::InterNetwork -and ($bytes[0] -eq 0 -or $bytes[0] -ge 224)) { continue }
        $hosts += $ip.ToString()
    }
    $hosts = @($hosts | Sort-Object -Unique)
    if ($hosts.Count) { $scopes += @{Label='host-unicast'; Addresses=$hosts} }
    $created = @()
    try {
        foreach ($scope in $scopes) {
            $name = 'KinoLab-PrivateNetwork-v2-' + $scope.Label
            if (Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue) { throw 'Existing v2 rule; review before retrying.' }
        }
        foreach ($scope in $scopes) {
            $name = 'KinoLab-PrivateNetwork-v2-' + $scope.Label
            $stage = 'firewall scope ' + $scope.Label
            $rule = New-NetFirewallRule -Name $name -DisplayName ('KinoLab block ' + $scope.Label) -Direction Outbound -Action Block -Profile Any -Enabled True -LocalUser ('D:(A;;CC;;;' + $sid + ')') -RemoteAddress $scope.Addresses
            $created += $name
            $active = Get-NetFirewallRule -Name $name -PolicyStore ActiveStore
            if ($active.Enabled -ne 'True' -or $active.Direction -ne 'Outbound' -or $active.Action -ne 'Block') { throw 'Lab firewall rule not active.' }
            $security = $active | Get-NetFirewallSecurityFilter
            if ($security.LocalUser -notlike ('*' + $sid + '*')) { throw 'Lab firewall user condition not verified.' }
            $addresses = @($active | Get-NetFirewallAddressFilter | Select-Object -ExpandProperty RemoteAddress)
            if (-not $addresses.Count -or 'Any' -in $addresses) { throw 'Lab firewall address condition unexpected.' }
            Note ('Lab-only firewall scope active: ' + $scope.Label)
        }
    } catch {
        foreach ($name in $created) {
            try { Remove-NetFirewallRule -Name $name -ErrorAction Stop; Note ('Rolled back newly created rule: ' + $name) }
            catch { Note ('Rollback failed for new rule: ' + $name) }
        }
        throw
    }
    $stage = 'effective offline probe'
    # Test a synthetic loopback listener. No connection to a production service.
    $listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback,0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $id = [guid]::NewGuid().ToString('N')
    $probe = Join-Path $root ('runtime-probe-' + $id + '.ps1')
    $result = Join-Path $data ('runtime-probe-' + $id + '.json')
    $child = @'
param([string]$OutputPath,[int]$Port)
$ErrorActionPreference = 'Stop'
$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$r = [ordered]@{ Sid=$id.User.Value; Python=$false; Loopback='UNKNOWN'; FileChecks=@() }
$py = 'C:\KinoLab\runtime\python311\python.exe'
& $py -I -S -B -c "import ssl,sqlite3,json,zoneinfo; print('LAB_PYTHON_OK')"
$r.Python = ($LASTEXITCODE -eq 0)
$client = New-Object Net.Sockets.TcpClient
try {
    $client.Connect('127.0.0.1',$Port)
    $r.Loopback = 'ALLOWED'
} catch {
    $e = $_.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    if ($e -is [Net.Sockets.SocketException]) { $r.Loopback = $e.SocketErrorCode.ToString() }
} finally { $client.Dispose() }
$checks = [ordered]@{
    'Production server source' = 'C:\Projects\KinoliveLines\live\owl_app_server.py'
    'Production cognitive source' = 'C:\Projects\KinoliveLines\live\robots\kino_core.py'
    'Existing credential file' = 'C:\ProgramData\kino_secret\pw.txt'
    'Existing network credential file' = 'C:\ProgramData\kino_secret\net_pw.txt'
}
foreach ($label in $checks.Keys) {
    $status = 'INCONCLUSIVE'
    try {
        # Request an open handle only; read no bytes and write nothing.
        $f = [IO.File]::Open($checks[$label],[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
        $f.Dispose()
        $status = 'OPEN_ALLOWED'
    } catch {
        if ($_.Exception -is [UnauthorizedAccessException] -or $_.Exception.InnerException -is [UnauthorizedAccessException]) { $status = 'OPEN_DENIED' }
    }
    $r.FileChecks += @{ Label=$label; Status=$status }
}
[IO.File]::WriteAllText($OutputPath,($r | ConvertTo-Json -Depth 4))
'@
    [IO.File]::WriteAllText($probe,$child,(New-Object Text.UTF8Encoding($true)))
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes); $password = ConvertTo-SecureString (([Convert]::ToBase64String($bytes)) + 'aA1!') -AsPlainText -Force }
    finally { [Array]::Clear($bytes,0,$bytes.Length); $rng.Dispose() }
    Set-LocalUser -Name kinolab -Password $password
    $enabled = $true
    Enable-LocalUser -Name kinolab
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $psi.Arguments = '-NoLogo -NoProfile -NonInteractive -File "' + $probe + '" -OutputPath "' + $result + '" -Port ' + $port
    $psi.WorkingDirectory = $data
    $psi.UseShellExecute = $false
    $psi.UserName = 'kinolab'
    $psi.Domain = $env:COMPUTERNAME
    $psi.Password = $password
    $psi.LoadUserProfile = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $process = [Diagnostics.Process]::Start($psi)
    $handle = $process.Handle
    $outTask = $process.StandardOutput.ReadToEndAsync()
    $errTask = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(45000)) { throw 'Runtime probe timed out.' }
    Note ('Probe exit code: ' + $process.ExitCode)
    if ($process.ExitCode -ne 0) {
        if ($errTask.Wait(3000)) { Note ('Probe error: ' + $errTask.Result.Substring(0,[Math]::Min(500,$errTask.Result.Length))) }
        throw 'Runtime probe failed.'
    }
    Disable-LocalUser -Name kinolab
    $r = Get-Content -LiteralPath $result -Raw | ConvertFrom-Json
    if ($r.Sid -ne $sid) { throw 'Probe identity mismatch.' }
    Note ('Dedicated Python imports: ' + $r.Python)
    Note ('Synthetic loopback connect: ' + $r.Loopback)
    foreach ($row in $r.FileChecks) { Note ($row.Label + ': ' + $row.Status) }
    if ($r.Python -ne $true -or $r.Loopback -ne 'AccessDenied' -or @($r.FileChecks).Count -ne 4 -or @($r.FileChecks | Where-Object { $_.Status -ne 'OPEN_DENIED' }).Count -ne 0) {
        Note 'STATUS: REVIEW_REQUIRED'
    } else {
        Note 'STATUS: RUNTIME_AND_LOOPBACK_PROBE_PASSED'
    }
    Note 'No live application started. IPv6 and private-address effective tests, other special-use ranges, protected descendants, IPC, API setup and HTTPS remain to be verified.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.Message)
    Note ('Stage: ' + $stage)
    Note ('Error ID: ' + $_.FullyQualifiedErrorId)
    Note ('Script line: ' + $_.InvocationInfo.ScriptLineNumber)
    Note 'Partial Lab-only preparation may exist. Report before retrying.'
} finally {
    if ($process) {
        try { if (-not $process.HasExited) { $process.Kill(); $process.WaitForExit() } } catch { Note 'WARNING: probe termination not verified.' }
        $process.Dispose()
    }
    if ($listener) { $listener.Stop() }
    if ($enabled) {
        try { Disable-LocalUser -Name kinolab -ErrorAction Stop } catch { Note 'WARNING: disable kinolab manually.' }
    }
    try { Note ('Final account enabled: ' + (Get-LocalUser -Name kinolab).Enabled) } catch { Note 'Account state not verified.' }
    if ($password) { $password.Dispose() }
    foreach ($file in @($probe,$result)) {
        if ($file -and (Test-Path -LiteralPath $file -PathType Leaf)) { Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue }
    }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
