# Kino Lab - prepare a source-only workspace; not a running staging environment.
# No production writes, keys, settings, service starts or Android builds.
$ErrorActionPreference = 'Stop'
$root = 'C:\KinoLab'
$expected = 'd237f598080d116b8ec9c174f1fe6a0839ded824'
$remote = 'https://github.com/matsyeudeprosper-ui/Kinolivelines.git'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { $desktop = $env:TEMP }
$report = Join-Path $desktop ('Kino-Lab-Preparation-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$lines = New-Object 'System.Collections.Generic.List[string]'
function Note([string]$message) {
    $lines.Add($message)
    Write-Host $message
}
try {
    Note 'Kino Lab source-only preparation'
    Note ('UTC: ' + (Get-Date).ToUniversalTime().ToString('o'))
    Note 'No production files or credentials are copied. No server is launched.'
    Note ''
    Note '=== EXISTING ANDROID TOOL PATHS ==='
    $checks = [ordered]@{
        'Java 17' = 'C:\tools\jdk-17.0.20.1+1\bin\java.exe'
        'Keytool' = 'C:\tools\jdk-17.0.20.1+1\bin\keytool.exe'
        'Android SDK' = 'C:\tools\android'
        'ADB' = 'C:\tools\android\platform-tools\adb.exe'
        'APK signer' = 'C:\tools\android\build-tools\34.0.0\apksigner.bat'
        'Zipalign' = 'C:\tools\android\build-tools\34.0.0\zipalign.exe'
        'Existing Gradle wrapper' = 'C:\Projects\KinoliveLines\live\apk_kinochat\gradlew.bat'
    }
    foreach ($key in $checks.Keys) {
        Note ($key + ': ' + (Test-Path -LiteralPath $checks[$key]))
    }
    Note ''
    Note '=== SOURCE WORKSPACE ==='
    $free = (Get-PSDrive -Name C).Free
    Note ('Free GB before: ' + [math]::Round($free / 1GB, 2))
    if ($free -lt 8GB) { throw 'Less than 8 GB free; source preparation stopped.' }
    if (Test-Path -LiteralPath $root) { throw 'C:\KinoLab already exists; no files changed in that directory.' }
    $git = Get-Command git -CommandType Application -ErrorAction Stop | Select-Object -First 1
    New-Item -ItemType Directory -Path $root | Out-Null
    $source = Join-Path $root 'source'
    # Fetch only the public staging branch. Do not copy the existing dirty production tree.
    # No submodule initialization, dependency installation or code execution.
    $oldError = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $git.Source clone --depth 1 --single-branch --branch staging --no-tags --no-checkout $remote $source 2>&1 | Out-Host
        $rc = $LASTEXITCODE
    } finally { $ErrorActionPreference = $oldError }
    if ($rc -ne 0) { throw 'Public staging clone failed; no server started.' }
    $head = (& $git.Source -C $source rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $head -ne $expected) {
        throw 'Staging revision changed; checkout withheld pending review.'
    }
    $oldError = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $git.Source -C $source -c core.hooksPath=NUL checkout --detach $expected 2>&1 | Out-Host
        $rc = $LASTEXITCODE
    } finally { $ErrorActionPreference = $oldError }
    if ($rc -ne 0) { throw 'Source checkout failed.' }
    $changes = @(& $git.Source --no-optional-locks -C $source status --porcelain -uno)
    if ($LASTEXITCODE -ne 0 -or $changes.Count -ne 0) { throw 'Source checkout not clean.' }
    Note ('Source revision: ' + $head)
    Note 'Clean source checkout: C:\KinoLab\source'
    Note ('Free GB after: ' + [math]::Round((Get-PSDrive -Name C).Free / 1GB, 2))
    Note 'STATUS: SOURCE_READY_ONLY'
    Note 'Isolation, credentials, integrated code, HTTPS and APK build are NOT provisioned.'
} catch {
    Note ('STATUS: STOPPED - ' + $_.Exception.Message)
} finally {
    $lines | Set-Content -LiteralPath $report -Encoding UTF8
    Write-Host "Report saved to $report"
    Start-Process notepad.exe -ArgumentList ('"' + $report + '"')
}
