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
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
