# Add deny entries for the dedicated Lab SID only, on the 11 roots identified
# by the successful effective-access probe. No permission reset, /T, ownership
# change, credential read, service restart or account activation.
# Inheritable ACL changes may propagate to descendants. Protected child ACLs
# still require review. Root DACL snapshots are not a full filesystem backup.
$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop -PathType Container)) { $desktop = $env:TEMP }
$stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$report = Join-Path $desktop ('Kino-Lab-ACL-' + $stamp + '.txt')
$backup = Join-Path $desktop ('Kino-Lab-ACL-backup-' + $stamp + '.json')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$m) { $lines.Add($m); Write-Host $m }
$targets = @(
    'C:\Projects',
    'C:\Projects\KinoliveLines',
    'C:\Projects\MT5-KinoliveTrader',
    'C:\NestTerminals',
    'C:\KinoWorld',
    'C:\ProkNetBrain',
    'C:\config',
    'C:\Caddy',
    'C:\Android',
    'C:\tools',
    'C:\nssm'
)
$stage = 'preflight'
$attempted = @()
$verified = @()
function Rules($acl) {
    $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])
}
function OtherRules($acl,[string]$sid) {
    @(Rules $acl | Where-Object { $_.IdentityReference.Value -ne $sid } | ForEach-Object {
        '{0}|{1}|{2}|{3}|{4}|{5}' -f $_.IdentityReference.Value,$_.AccessControlType,[int]$_.FileSystemRights,$_.InheritanceFlags,$_.PropagationFlags,$_.IsInherited
    } | Sort-Object)
}
try {
    Note 'Kino Lab - targeted production-folder permission isolation'
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator rights required.' }
    $account = Get-LocalUser -Name kinolab
    if ($account.Enabled) { throw 'Lab account must be disabled.' }
    $sid = $account.SID.Value
    $administrators = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    if (Get-LocalGroupMember -SID $administrators | Where-Object { $_.SID.Value -eq $sid }) { throw 'Unexpected administrator membership.' }
    $records = @()
    foreach ($dir in $targets) {
        $item = Get-Item -LiteralPath $dir -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw ('Unexpected directory: ' + $dir) }
        $acl = Get-Acl -LiteralPath $dir
        if (-not $acl.AreAccessRulesCanonical) { throw ('Noncanonical ACL: ' + $dir) }
        if (@(Rules $acl | Where-Object { $_.IdentityReference.Value -eq $sid -and -not $_.IsInherited }).Count) {
            throw ('Existing explicit Lab entry needs review: ' + $dir)
        }
        $records += [pscustomobject]@{
            Path = $dir
            Owner = $acl.Owner
            Protected = $acl.AreAccessRulesProtected
            DaclSddl = $acl.GetSecurityDescriptorSddlForm([Security.AccessControl.AccessControlSections]::Access)
            OtherRules = @(OtherRules $acl $sid)
        }
    }
    # Snapshot all target root DACLs before applying any changes.
    $records | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $backup -Encoding UTF8
    Note ('Root DACL snapshots saved locally: ' + $backup)
    Note 'This changes security metadata on the listed directories, including inherited ACLs.'
    Note 'Only kinolab is targeted. No production service is stopped.'
    foreach ($dir in $targets) { Write-Host $dir }
    $stage = 'local approval'
    if ((Read-Host 'Type APPLY to add the Lab-only deny entries') -cne 'APPLY') {
        Note 'STATUS: CANCELLED - no ACL changes'
        return
    }
    $stage = 'apply and verify Lab-only denies'
    $icacls = Join-Path $env:SystemRoot 'System32\icacls.exe'
    $ace = ('*' + $sid + ':(OI)(CI)F')
    foreach ($record in $records) {
        $current = Get-LocalUser -Name kinolab
        if ($current.Enabled -or $current.SID.Value -ne $sid) { throw 'Lab account changed during preparation.' }
        $dir = $record.Path
        $acl = Get-Acl -LiteralPath $dir
        if ($acl.Owner -ne $record.Owner -or $acl.AreAccessRulesProtected -ne $record.Protected -or
            ((OtherRules $acl $sid) -join "\n") -ne ($record.OtherRules -join "\n")) {
            throw ('Other root permissions changed before update: ' + $dir)
        }
        $attempted += $dir
        & $icacls $dir /deny $ace /L | Out-Host
        if ($LASTEXITCODE -ne 0) { throw ('icacls failed: ' + $dir) }
        $after = Get-Acl -LiteralPath $dir
        if ($after.Owner -ne $record.Owner -or $after.AreAccessRulesProtected -ne $record.Protected -or
            ((OtherRules $after $sid) -join "\n") -ne ($record.OtherRules -join "\n")) {
            throw ('Other root permissions differ after update: ' + $dir)
        }
        $needed = [Security.AccessControl.FileSystemRights]'ReadAndExecute,Write,Delete,ChangePermissions,TakeOwnership'
        $inherit = [Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit'
        $deny = @(Rules $after | Where-Object {
            $_.IdentityReference.Value -eq $sid -and -not $_.IsInherited -and
            $_.AccessControlType -eq 'Deny' -and
            ($_.FileSystemRights -band $needed) -eq $needed -and
            ($_.InheritanceFlags -band $inherit) -eq $inherit -and
            $_.PropagationFlags -eq 'None'
        })
        if ($deny.Count -lt 1) { throw ('Expected deny entry not verified: ' + $dir) }
        $verified += $dir
        Note ('Lab-only deny verified: ' + $dir)
    }
    Note 'STATUS: ROOT_DENIES_APPLIED'
    Note 'Run the effective-access probe again before any runtime activation.'
    Note 'Protected descendants, local services, outbound networking and runtime dependencies remain unverified.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.Message)
    Note ('Stage: ' + $stage)
    Note 'Do not retry or restore blindly. Report for review; root snapshots were saved before changes.'
} finally {
    Note ('Roots attempted: ' + $attempted.Count)
    foreach ($dir in $attempted) { Note ('Attempted: ' + $dir) }
    Note ('Roots verified: ' + $verified.Count)
    try { Note ('Final account enabled: ' + (Get-LocalUser -Name kinolab).Enabled) }
    catch { Note 'Account state could not be verified.' }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
