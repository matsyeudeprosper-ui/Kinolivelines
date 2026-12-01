# Kino Lab - read-only Windows VPS diagnostics
# No installation, services, trading, credentials, or network requests.
# Only writes a local text report. Run without elevation.
$ErrorActionPreference = 'Stop'
$repo = 'C:\Projects\KinoliveLines'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) {
    $desktop = $env:TEMP
}
$report = Join-Path $desktop ('Kino-VPS-Diagnostic-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')

function Section($name, [scriptblock]$action) {
    ''
    "=== $name ==="
    try { & $action } catch { 'Unavailable: ' + $_.Exception.GetType().Name }
}

function ToolVersion($name) {
    $cmd = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $cmd) { "$name : not found"; return }
    $version = @(& $cmd.Source --version 2>$null)
    if ($LASTEXITCODE -eq 0 -and $version.Count -gt 0) {
        "$name : " + ($version[0] -replace '[^a-zA-Z0-9 ._+\-()]','')
    } else {
        "$name : found (version unavailable)"
    }
}

$lines = @(
    'Kino Lab - VPS diagnostic'
    'Read-only checks; no credentials, IP addresses, or process command lines collected.'
    ('UTC: ' + (Get-Date).ToUniversalTime().ToString('o'))
    Section 'SYSTEM' {
        $cs = Get-CimInstance Win32_ComputerSystem
        $os = Get-CimInstance Win32_OperatingSystem
        "Logical processors: $($cs.NumberOfLogicalProcessors)"
        "RAM GB: $([math]::Round($cs.TotalPhysicalMemory / 1GB, 2))"
        "Free RAM GB: $([math]::Round($os.FreePhysicalMemory / 1MB, 2))"
        "Windows: $($os.Caption)"
    }
    Section 'DISK SPACE' {
        Get-PSDrive -PSProvider FileSystem | ForEach-Object {
            "$($_.Name): free GB $([math]::Round($_.Free / 1GB, 2))"
        }
    }
    Section 'DEVELOPMENT TOOLS' {
        foreach ($tool in @('git','python','node','java')) {
            try { ToolVersion $tool } catch { "$tool : version unavailable" }
        }
        foreach ($tool in @('npm','bubblewrap','adb','apksigner')) {
            "$tool available: $([bool](Get-Command $tool -ErrorAction SilentlyContinue))"
        }
    }
    Section 'REPOSITORY' {
        if (-not (Test-Path -LiteralPath $repo)) {
            'Expected repository not found.'
        } else {
            $head = & git -C $repo rev-parse HEAD 2>$null
            if ($LASTEXITCODE -ne 0) { 'Git revision unavailable'; return }
            "Revision: $head"
            # Do not include filenames, diffs, remotes or configuration.
            $changes = @(& git --no-optional-locks -C $repo status --porcelain -uno 2>$null)
            "Tracked changes: $($changes.Count)"
        }
    }
    Section 'LISTENING PORTS' {
        (Get-NetTCPConnection -State Listen | Select-Object -ExpandProperty LocalPort | Sort-Object -Unique) -join ', '
    }
)
$lines | Set-Content -LiteralPath $report -Encoding UTF8
Write-Host "Diagnostic saved to $report"
Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
