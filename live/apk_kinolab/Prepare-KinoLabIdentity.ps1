# Kino Lab - create a DISABLED dedicated local identity and empty private runtime.
# No production ACL changes, firewall changes, credentials copied, or service starts.
# Run in Windows PowerShell as Administrator. Do not enable the account yet.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab'
$runtime = Join-Path $root 'runtime'
$name = 'kinolab'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Identity-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$message) {
    $lines.Add($message)
    Write-Host $message
}
$created = $false
$stage = 'preflight'
try {
    Note 'Kino Lab - disabled runtime identity preparation'
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Administrator elevation required for local account creation.'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $root 'source\.git') -PathType Container)) {
        throw 'Expected Lab source checkout not found.'
    }
    foreach ($p in @($root, (Join-Path $root 'source'))) {
        if ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Unexpected linked Lab path.'
        }
    }
    if (Get-LocalUser -Name $name -ErrorAction SilentlyContinue) {
        throw 'A local kinolab account already exists; no existing account will be changed.'
    }
    if (Test-Path -LiteralPath $runtime) {
        throw 'Lab runtime already exists; no existing directory will be changed.'
    }
    $stage = 'disabled account creation'
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] 32
    try {
        $rng.GetBytes($bytes)
        $password = ConvertTo-SecureString (([Convert]::ToBase64String($bytes)) + 'aA1!') -AsPlainText -Force
        try {
            $account = New-LocalUser -Name $name -Password $password -Disabled -Description 'Kino Lab test identity (disabled)'
            $created = $true
        } finally { $password.Dispose() }
    } finally { [Array]::Clear($bytes, 0, $bytes.Length); $rng.Dispose() }
    if ($account.Enabled) { throw 'New account was unexpectedly enabled.' }
    Note 'Dedicated local account created: kinolab (disabled)'
    $stage = 'verify account and administrator membership'
    $admin = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    $system = New-Object Security.Principal.SecurityIdentifier('S-1-5-18')
    $sid = $account.SID
    $members = @(Get-LocalGroupMember -SID $admin)
    if ($members | Where-Object { $_.SID -eq $sid }) { throw 'Unexpected Administrators membership.' }
    Note 'Direct Administrators membership: absent'
    function New-PrivateDirectory([string]$path, [Security.AccessControl.FileSystemRights]$rights) {
        if (Test-Path -LiteralPath $path) { throw 'Unexpected existing directory.' }
        $acl = New-Object Security.AccessControl.DirectorySecurity
        $acl.SetAccessRuleProtection($true, $false)
        $acl.SetOwner($admin)
        $inherit = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
        $prop = [Security.AccessControl.PropagationFlags]::None
        $allow = [Security.AccessControl.AccessControlType]::Allow
        foreach ($who in @($admin, $system)) {
            $rule = New-Object Security.AccessControl.FileSystemAccessRule($who, [Security.AccessControl.FileSystemRights]::FullControl, $inherit, $prop, $allow)
            $acl.AddAccessRule($rule)
        }
        $rule = New-Object Security.AccessControl.FileSystemAccessRule($sid, $rights, $inherit, $prop, $allow)
        $acl.AddAccessRule($rule)
        [IO.Directory]::CreateDirectory($path, $acl) | Out-Null
        $actual = Get-Acl -LiteralPath $path
        if (-not $actual.AreAccessRulesProtected) { throw 'Directory ACL inheritance was not disabled.' }
        $rules = @($actual.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
        if ($rules.Count -ne 3 -or @($rules | Where-Object {
            $_.IsInherited -or $_.AccessControlType -ne $allow -or
            ($_.IdentityReference -notin @($admin, $system, $sid))
        }).Count -ne 0) { throw 'Unexpected directory ACL; account remains disabled.' }
        Note ('Private directory prepared: ' + $path)
    }
    $stage = 'private runtime directory creation'
    New-PrivateDirectory $runtime ([Security.AccessControl.FileSystemRights]::ReadAndExecute)
    foreach ($sub in @('data', 'logs')) {
        New-PrivateDirectory (Join-Path $runtime $sub) ([Security.AccessControl.FileSystemRights]::Modify)
    }
    if ((Get-LocalUser -Name $name).Enabled) { throw 'Account enabled unexpectedly.' }
    Note 'STATUS: DISABLED_IDENTITY_PREPARED'
    Note 'No password retained or printed. A new password will be set locally if activation is later approved.'
    Note 'Effective production access, local-service/network isolation, runtime refactoring and HTTPS remain unverified.'
    Note 'Do not enable the identity or launch Kino yet.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.GetType().Name)
    Note ('Stage: ' + $stage)
    Note ('Error ID: ' + $_.FullyQualifiedErrorId)
    Note ('Script line: ' + $_.InvocationInfo.ScriptLineNumber)
    if ($_.Exception -is [System.Management.Automation.ParameterBindingException]) {
        Note ('Parameter: ' + $_.Exception.ParameterName)
    }
    if ($created) { Note 'New identity may exist; report for review before retrying.' }
} finally {
    if ($created) {
        try {
            Disable-LocalUser -Name $name -ErrorAction Stop
            Note ('Final account enabled: ' + (Get-LocalUser -Name $name).Enabled)
        } catch { Note 'WARNING: final disabled-state verification failed; do not start services.' }
    }
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
