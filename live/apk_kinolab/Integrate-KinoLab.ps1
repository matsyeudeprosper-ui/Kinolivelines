# Kino Lab - local integration candidate, no deployment.
# Merges pinned public Git commits only inside C:\KinoLab\source.
# Does not run application code, tests, installers or production commands.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab'
$source = Join-Path $root 'source'
$base = 'd237f598080d116b8ec9c174f1fe6a0839ded824'
$remote = 'https://github.com/matsyeudeprosper-ui/Kinolivelines.git'
$branch = 'lab-candidate-20261202'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Integration-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$message) {
    $lines.Add($message)
    Write-Host $message
}
$pins = @(
    @{ Number = 1; Sha = 'cd9e8fd51e37faca377316d3662a3cafc3443d7f' }
    @{ Number = 2; Sha = '1571c9a8005f85584146b5549043976b6c1b356d' }
    @{ Number = 3; Sha = 'e7b32ac5d0bf5c9ae9f9ce54d601fe499f092784' }
    @{ Number = 4; Sha = 'ede741ceb6940653566499e529fcb08acf966905' }
    @{ Number = 5; Sha = 'a51dd2488f07d9935619867b1c0367a5d7fc71da' }
    @{ Number = 6; Sha = 'aa65cfeb60f293e7a18e8bc6425a67556429528c' }
    @{ Number = 7; Sha = '14be3fb73be36c859a277efaaad4f620d464982d' }
    @{ Number = 8; Sha = '8e0b13e46ebf53e985bc037ee339802e29d2235c' }
    @{ Number = 9; Sha = '0af11dd2e05a01d10513e991276de1aabc048892' }
    @{ Number = 10; Sha = '8a4a05faad4757db10c3a9d749226893c208eaf1' }
    @{ Number = 11; Sha = 'eda28a62a60c76f585c22776612bc5f074f0eedb' }
    @{ Number = 12; Sha = '3feb463cf169b542f98eae0ce0599c4f46c1a8ec' }
    @{ Number = 13; Sha = '40a9cdabc850853f9a678939e63ac2211e02b959' }
    @{ Number = 14; Sha = '248750959e711ac4871cf7dcca728553ac9b13e3' }
    @{ Number = 15; Sha = '804863dcd46e9c6494f7057eb0667e77354bbdac' }
    @{ Number = 16; Sha = '146d56f46c9dd4950f3065fb434997239bbc71a3' }
)
function GitRun {
    $old = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $git.Source -C $source -c "core.hooksPath=$hooks" -c 'commit.gpgsign=false' -c 'user.name=Kino Lab Integration' -c 'user.email=lab@localhost' @args 2>&1 | Out-Host
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $old }
    if ($code -ne 0) { throw ('Git command failed: ' + $args[0] + ' (exit ' + $code + ')') }
}
try {
    Note 'Kino Lab - local integration candidate'
    Note ('UTC: ' + (Get-Date).ToUniversalTime().ToString('o'))
    if ((Get-PSDrive -Name C).Free -lt 8GB) { throw 'Less than 8 GB free; integration stopped.' }
    if (-not (Test-Path -LiteralPath (Join-Path $source '.git') -PathType Container)) { throw 'Separate source clone not found.' }
    foreach ($p in @($root, $source, (Join-Path $source '.git'))) {
        if ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected linked workspace path.' }
    }
    $git = Get-Command git -CommandType Application -ErrorAction Stop | Select-Object -First 1
    $top = (& $git.Source -C $source rev-parse --show-toplevel).Trim()
    if ([IO.Path]::GetFullPath($top) -ne $source) { throw 'Unexpected repository location.' }
    $head = (& $git.Source -C $source rev-parse HEAD).Trim()
    if ($head -ne $base) { throw 'Lab checkout is not at the expected baseline; no integration attempted.' }
    $changes = @(& $git.Source --no-optional-locks -C $source status --porcelain --untracked-files=normal)
    if ($LASTEXITCODE -ne 0 -or $changes.Count -ne 0) { throw 'Lab checkout is not clean.' }
    $hooks = Join-Path $root ('empty-hooks-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $hooks | Out-Null
    Note '=== FETCH AND VERIFY PINNED COMMITS ==='
    foreach ($pin in $pins) {
        GitRun fetch --no-tags --depth=20 $remote $pin.Sha
        $actual = (& $git.Source -C $source rev-parse FETCH_HEAD).Trim()
        if ($actual -ne $pin.Sha) { throw ('Unexpected commit for PR #' + $pin.Number) }
        & $git.Source -C $source merge-base --is-ancestor $base $actual
        if ($LASTEXITCODE -ne 0) { throw ('Cannot verify baseline ancestry for PR #' + $pin.Number) }
        Note ('PR #' + $pin.Number + ': verified ' + $actual)
    }
    GitRun switch -c $branch
    Note '=== LOCAL INTEGRATION ==='
    foreach ($pin in $pins) {
        try {
            GitRun merge --no-ff --no-edit --no-autostash $pin.Sha
            Note ('PR #' + $pin.Number + ': merged locally')
        } catch {
            $conflicts = @(& $git.Source -C $source diff --name-only --diff-filter=U)
            Note ('PR #' + $pin.Number + ': merge stopped')
            foreach ($file in $conflicts) { Note ('Conflict: ' + $file) }
            if (Test-Path -LiteralPath (Join-Path $source '.git\MERGE_HEAD')) {
                GitRun merge --abort
            }
            throw 'Integration incomplete. No deployment or push. Send this report.'
        }
    }
    $head = (& $git.Source -C $source rev-parse HEAD).Trim()
    Note ('Candidate revision: ' + $head)
    Note ('Remaining disk GB: ' + [math]::Round((Get-PSDrive -Name C).Free / 1GB, 2))
    Note 'STATUS: LOCAL_CANDIDATE_READY'
    Note 'Combined tests, runtime isolation, HTTPS and APK signing are still pending.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.Message)
} finally {
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
