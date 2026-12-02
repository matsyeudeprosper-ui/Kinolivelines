# Kino Lab - effective access probe under the dedicated Windows identity.
# Only a fixed local diagnostic is executed, not Kino or downloaded runtime code.
# No production writes, permission changes, credential reads or network connections.
# Temporarily enables kinolab with a fresh random password; disables it in finally.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab\runtime'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Isolation-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$stage = 'preflight'
$activated = $false
$process = $null
$password = $null
$probe = $null
$result = $null
$writeProbe = $null
$stdout = $null
$stderr = $null
$outTask = $null
$errTask = $null
try {
    Note 'Kino Lab - effective identity access probe v3'
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator required.' }
    $account = Get-LocalUser -Name kinolab
    if ($account.Enabled) { throw 'Expected disabled Lab account.' }
    $administrators = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    if (Get-LocalGroupMember -SID $administrators | Where-Object { $_.SID -eq $account.SID }) { throw 'Unexpected administrator membership.' }
    $release = Join-Path $root 'release-7e8ed57295a0'
    $data = Join-Path $root 'data'
    foreach ($dir in @('C:\KinoLab',$root,$data,$release)) {
        $i = Get-Item -LiteralPath $dir -Force
        if (-not $i.PSIsContainer -or ($i.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected directory.' }
    }
    $acl = Get-Acl -LiteralPath $root
    if (-not $acl.AreAccessRulesProtected) { throw 'Runtime ACL must be protected.' }
    $rules = @($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    $expected = @('S-1-5-32-544','S-1-5-18',$account.SID.Value)
    if ($rules.Count -ne 3 -or @($rules | Where-Object { $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow' }).Count -ne 0) { throw 'Unexpected runtime ACL.' }
    $lab = $rules | Where-Object { $_.IdentityReference.Value -eq $account.SID.Value }
    $writeMask = [Security.AccessControl.FileSystemRights]'WriteData,AppendData,Delete,DeleteSubdirectoriesAndFiles,ChangePermissions,TakeOwnership'
    if ($lab.FileSystemRights -band $writeMask) { throw 'Runtime code must not be writable by Lab.' }

    $targets = [ordered]@{
        'Production source' = 'C:\Projects\KinoliveLines'
        'Trading source' = 'C:\Projects\MT5-KinoliveTrader'
        'Projects parent' = 'C:\Projects'
        'MT5 terminal data' = 'C:\NestTerminals'
        'Existing Kino world' = 'C:\KinoWorld'
        'Existing internet tools' = 'C:\KinoNet'
        'Production keys directory' = 'C:\ProkNetKeys'
        'Production brain directory' = 'C:\ProkNetBrain'
        'Shared configuration' = 'C:\config'
        'Reverse proxy directory' = 'C:\Caddy'
        'Android directory' = 'C:\Android'
        'Tools directory' = 'C:\tools'
        'Service tools directory' = 'C:\nssm'
        'Administrator profile' = 'C:\Users\Administrator'
        'Cloud provisioning profile' = 'C:\Users\cloudbase-init'
        'Existing Kino secrets directory' = 'C:\ProgramData\kino_secret'
    }
    $existing = @()
    foreach ($label in $targets.Keys) {
        if (Test-Path -LiteralPath $targets[$label] -PathType Container) {
            $existing += @{ Label = $label; Path = $targets[$label] }
        } else { Note ($label + ': not found by Administrator; not tested') }
    }
    # Do not start a second probe if any process from a prior attempt remains.
    $stage = 'check previous Lab processes'
    foreach ($candidate in Get-CimInstance Win32_Process) {
        try {
            $owner = Invoke-CimMethod -InputObject $candidate -MethodName GetOwnerSid -ErrorAction Stop
            if ($owner.ReturnValue -eq 0 -and $owner.Sid -eq $account.SID.Value) {
                throw 'An existing Lab process remains; review before starting a new probe.'
            }
        } catch {
            if ($_.Exception.Message -like 'An existing Lab process remains*') { throw }
        }
    }
    $id = [guid]::NewGuid().ToString('N')
    $probe = Join-Path $root ('access-probe-' + $id + '.ps1')
    $result = Join-Path $data ('access-probe-' + $id + '.json')
    $writeProbe = Join-Path $data ('write-probe-' + $id + '.txt')
    $stdout = Join-Path $root ('probe-stdout-' + $id + '.txt')
    $stderr = Join-Path $root ('probe-stderr-' + $id + '.txt')
    # This fixed diagnostic enumerates at most one directory entry, discards
    # the name, and never opens a production file or writes to production.
    $child = @'
param([string]$OutputPath,[string]$WritePath)
$ErrorActionPreference = 'Stop'
$actual = [Security.Principal.WindowsIdentity]::GetCurrent()
$p = New-Object Security.Principal.WindowsPrincipal($actual)
$r = [ordered]@{
    Sid = $actual.User.Value
    IsAdmin = $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    DataWrite = 'NOT_TESTED'
    CodeWrite = 'NOT_TESTED'
    Checks = @()
}
$targets = ConvertFrom-Json -InputObject '__TARGETS__'
foreach ($target in $targets) {
    $outcome = 'INCONCLUSIVE'
    try {
        $iterator = [IO.Directory]::EnumerateFileSystemEntries($target.Path).GetEnumerator()
        try { [void]$iterator.MoveNext(); $outcome = 'LIST_ALLOWED' }
        finally { $iterator.Dispose() }
    } catch {
        if ($_.Exception -is [UnauthorizedAccessException] -or $_.Exception.InnerException -is [UnauthorizedAccessException]) {
            $outcome = 'LIST_DENIED'
        }
    }
    $r.Checks += @{ Label = $target.Label; Result = $outcome }
}
try {
    [IO.File]::WriteAllText($WritePath, 'Lab diagnostic only')
    if ([IO.File]::ReadAllText($WritePath) -eq 'Lab diagnostic only') { $r.DataWrite = 'ALLOWED' }
    [IO.File]::Delete($WritePath)
} catch { $r.DataWrite = 'FAILED' }
try {
    # Open an existing Lab code file with write access, but write no bytes.
    $f = [IO.File]::Open('C:\KinoLab\runtime\release-7e8ed57295a0\kino_lab_server.py',[IO.FileMode]::Open,[IO.FileAccess]::Write,[IO.FileShare]::ReadWrite)
    $f.Dispose()
    $r.CodeWrite = 'ALLOWED'
} catch {
    if ($_.Exception -is [UnauthorizedAccessException] -or $_.Exception.InnerException -is [UnauthorizedAccessException]) {
        $r.CodeWrite = 'DENIED'
    } else { $r.CodeWrite = 'INCONCLUSIVE' }
}
[IO.File]::WriteAllText($OutputPath, ($r | ConvertTo-Json -Depth 5))
'@
    $targetJson = ConvertTo-Json -InputObject @($existing) -Depth 4 -Compress
    $child = $child.Replace('__TARGETS__', $targetJson.Replace("'","''"))
    [IO.File]::WriteAllText($probe, $child, (New-Object Text.UTF8Encoding($true)))
    $stage = 'temporary test logon'
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
        $password = ConvertTo-SecureString (([Convert]::ToBase64String($bytes)) + 'aA1!') -AsPlainText -Force
    } finally { [Array]::Clear($bytes,0,$bytes.Length); $rng.Dispose() }
    Set-LocalUser -Name kinolab -Password $password
    $activated = $true
    Enable-LocalUser -Name kinolab
    $exe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $childArgs = '-NoLogo -NoProfile -NonInteractive -File "' + $probe + '" -OutputPath "' + $result + '" -WritePath "' + $writeProbe + '"'
    # Process.Start retains the original process handle. Start-Process can
    # return a Process object without an accessible exit code on Windows.
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = $childArgs
    $psi.WorkingDirectory = $data
    $psi.UseShellExecute = $false
    $psi.UserName = 'kinolab'
    $psi.Domain = $env:COMPUTERNAME
    $psi.Password = $password
    $psi.LoadUserProfile = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $process = [System.Diagnostics.Process]::Start($psi)
    if ($null -eq $process) { throw 'Probe launch returned no process.' }
    $handle = $process.Handle
    $outTask = $process.StandardOutput.ReadToEndAsync()
    $errTask = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(45000)) { throw 'Probe timed out.' }
    if ($outTask.Wait(3000)) { [IO.File]::WriteAllText($stdout,$outTask.Result) }
    if ($errTask.Wait(3000)) { [IO.File]::WriteAllText($stderr,$errTask.Result) }
    $exitCode = $process.ExitCode
    Note ('Child exit code: ' + $exitCode)
    Note ('Child result exists: ' + (Test-Path -LiteralPath $result -PathType Leaf))
    if ($null -eq $exitCode) {
        Note 'Exit code unavailable; no successful probe is claimed.'
        throw 'Child exit status unavailable.'
    }
    if ($exitCode -ne 0) { throw 'Probe process failed.' }
    Disable-LocalUser -Name kinolab
    if ((Get-LocalUser -Name kinolab).Enabled) { throw 'Account still enabled.' }
    $stage = 'validate probe report'
    $r = Get-Content -LiteralPath $result -Raw | ConvertFrom-Json
    if ($r.Sid -ne $account.SID.Value -or $r.IsAdmin -ne $false) { throw 'Probe identity mismatch.' }
    $reported = @($r.Checks)
    $labels = @($reported | ForEach-Object { $_.Label })
    if ($reported.Count -ne $existing.Count -or @($labels | Select-Object -Unique).Count -ne $existing.Count -or @($existing | Where-Object { $_.Label -notin $labels }).Count -ne 0) {
        throw 'Incomplete probe result.'
    }
    if (@($reported | Where-Object { $_.Result -notin @('LIST_ALLOWED','LIST_DENIED','INCONCLUSIVE') }).Count -ne 0) { throw 'Unexpected probe result.' }
    Note 'Actual Lab user SID confirmed; non-administrator token.'
    Note ('Lab data write: ' + $r.DataWrite)
    Note ('Lab code write: ' + $r.CodeWrite)
    foreach ($row in $r.Checks) { Note ($row.Label + ': ' + $row.Result) }
    if ($r.DataWrite -ne 'ALLOWED' -or $r.CodeWrite -ne 'DENIED' -or @($r.Checks | Where-Object { $_.Result -ne 'LIST_DENIED' }).Count -ne 0) {
        Note 'STATUS: ISOLATION_GAPS_FOUND'
    } else { Note 'STATUS: DIRECTORY_PROBE_PASSED' }
    Note 'Directory enumeration checks do not prove all child-file, IPC or network access is blocked.'
    Note 'No application code was run. Do not activate Lab yet.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    Note ('Error ID: ' + $_.FullyQualifiedErrorId)
    Note ('Script line: ' + $_.InvocationInfo.ScriptLineNumber)
} finally {
    if ($process) {
        try {
            if (-not $process.HasExited) { $process.Kill(); $process.WaitForExit() }
        } catch { Note 'WARNING: could not confirm probe termination.' }
        $process.Dispose()
    }
    if ($activated) {
        try {
            Disable-LocalUser -Name kinolab -ErrorAction Stop
            Note ('Final account enabled: ' + (Get-LocalUser -Name kinolab).Enabled)
        } catch { Note 'WARNING: could not verify account disabled. Disable kinolab manually before proceeding.' }
    }
    if ($password) { $password.Dispose() }
    foreach ($stream in @($stderr,$stdout)) {
        if ($stream -and (Test-Path -LiteralPath $stream -PathType Leaf)) {
            try {
                $item = Get-Item -LiteralPath $stream -Force
                if (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                    $detail = @(Get-Content -LiteralPath $stream -TotalCount 20)
                    if ($detail.Count) {
                        Note ('Child diagnostic: ' + $item.Name.Split('-')[1])
                        foreach ($line in $detail) { Note ($line.Substring(0,[Math]::Min(400,$line.Length))) }
                    }
                }
            } catch { Note 'Child diagnostic could not be collected.' }
        }
    }
    foreach ($file in @($probe,$result,$writeProbe,$stdout,$stderr)) {
        if ($file -and (Test-Path -LiteralPath $file -PathType Leaf)) {
            Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
        }
    }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
