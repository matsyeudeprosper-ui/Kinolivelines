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
    if ((Read-Host 'Type PREPARE to create the disabled broker') -cne 'PREPARE') { Note 'STATUS: CANCELLED'; return }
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
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
