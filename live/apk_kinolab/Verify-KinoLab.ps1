# Kino Lab - compare local candidate to the public isolated CI candidate.
# Does not run application code, tests, or production commands.
$ErrorActionPreference = 'Stop'
$source = 'C:\KinoLab\source'
$expectedTree = 'bc50bddeb9c772a63c29432514b3f484962336a3'
$expectedCommit = '01fa957fec6a2f25a134dad6cde2189ac2f7eeac'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Verification-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$message) { $lines.Add($message); Write-Host $message }
try {
    Note 'Kino Lab - source verification'
    if (-not (Test-Path -LiteralPath (Join-Path $source '.git') -PathType Container)) { throw 'Lab checkout not found.' }
    foreach ($p in @('C:\KinoLab', $source, (Join-Path $source '.git'))) {
        if ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected linked workspace path.' }
    }
    $git = Get-Command git -CommandType Application -ErrorAction Stop | Select-Object -First 1
    $top = (& $git.Source -C $source rev-parse --show-toplevel).Trim()
    if ([IO.Path]::GetFullPath($top) -ne $source) { throw 'Unexpected repository location.' }
    $head = (& $git.Source -C $source rev-parse HEAD).Trim()
    $tree = (& $git.Source -C $source rev-parse 'HEAD^{tree}').Trim()
    $dirty = @(& $git.Source --no-optional-locks -C $source status --porcelain --untracked-files=normal)
    if ($LASTEXITCODE -ne 0) { throw 'Git status unavailable.' }
    Note ('Local revision: ' + $head)
    Note ('Local source tree: ' + $tree)
    Note ('Expected CI tree: ' + $expectedTree)
    Note ('Local changes: ' + $dirty.Count)
    if ($dirty.Count -ne 0) { throw 'Local source has changes; no match claimed.' }
    if ($tree -eq $expectedTree) {
        Note 'STATUS: EXACT_SOURCE_MATCH'
    } else {
        Note 'STATUS: TREE_DIFFERS - no changes made.'
        Note 'Fetching only the public comparison commit into the Lab Git database.'
        $old = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & $git.Source -C $source fetch --no-tags --depth=1 'https://github.com/matsyeudeprosper-ui/Kinolivelines.git' $expectedCommit 2>&1 | Out-Host
            $rc = $LASTEXITCODE
        } finally { $ErrorActionPreference = $old }
        if ($rc -ne 0) { throw 'Comparison fetch failed.' }
        $actual = (& $git.Source -C $source rev-parse FETCH_HEAD).Trim()
        if ($actual -ne $expectedCommit) { throw 'Unexpected comparison revision.' }
        $delta = @(& $git.Source -C $source diff --name-status $expectedCommit HEAD)
        if ($LASTEXITCODE -ne 0) { throw 'Source comparison failed.' }
        foreach ($row in $delta) { Note $row }
    }
    Note 'No code or services were run. Runtime isolation and APK remain pending.'
} catch { Note ('STATUS: STOPPED - ' + $_.Exception.Message) }
finally {
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
