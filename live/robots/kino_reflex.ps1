# 2026-11-02 (owner: "Kino was supposed to pick up that cpu and those things automatically and clean up"): Kino's body
# reflex, run by kino_care.py from the app (administrator) at each check-up. It closes hidden test browsers left behind by a
# finished screenshot / check script: a headless Edge or Chrome whose throw-away profile sits in a Temp folder, open for
# -MinAge minutes or more, with every helper process sharing that profile. Never Kino's own browser (Playwright or
# KinoWorld profiles). Prints how many processes it closed.
param([int]$MinAge = 30, [switch]$Pressure)
$cut = (Get-Date).AddMinutes(-$MinAge)
$all = @(Get-CimInstance Win32_Process -Filter "Name='msedge.exe' or Name='chrome.exe'")
$dirs = @()
foreach ($p in $all) {
    $cl = $p.CommandLine
    if (-not $cl -or $cl -notmatch '--headless' -or $cl -match 'playwright|KinoWorld' -or $p.CreationDate -ge $cut) { continue }
    if ($cl -match 'user-data-dir=("[^"]+"|\S+)') {
        $d = $Matches[1].Trim('"')
        if ($d -match '\\Temp\\') { $dirs += $d }
    }
}
$dirs = @($dirs | Sort-Object -Unique)
$n = 0
foreach ($p in $all) {
    $cl = $p.CommandLine
    if (-not $cl) { continue }
    foreach ($d in $dirs) {
        if ($cl.Contains($d)) {
            try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop; $n++ } catch {}
            break
        }
    }
}
# 2026-12-07 (owner: "Kino can act on the windows he has open or anything he has done causing the machine issue"):
# his OWN leftovers. (1) His work-session browser (Playwright Chromium, profile in ProgramData\kino_browser): a session
# never lasts hours, so one older than 3 h is a leak and goes always; under memory pressure, any older than 20 min goes.
# (2) Programs running as his Windows user "kino" (his scripts): under pressure, those older than 30 min go.
# Never anything of the owner's, the lab accounts (kinolab*), the app, the bots or MetaTrader.
$browserCut = if ($Pressure) { (Get-Date).AddMinutes(-20) } else { (Get-Date).AddHours(-3) }
foreach ($p in @(Get-CimInstance Win32_Process -Filter "Name='chrome.exe' or Name='chrome-headless-shell.exe' or Name='headless_shell.exe'")) {
    if ($p.CommandLine -and $p.CommandLine -match 'ProgramData\\kino_browser' -and $p.CreationDate -lt $browserCut) {
        try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop; $n++ } catch {}
    }
}
if ($Pressure) {
    $cut2 = (Get-Date).AddMinutes(-30)
    foreach ($p in @(Get-Process -IncludeUserName -ErrorAction SilentlyContinue | Where-Object { $_.UserName -match '\\kino$' })) {
        if ($p.StartTime -lt $cut2) { try { Stop-Process -Id $p.Id -Force -ErrorAction Stop; $n++ } catch {} }
    }
}
$n
