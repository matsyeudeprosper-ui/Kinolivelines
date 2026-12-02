# Kino Lab: permanent LOCAL dialogue server, only after successful smoke test.
# No production task changes, no public proxy/DNS, no real model call in setup.
# Owner supplies a dedicated, provider-budget-limited API key locally.
# This is not an unrestricted sandbox or an automatic code updater.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab\runtime'
$taskName = 'KinoLab-Dialogue-v1'
$release = Join-Path $root 'release-c3e9ca66f4ea'
$pythonDir = Join-Path $root 'python311'
$python = Join-Path $pythonDir 'python.exe'
$data = Join-Path $root 'data'
$config = Join-Path $root 'config.json'
$entry = Join-Path $root 'start-lab-v1.py'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Activation-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$stage = 'preflight'
$activated = $false
$registered = $false
$success = $false
$secret = $null
$password = $null
$apiKey = $null
$plainPassword = $null
$createdFiles = @()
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
function To-Plain([Security.SecureString]$s) {
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}
function Assert-LabReadOnly([string]$path) {
    $item = Get-Item -LiteralPath $path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected linked runtime path.' }
    $acl = Get-Acl -LiteralPath $path
    $rules = @($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    $lab = @($rules | Where-Object { $_.IdentityReference.Value -eq $sid })
    if ($rules.Count -ne 3 -or $lab.Count -ne 1 -or @($rules | Where-Object {
        $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow'
    }).Count -ne 0 -or ($lab[0].FileSystemRights -band $mask)) { throw 'Unexpected runtime ACL.' }
}
try {
    Note 'Kino Lab - local permanent dialogue service'
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator required.' }
    $account = Get-LocalUser -Name kinolab
    if ($account.Enabled) { throw 'Expected disabled Lab account.' }
    $sid = $account.SID.Value
    $admins = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    if (Get-LocalGroupMember -SID $admins | Where-Object { $_.SID.Value -eq $sid }) { throw 'Unexpected admin membership.' }
    $expected = @('S-1-5-32-544','S-1-5-18',$sid)
    $mask = [Security.AccessControl.FileSystemRights]'WriteData,AppendData,Delete,DeleteSubdirectoriesAndFiles,ChangePermissions,TakeOwnership'
    foreach ($path in @('C:\KinoLab',$root,$data,$release,$pythonDir,(Join-Path $release 'kinolab_web'))) {
        $item = Get-Item -LiteralPath $path -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected runtime directory.' }
    }
    foreach ($path in @($root,$release,$pythonDir,(Join-Path $release 'kinolab_web'),$python)) { Assert-LabReadOnly $path }
    if (-not (Get-Acl -LiteralPath $root).AreAccessRulesProtected) { throw 'Runtime root must have protected ACL.' }
    $dataAcl = Get-Acl -LiteralPath $data
    $dataRules = @($dataAcl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    if (-not $dataAcl.AreAccessRulesProtected -or $dataRules.Count -ne 3 -or @($dataRules | Where-Object {
        $_.IdentityReference.Value -notin $expected -or $_.AccessControlType -ne 'Allow'
    }).Count -ne 0) { throw 'Unexpected data ACL.' }
    if ((Get-PSDrive C).Free -lt 4GB) { throw 'Less than 4 GB disk free.' }
    if (Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue) { throw 'Lab task already exists; review before retrying.' }
    foreach ($path in @($config,$entry)) { if (Test-Path -LiteralPath $path) { throw 'Existing Lab configuration or entry point; review before retrying.' } }
    foreach ($candidate in Get-CimInstance Win32_Process) {
        $owner = $null
        try { $owner = Invoke-CimMethod -InputObject $candidate -MethodName GetOwnerSid -ErrorAction Stop } catch { }
        if ($owner -and $owner.ReturnValue -eq 0 -and $owner.Sid -eq $sid) { throw 'Existing Lab process; review before proceeding.' }
    }
    if (Get-NetTCPConnection -State Listen -LocalPort 18787 -ErrorAction SilentlyContinue) { throw 'Lab port occupied.' }
    $git = (Get-Command git -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    foreach ($rel in $blobs.Keys) {
        $path = Join-Path $release $rel
        Assert-LabReadOnly $path
        $actual = (& $git hash-object --no-filters -- $path).Trim()
        if ($LASTEXITCODE -ne 0 -or $actual -ne $blobs[$rel]) { throw 'Release fingerprint mismatch.' }
    }
    if (@(Get-ChildItem -LiteralPath $release -File -Recurse -Force).Count -ne $blobs.Count) { throw 'Unexpected additional source files.' }
    foreach ($scope in @('private-v4','private-v6','local-subnet','host-unicast')) {
        $rule = Get-NetFirewallRule -Name ('KinoLab-PrivateNetwork-v2-' + $scope) -PolicyStore ActiveStore
        if ($rule.Enabled -ne 'True' -or $rule.Action -ne 'Block' -or $rule.Direction -ne 'Outbound' -or ($rule | Get-NetFirewallSecurityFilter).LocalUser -notlike ('*' + $sid + '*')) { throw 'Expected Lab network rule missing.' }
    }
    if (@(Get-NetFirewallProfile -PolicyStore ActiveStore | Where-Object { $_.Enabled -ne 'True' }).Count) { throw 'Firewall profile disabled.' }
    # The successful restricted-server smoke on this VPS is a prerequisite.
    # Require the owner to acknowledge that report and the residual limitations.
    Note 'Pinned corrected release and expected firewall rules verified.'
    Note 'This configures a permanent LOCAL server and a startup scheduled task running as kinolab.'
    Note 'Use only synthetic test data. Full filesystem/IPC/private-network isolation has not been certified.'
    Note 'No real model request will be sent during installation.'
    Note 'Create a separate Claude API key with a provider-side spending limit before continuing.'
    if ((Read-Host 'Type ACTIVATE to approve the local service setup') -cne 'ACTIVATE') { Note 'STATUS: CANCELLED'; return }
    $stage = 'local model configuration'
    $model = (Read-Host 'Enter the exact Claude model ID enabled for your Lab API key').Trim()
    if ($model -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$') { throw 'Invalid model ID.' }
    $secret = Read-Host 'Paste dedicated Claude API key (hidden; never send it in chat or email)' -AsSecureString
    if ($secret.Length -lt 16 -or $secret.Length -gt 1024) { throw 'Invalid key length.' }
    $apiKey = To-Plain $secret
    if ($apiKey -match '\s') { throw 'API key contains whitespace.' }
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] 32
    try {
        $rng.GetBytes($bytes)
        $token = ([BitConverter]::ToString($bytes)).Replace('-','').ToLowerInvariant()
        $rng.GetBytes($bytes)
        $password = ConvertTo-SecureString (([Convert]::ToBase64String($bytes)) + 'aA1!') -AsPlainText -Force
    } finally { [Array]::Clear($bytes,0,$bytes.Length); $rng.Dispose() }
    # UTC until a verified tzdata source is installed. No extra reader calls.
    # Attempt cap includes failed attempts, and persists across restart.
    $settings = [ordered]@{token=$token;api_key=$apiKey;model=$model;timezone='UTC';max_calls=20;reader=$false}
    $createdFiles += $config
    [IO.File]::WriteAllText($config,($settings | ConvertTo-Json -Compress),(New-Object Text.UTF8Encoding($false)))
    Assert-LabReadOnly $config
    $settings = $null
    $apiKey = $null
    $secret.Dispose()
    $secret = $null
    $launcher = @'
import pathlib, runpy, sys
root = pathlib.Path(r"C:\KinoLab\runtime")
release = root / "release-c3e9ca66f4ea"
sys.path.insert(0,str(release))
sys.argv = [str(release / "kino_lab_launcher.py"),"--activate-reviewed-runtime"]
runpy.run_path(sys.argv[0],run_name="__main__")
'@
    $createdFiles += $entry
    [IO.File]::WriteAllText($entry,$launcher,(New-Object Text.UTF8Encoding($false)))
    Assert-LabReadOnly $entry
    $stage = 'register dedicated limited scheduled task'
    Set-LocalUser -Name kinolab -Password $password
    $activated = $true
    Enable-LocalUser -Name kinolab
    $action = New-ScheduledTaskAction -Execute $python -Argument ('-I -S -B "' + $entry + '"') -WorkingDirectory $data
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $taskSettings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    $plainPassword = To-Plain $password
    # Password is passed to the local Task Scheduler API, not a command line.
    Register-ScheduledTask -TaskName $taskName -TaskPath '\' -Action $action -Trigger $trigger -Settings $taskSettings -User ($env:COMPUTERNAME + '\kinolab') -Password $plainPassword -RunLevel Limited -Description 'Kino Lab local dialogue server only' | Out-Null
    $registered = $true
    $plainPassword = $null
    $task = Get-ScheduledTask -TaskName $taskName -TaskPath '\'
    $taskSid = (New-Object Security.Principal.NTAccount($task.Principal.UserId)).Translate([Security.Principal.SecurityIdentifier]).Value
    if ($taskSid -ne $sid -or $task.Principal.RunLevel -ne 'Limited' -or $task.Actions.Count -ne 1 -or $task.Actions[0].Execute -ne $python) { throw 'Unexpected scheduled task identity or action.' }
    Start-ScheduledTask -TaskName $taskName -TaskPath '\'
    $stage = 'authenticated local service health'
    $health = $null
    $headers = @{Authorization='Bearer ' + $token}
    for ($i=0; $i -lt 20; $i++) {
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:18787/health' -Headers $headers -TimeoutSec 2
            break
        } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $health -or $health.ok -ne $true -or $health.mode -ne 'lab_dialogue' -or $health.production_actions -ne $false) {
        $info = Get-ScheduledTaskInfo -TaskName $taskName -TaskPath '\'
        Note ('Task result: ' + $info.LastTaskResult)
        throw 'Authenticated health check failed.'
    }
    $bound = @(Get-NetTCPConnection -State Listen -LocalPort 18787)
    if ($bound.Count -ne 1 -or $bound[0].LocalAddress -ne '127.0.0.1') { throw 'Unexpected listener.' }
    $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $bound[0].OwningProcess)
    $owner = Invoke-CimMethod -InputObject $proc -MethodName GetOwnerSid
    if ($owner.ReturnValue -ne 0 -or $owner.Sid -ne $sid -or $proc.ExecutablePath -ne $python) { throw 'Listener identity mismatch.' }
    Note 'Authenticated health passed; listener confirmed under dedicated Lab identity.'
    Note 'No inference requested. 20 total provider attempts allowed by this installation; provider budget is separate.'
    Note 'The local Lab token is stored in protected config.json. Never include it or your API key in a screenshot.'
    Note 'Task configured to start on boot and retry abnormal failures up to three times.'
    Note 'STATUS: LOCAL_LAB_SERVICE_READY'
    Note 'Still local only: HTTPS, APK signing, approved-release updater and real inference verification remain pending.'
    $success = $true
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    # Error contents in credential/configuration stages may contain secret data.
    Note 'No credential or raw exception text is included in this report.'
    Note ('Script line: ' + $_.InvocationInfo.ScriptLineNumber)
} finally {
    $apiKey = $null
    $plainPassword = $null
    $settings = $null
    if ($secret) { $secret.Dispose() }
    if ($password) { $password.Dispose() }
    if (-not $success) {
        if ($registered) {
            try {
                Stop-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue
                Unregister-ScheduledTask -TaskName $taskName -TaskPath '\' -Confirm:$false -ErrorAction Stop
                Note 'New Lab task removed.'
            } catch { Note 'WARNING: Lab task cleanup requires review.' }
        }
        if ($activated) {
            try { Disable-LocalUser -Name kinolab -ErrorAction Stop } catch { Note 'WARNING: disable kinolab manually.' }
        }
        foreach ($file in $createdFiles) {
            if (Test-Path -LiteralPath $file -PathType Leaf) {
                try { Remove-Item -LiteralPath $file -Force -ErrorAction Stop } catch { Note 'WARNING: new Lab file cleanup requires review.' }
            }
        }
    }
    try { Note ('Final account enabled: ' + (Get-LocalUser -Name kinolab).Enabled) } catch { Note 'Account state not verified.' }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
