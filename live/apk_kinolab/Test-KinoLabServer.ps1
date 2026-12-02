# Kino Lab - restricted runtime end-to-end smoke test.
# No production service changes, no provider credentials or paid inference.
# Temporary account enablement; kill the test server and disable the account in cleanup.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab\runtime'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Smoke-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$stage = 'preflight'
$process = $null
$password = $null
$enabled = $false
$probe = $null
$tokenFile = $null
$listener4 = $null
$listener6 = $null
$outTask = $null
$errTask = $null
$blobs = [ordered]@{
    'kino_one.py' = '2942a955788ef1ec2796ae0dcfaed78f4670b59a'
    'kino_places.py' = '07a4e968766554c8b673be02d6c1d985fcd9f5f1'
    'kino_read.py' = 'edfae5a5c1b65c9b3c9f4a67e442f7866b3e1fbb'
    'kino_lab_dialogue.py' = '8c4ed9453376d96dcaeb074525a6dc5d5bbfd951'
    'kino_lab_server.py' = '39239bbe2e82a903130631ccfdad0055c2f4a08f'
    'kino_lab_model.py' = 'cfee691a579722d7def75b91a1a238ea769fa8ac'
    'kino_lab_launcher.py' = '6a4113f4ba4180c40fcb4d1453130e3dc46a8ec4'
    'kino_lab_assets.py' = '865f658743f545b8ee7ef8012ca29467e477a776'
    'kinolab_web/index.html' = 'b731c584b6cdfa88894248c3f9427fe6a1fc0f9f'
    'kinolab_web/lab.css' = '06068557ed07790bc2c7bd5d8c619b5d2ebc88be'
    'kinolab_web/lab.js' = '74cc615c96c212f66b51f9b76aa85cdf5b709430'
}
try {
    Note 'Kino Lab - corrected identity and restricted server smoke v2'
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator required.' }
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
    $release = Join-Path $root 'release-c3e9ca66f4ea'
    $data = Join-Path $root 'data'
    $pythonDir = Join-Path $root 'python311'
    $python = Join-Path $pythonDir 'python.exe'
    $oldRelease = Join-Path $root 'release-7e8ed57295a0'
    $expected = @('S-1-5-32-544','S-1-5-18',$sid)
    $mask = [Security.AccessControl.FileSystemRights]'WriteData,AppendData,Delete,DeleteSubdirectoriesAndFiles,ChangePermissions,TakeOwnership'
    foreach ($dir in @('C:\KinoLab',$root,$oldRelease,$data,$pythonDir,(Join-Path $oldRelease 'kinolab_web'))) {
        $i = Get-Item -LiteralPath $dir -Force
        if (-not $i.PSIsContainer -or ($i.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected linked directory.' }
        if ($dir -ne 'C:\KinoLab') {
            $acl = Get-Acl -LiteralPath $dir
            $rules = @($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
            if ($rules.Count -ne 3 -or @($rules | Where-Object { $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow' }).Count -ne 0) { throw 'Unexpected directory ACL.' }
            $lab = @($rules | Where-Object { $_.IdentityReference.Value -eq $sid })
            if ($lab.Count -ne 1 -or ($dir -ne $data -and ($lab[0].FileSystemRights -band $mask))) { throw 'Unexpected Lab write access.' }
        }
    }
    $git = (Get-Command git -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    # Verify the original release before constructing a new version.
    $stage = 'verify original release'
    foreach ($rel in $blobs.Keys) {
        $p = Join-Path $oldRelease $rel
        $item = Get-Item -LiteralPath $p -Force
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected original file.' }
        $wanted = if ($rel -eq 'kino_lab_launcher.py') { '0f6d2a204d7d795f6dea323c2267d00d903d5477' } else { $blobs[$rel] }
        $actual = (& $git hash-object --no-filters -- $p).Trim()
        if ($LASTEXITCODE -ne 0 -or $actual -ne $wanted) { throw 'Original release fingerprint mismatch.' }
    }
    if (Test-Path -LiteralPath $release) { throw 'New release directory already exists; review before retrying.' }
    Note 'This installs a separate corrected release, preserving the original, and starts a temporary synthetic server. It attempts a TLS handshake to api.anthropic.com without credentials or inference.'
    if ((Read-Host 'Type TEST to install the correction and run the temporary test') -cne 'TEST') { Note 'STATUS: CANCELLED'; return }
    $stage = 'install corrected launcher'
    New-Item -ItemType Directory -Path $release | Out-Null
    New-Item -ItemType Directory -Path (Join-Path $release 'kinolab_web') | Out-Null
    foreach ($dir in @($release,(Join-Path $release 'kinolab_web'))) {
        $acl = Get-Acl -LiteralPath $dir
        $rules = @($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
        $lab = @($rules | Where-Object { $_.IdentityReference.Value -eq $sid })
        if ($rules.Count -ne 3 -or @($rules | Where-Object { $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow' }).Count -ne 0 -or $lab.Count -ne 1 -or ($lab[0].FileSystemRights -band $mask)) { throw 'Unexpected new release ACL.' }
    }
    foreach ($rel in $blobs.Keys) {
        $dest = Join-Path $release $rel
        if ($rel -eq 'kino_lab_launcher.py') {
            Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/matsyeudeprosper-ui/Kinolivelines/c3e9ca66f4eab60aed1dac3457286b52e2212521/live/robots/kino_lab_launcher.py' -OutFile $dest -TimeoutSec 45
        } else {
            Copy-Item -LiteralPath (Join-Path $oldRelease $rel) -Destination $dest
        }
    }
    $stage = 'verify corrected release'
    foreach ($rel in $blobs.Keys) {
        $p = Join-Path $release $rel
        $item = Get-Item -LiteralPath $p -Force
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected release file.' }
        $actual = (& $git hash-object --no-filters -- $p).Trim()
        if ($LASTEXITCODE -ne 0 -or $actual -ne $blobs[$rel]) { throw 'Release fingerprint mismatch.' }
    }
    $actualFiles = @(Get-ChildItem -LiteralPath $release -File -Recurse -Force)
    if ($actualFiles.Count -ne $blobs.Count) { throw 'Unexpected extra release files.' }
    Note 'Pinned Lab source files verified.'
    foreach ($scope in @('private-v4','private-v6','local-subnet')) {
        $rule = Get-NetFirewallRule -Name ('KinoLab-PrivateNetwork-v2-' + $scope) -PolicyStore ActiveStore
        if ($rule.Enabled -ne 'True' -or $rule.Action -ne 'Block' -or $rule.Direction -ne 'Outbound' -or ($rule | Get-NetFirewallSecurityFilter).LocalUser -notlike ('*' + $sid + '*')) { throw 'Expected Lab network rule missing.' }
    }
    if (@(Get-NetFirewallProfile -PolicyStore ActiveStore | Where-Object { $_.Enabled -ne 'True' }).Count) { throw 'Firewall profile disabled.' }
    if (Get-NetTCPConnection -State Listen -LocalPort 18787 -ErrorAction SilentlyContinue) { throw 'Lab port occupied.' }
    Note 'Required Lab firewall rules present.'
    Note 'This starts a temporary loopback-only Lab server using synthetic replies.'
    Note 'It also attempts a TLS handshake to api.anthropic.com:443 without credentials or inference.'
    $stage = 'prepare synthetic listeners and test launcher'
    $listener4 = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback,0)
    $listener4.Start()
    $listener6 = New-Object Net.Sockets.TcpListener([Net.IPAddress]::IPv6Loopback,0)
    $listener6.Start()
    $id = [guid]::NewGuid().ToString('N')
    $probe = Join-Path $root ('server-smoke-' + $id + '.py')
    $tokenFile = Join-Path $root ('server-smoke-' + $id + '.token')
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
        $token = ([BitConverter]::ToString($bytes)).Replace('-','').ToLowerInvariant()
        $rng.GetBytes($bytes)
        $password = ConvertTo-SecureString (([Convert]::ToBase64String($bytes)) + 'aA1!') -AsPlainText -Force
    } finally { [Array]::Clear($bytes,0,$bytes.Length); $rng.Dispose() }
    [IO.File]::WriteAllText($tokenFile,$token)
    $child = @'
import pathlib, socket, ssl, sys
root = pathlib.Path(r"C:\KinoLab\runtime")
release = root / "release-c3e9ca66f4ea"
sys.path.insert(0, str(release))
from kino_lab_launcher import require_windows_lab
from kino_lab_server import create_server
require_windows_lab()
print("IDENTITY_OK", flush=True)
for host, port in (("127.0.0.1", int(sys.argv[2])), ("::1", int(sys.argv[3]))):
    try:
        with socket.create_connection((host, port), timeout=3):
            raise RuntimeError("Unexpected loopback connection")
    except OSError as e:
        if getattr(e, "winerror", None) != 10013 and e.errno != 10013:
            raise RuntimeError("Loopback block not confirmed") from e
    print("LOOPBACK_DENIED", flush=True)
try:
    with socket.create_connection(("api.anthropic.com",443),timeout=7) as tcp:
        with ssl.create_default_context().wrap_socket(tcp,server_hostname="api.anthropic.com"):
            pass
    print("PROVIDER_TLS_OK",flush=True)
except Exception as e:
    print("PROVIDER_TLS_UNVERIFIED:"+type(e).__name__,flush=True)
token = pathlib.Path(sys.argv[1]).read_text(encoding="ascii")
with create_server(token, lambda *_: "Synthetic Lab response", port=18787) as http:
    print("SERVER_READY",flush=True)
    http.serve_forever()
'@
    [IO.File]::WriteAllText($probe,$child,(New-Object Text.UTF8Encoding($false)))
    $stage = 'run temporary restricted server'
    Set-LocalUser -Name kinolab -Password $password
    $enabled = $true
    Enable-LocalUser -Name kinolab
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $python
    $psi.Arguments = '-I -S -B "' + $probe + '" "' + $tokenFile + '" ' + $listener4.LocalEndpoint.Port + ' ' + $listener6.LocalEndpoint.Port
    $psi.WorkingDirectory = $data
    $psi.UseShellExecute = $false
    $psi.UserName = 'kinolab'
    $psi.Domain = $env:COMPUTERNAME
    $psi.Password = $password
    $psi.LoadUserProfile = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $psi.EnvironmentVariables.Clear()
    $psi.EnvironmentVariables['SystemRoot'] = $env:SystemRoot
    $psi.EnvironmentVariables['WINDIR'] = $env:SystemRoot
    $psi.EnvironmentVariables['PATH'] = $pythonDir + ';' + (Join-Path $env:SystemRoot 'System32')
    $psi.EnvironmentVariables['TEMP'] = $data
    $psi.EnvironmentVariables['TMP'] = $data
    $process = [Diagnostics.Process]::Start($psi)
    $handle = $process.Handle
    $outTask = $process.StandardOutput.ReadToEndAsync()
    $errTask = $process.StandardError.ReadToEndAsync()
    $stage = 'check HTTP from administrator'
    $headers = @{ Authorization = 'Bearer ' + $token }
    $health = $null
    for ($i=0; $i -lt 30; $i++) {
        if ($process.HasExited) { throw 'Temporary server exited before health check.' }
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:18787/health' -Headers $headers -TimeoutSec 2
            break
        } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $health -or $health.ok -ne $true -or $health.production_actions -ne $false -or $health.mode -ne 'lab_dialogue') { throw 'Authenticated health check failed.' }
    $bound = @(Get-NetTCPConnection -State Listen -LocalPort 18787)
    if ($bound.Count -ne 1 -or $bound[0].LocalAddress -ne '127.0.0.1' -or $bound[0].OwningProcess -ne $process.Id) { throw 'Unexpected listener.' }
    Note 'Authenticated health and actual loopback-only listener verified.'
    $reply = Invoke-RestMethod -Uri 'http://127.0.0.1:18787/api/chat' -Method Post -Headers $headers -ContentType 'application/json' -Body '{"message":"synthetic smoke"}' -TimeoutSec 5
    if ($reply.reply -ne 'Synthetic Lab response' -or $reply.external_actions -ne 0) { throw 'Unexpected synthetic reply.' }
    Note 'Synthetic end-to-end chat passed.'
    $page = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:18787/kinochat?v=1' -TimeoutSec 5
    if ($page.StatusCode -ne 200 -or $page.Content -notmatch 'Kino Lab') { throw 'Lab chat shell unavailable.' }
    Note 'Lab browser interface served.'
    $process.Kill()
    $process.WaitForExit()
    if (-not $outTask.Wait(3000)) { throw 'Probe output unavailable.' }
    $output = $outTask.Result
    if ($output -notmatch '(?m)^IDENTITY_OK\r?$' -or @($output -split '\r?\n' | Where-Object { $_ -eq 'LOOPBACK_DENIED' }).Count -ne 2 -or $output -notmatch '(?m)^SERVER_READY\r?$') { throw 'Incomplete probe evidence.' }
    Note 'Actual Lab launcher identity and both loopback denials verified.'
    if ($output -match '(?m)^PROVIDER_TLS_OK\r?$') {
        Note 'Claude TLS handshake passed; no API credential used.'
        Note 'STATUS: RESTRICTED_SERVER_SMOKE_PASSED'
    } else {
        Note 'Claude TLS handshake not verified.'
        Note 'STATUS: SERVER_SMOKE_PASSED_PROVIDER_REVIEW'
    }
    Note 'No permanent server or public HTTPS endpoint started. Private-address/IPC coverage and real model setup still require review.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    Note ('Error ID: ' + $_.FullyQualifiedErrorId)
    Note ('Script line: ' + $_.InvocationInfo.ScriptLineNumber)
} finally {
    if ($process) {
        try {
            if (-not $process.HasExited) { $process.Kill(); $process.WaitForExit() }
            if ($errTask -and $errTask.Wait(3000) -and $errTask.Result) {
                Note ('Child diagnostic: ' + $errTask.Result.Substring(0,[Math]::Min(800,$errTask.Result.Length)))
            }
        } catch { Note 'WARNING: test server termination not verified.' }
        $process.Dispose()
    }
    if ($listener4) { $listener4.Stop() }
    if ($listener6) { $listener6.Stop() }
    if ($enabled) {
        try { Disable-LocalUser -Name kinolab -ErrorAction Stop } catch { Note 'WARNING: disable kinolab manually.' }
    }
    try { Note ('Final account enabled: ' + (Get-LocalUser -Name kinolab).Enabled) } catch { Note 'Account state not verified.' }
    if ($password) { $password.Dispose() }
    foreach ($file in @($probe,$tokenFile)) {
        if ($file -and (Test-Path -LiteralPath $file -PathType Leaf)) { Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue }
    }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
