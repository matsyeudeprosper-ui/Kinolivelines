# boot_all.ps1 - revive the whole Kinolive stack after a reboot/logon.
# Idempotent: only starts what is not already running. Registered by the
# USER as a scheduled task (auto-trading launch authority = user).
$log = "C:\Projects\KinoliveLines\live\boot_all.log"
function Say($m) {
    # 2026-10-15: Add-Content failed silently ("used by another process") from 10-14 07:35 UTC on - something
    # keeps the file open for writing - so 15 h of runs left no line. A plain append shares the file.
    try { [IO.File]::AppendAllText($log, ("{0} {1}`r`n" -f (Get-Date -Format o), $m)) } catch {}
}
Say "boot_all run"

# 2026-10-22: after a reboot OwlBoot (logon) and OwlWatchdog (5 min) fired in the same second and
# two runs each saw "not running" and both started the manager, provisioner, notifier... One run at
# a time: a second run that finds the lock taken just leaves; the next watchdog tick covers it.
# A run that died holding the lock leaves it "abandoned" - that still counts as ours.
$bootLock = New-Object System.Threading.Mutex($false, "Global\OwlBootAll")
$haveLock = $false
try { $haveLock = $bootLock.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $haveLock = $true }
if (-not $haveLock) {
    Say "another boot_all is running - skipped"
    exit 0
}

function ProcRunning($match) {
    $p = Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -like ("*" + $match + "*") }
    return ($null -ne $p)
}

# 2026-10-15: a bot's argument must match EXACTLY. With "contains", a running market bot
# "expenses@USTEC" made "structure_bos_bot.py expenses" look alive, and a dead Bitcoin bot
# would never have been revived.
function BotRunning($v) {
    $re = 'structure_bos_bot\.py"?\s+"?' + [regex]::Escape($v) + '"?\s*$'
    $p = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match $re }
    return ($null -ne $p)
}

# 2026-11-20 (owner: "stop and close all MT5 terminals except Valere's account" + "no auto restarting the bots, only
# Valere's account should auto restart for now"): while live\VALERE_ONLY.flag exists, the only trading process revived
# is Valere's BOS bot (and its own market bots "valere@..."); app, Telegram and push notifier still come back.
# Delete the flag to bring the whole fleet back.
$VO = Test-Path "C:\Projects\KinoliveLines\live\VALERE_ONLY.flag"
# 2026-12-04 (owner: "pause all MT5 trading activities for now and even close all MT5 terminal windows to free CPUs ... we will
# resume later when Kino app is satisfying"): while live\MT5_PAUSED.flag exists, NO trading bot or terminal is revived, Valere
# included. App, Telegram and push notifier still come back. Resume = delete the flag (owner's word only).
$MP = Test-Path "C:\Projects\KinoliveLines\live\MT5_PAUSED.flag"
if ($MP) { $VO = $true; Say "MT5_PAUSED: no trading bot or terminal is revived" }
# 2026-11-20 (owner): the H1 opposite-candle bot on 223985697 auto-restarts too, in both modes
# 2026-11-21 (owner: "pause the bot, I'm going manual until further notice"): live\H1_PAUSED.flag keeps it stopped
if (-not $MP -and -not (Test-Path "C:\Projects\KinoliveLines\live\H1_PAUSED.flag") -and -not (ProcRunning "h1_opposite_bot.py")) {
    Say "starting H1 opposite bot (223985697)"
    Start-Process pythonw -ArgumentList "h1_opposite_bot.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
if ($VO -and -not $MP) {
    Say "VALERE_ONLY: only Valere's bot is revived"
    if (-not (BotRunning "valere")) {
        Say "starting BOS bot (valere)"
        Start-Process pythonw -ArgumentList "structure_bos_bot.py", "valere" `
            -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
    }
    try {
        $ml = & "C:\Users\Administrator\AppData\Local\Programs\Python\Python311\python.exe" (Join-Path $PSScriptRoot "owl_markets.py") --launch
        foreach ($m in @($ml)) {
            $m = "$m".Trim()
            if ($m -like "valere@*" -and -not (BotRunning $m)) {
                Say ("starting market bot " + $m)
                Start-Process pythonw -ArgumentList "structure_bos_bot.py", $m -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
            }
        }
    } catch { Say ("market bots: " + $_) }
}
if (-not $VO) {
# 1) live MT5 terminal
if (-not (ProcRunning "MT5-KinoliveTrader\terminal64.exe")) {
    Say "starting live terminal"
    Start-Process "C:\Projects\MT5-KinoliveTrader\terminal64.exe"
    Start-Sleep -Seconds 30
}

# 2) KINO account 223985697 - owner 2026-09-18: owl_manual_bot is
# RETIRED here. The structure bot runs this account with the
# nervosity brake OFF (package kino_sans_frein): a live A/B against
# Valere, which keeps the brake. 41.7 days of replay could not say
# whether that brake helps, so the two accounts answer it forward.
if (-not (BotRunning "kino")) {
    Say "starting STRUCTURE kino (real 223985697, no nervosity)"
    Start-Process pythonw -ArgumentList "structure_bos_bot.py", "kino" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}

# 2a) FRESH-H1 harvest forward test on DEMO Pro 476954287 (BTC + ETH
#     streams, 2026-09-08). BTC instance has no symbol arg.
$fh = Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -like "*harvest_fresh_h1_bot.py*" }
if (-not ($fh | Where-Object { $_.CommandLine -notlike "*ETHUSD*" })) {
    Say "starting FRESH-H1 BTC (demo)"
    Start-Process pythonw -ArgumentList "harvest_fresh_h1_bot.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
if (-not ($fh | Where-Object { $_.CommandLine -like "*ETHUSD*" })) {
    Say "starting FRESH-H1 ETH (demo)"
    Start-Process pythonw -ArgumentList "harvest_fresh_h1_bot.py", "ETHUSD" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}

# 2c) STRUCTURE bots: live (223995441) + demo variants
$sb = Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -like "*structure_bos_bot.py*" }
# 2026-09-15 (owner): the LIVE account is half manual now. The auto BOS
# bot is RETIRED on 223995441 - owl_manual_trader.py keeps the structure,
# the CHoCH alerts and the debt ledger, and places only what the chart
# explicitly confirms. Valere's dedicated instance is unaffected.
# one instance per account in manual / semi mode; full-automation
# accounts never get one (owner 2026-09-15)
try {
    $nu = Get-Content "C:\Projects\KinoliveLines\live\owl_nest_users.json" -Raw |
        ConvertFrom-Json
    foreach ($m in $nu) {
        if ($m.mode -eq "manual" -or $m.mode -eq "semi") {
            if (-not (ProcRunning ("owl_manual_trader.py " + $m.id))) {
                Say ("starting manual trader " + $m.id)
                Start-Process pythonw -ArgumentList "owl_manual_trader.py", $m.id `
                    -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
            }
        }
    }
} catch {
    Say ("manual trader boot failed: " + $_)
}
# sniper and halfdebt both hit their kill lines on 2026-09-18, on
# the SAME trade, and the owner retired them. Their accounts are
# out of the nest. Do NOT revive: a killed variant that restarts
# just re-reads its killed flag and sits there looking alive.

# 2h) the PUBLIC showcase account 296378359 (owner 2026-09-19): same bot,
# base package, auto. Anyone can watch it from the front door; the server
# refuses every action on its token.
if (-not (BotRunning "demo")) {
    Say "starting STRUCTURE demo (public showcase 296378359)"
    Start-Process pythonw -ArgumentList "structure_bos_bot.py", "demo" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2g) Valere's real account: its own instance of the frozen live config
# (own debt ledger, own war-chest, own -$60 kill line). Owner 2026-09-14.
if (-not (BotRunning "valere")) {
    Say "starting BOS bot (valere)"
    Start-Process pythonw -ArgumentList "structure_bos_bot.py", "valere" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2i) Infinity's real account. Owner 2026-09-19/24 addition - found
# 2026-09-25 that this block never existed (only kino/demo/valere were
# ever wired in here), so a real reboot would NOT have revived it.
if (-not (BotRunning "infinity")) {
    Say "starting BOS bot (infinity)"
    Start-Process pythonw -ArgumentList "structure_bos_bot.py", "infinity" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
if (-not (BotRunning "expenses")) {
    Say "starting BOS bot (expenses)"
    Start-Process pythonw -ArgumentList "structure_bos_bot.py", "expenses" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2026-10-02 (owner): the LAB's own demo account. The lab deploys a
# winning idea here by itself and restarts this one bot; it must come
# back after a reboot like the rest, or the lab quietly loses its
# account and every duel it wins goes nowhere.
if (-not (BotRunning "labo")) {
    Say "starting BOS bot (labo)"
    Start-Process pythonw -ArgumentList "structure_bos_bot.py", "labo" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2l) 2026-10-09 (ChatGPT brief): the canonical REFERENCE LEDGER runner -
# virtual trades on Infinity's own feed, attached read-only, no order code
# path. Research data only (lab/reference_ledger_infinity.jsonl).
# 2026-10-23: the runner REFUSES to start while structure_bos_bot.py differs from its frozen snapshot ("ABORT drift"
# in lab/reference_infinity.log, since 2026-10-16). Relaunching it every 5 min wrote a "starting" line each time, and
# the notifier pushed "Redémarrage" to the owner ~270 times a day for a week. Re-freeze deliberately
# (review/freeze_reference_snapshot.py --refreeze); until then it is left alone.
$refLog = "C:/Projects/KinoliveLines/live/lab/reference_infinity.log"
$refDrift = (Test-Path $refLog) -and ((Get-Content $refLog -Tail 1) -like "*ABORT drift*")
if ((-not $refDrift) -and -not (ProcRunning "bos_reference_ledger.py infinity")) {
    Say "starting reference ledger runner (infinity)"
    Start-Process pythonw -ArgumentList "bos_reference_ledger.py", "infinity" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2k) 2026-10-08 (owner): the bot's OWN demo account 477508138 (package
# "reference": fixed lot, no scaling, no day cap, no kill line). Its
# progression chart is the reference indicator on the real chart. The nest
# record is "dedicated", so no copier ever trades it twice.
if (-not (BotRunning "u477508138")) {
    Say "starting BOS bot (reference u477508138)"
    Start-Process pythonw -ArgumentList "structure_bos_bot.py", "u477508138" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2j) Dad's real account: the DEFAULT instance, no argv (own debt ledger,
# package special_10). Same gap as Infinity above - never had a launch
# block, found and fixed the same day, before it was ever tested by a
# real restart. Must match the bare ".py" ending exactly, or this would
# also match kino/demo/valere/infinity's command lines.
if (-not (Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -match "structure_bos_bot\.py\s*$" })) {
    Say "starting BOS bot (bos / Dad, default account)"
    Start-Process pythonw -ArgumentList "structure_bos_bot.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2e) forward-observation ledger (narrow-stop flag + rolling-20 shadow state, informational)
if (-not (Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -like "*bos_forward_observer.py*" })) {
    Say "starting BOS forward observer"
    Start-Process pythonw -ArgumentList "bos_forward_observer.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2f) E016 liquidation shadow observer (OKX websocket latency logger, NO ORDERS, informational)
if (-not (Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -like "*liq_shadow.py*" })) {
    Say "starting liquidation shadow observer"
    Start-Process pythonw -ArgumentList "liq_shadow.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2g) pullback-chart touch logger (2026-10-07 forward test, read-only, NO ORDERS)
if (-not (Get-CimInstance Win32_Process |
        Where-Object { $_.CommandLine -like "*pb_touch_logger.py*" })) {
    Say "starting pullback touch logger"
    Start-Process pythonw -ArgumentList "pb_touch_logger.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
# 2c-bis) MARKET BOTS (owner 2026-10-15): an account also trades every market where its robot's
#   test made money AND beat random entries (live/owl_markets.py, the system rule). One bot per
#   account and market, "<variant>@<SYM>"; a bot stops itself when its market is no longer allowed.
try {
    $ml = & "C:\Users\Administrator\AppData\Local\Programs\Python\Python311\python.exe" (Join-Path $PSScriptRoot "owl_markets.py") --launch
    foreach ($m in @($ml)) {
        $m = "$m".Trim()
        if ($m -and -not (BotRunning $m)) {
            Say ("starting market bot " + $m)
            Start-Process pythonw -ArgumentList "structure_bos_bot.py", $m -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
        }
    }
} catch { Say ("market bots: " + $_) }
# 2c) the lab's variant twins (2026-09-28): every running entry in lab/twins.json
try {
    # (2026-09-29: the path used to hold a TAB instead of a backslash, so this
    #  block silently never ran - fixed, verified with a parse + Test-Path)
    $tw = Get-Content (Join-Path $PSScriptRoot "lab/twins.json") -Raw -ErrorAction Stop | ConvertFrom-Json
    foreach ($t in $tw.twins) {
        if ($t.status -ne "running") { continue }
        $pat = "*bos_paper_variant.py*" + $t.id + "*"
        if (-not (Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like $pat })) {
            Say ("starting lab twin " + $t.id)
            Start-Process pythonw -ArgumentList "bos_paper_variant.py", $t.id -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
        }
    }
} catch {}
# 2k) daemons found missing from this file on 2026-09-29 (owner: "make sure
#     the setup can survive a VPS restart"): the auto/manual mode switch
#     watcher, the harvest journal, the brick-size watch.
# 2026-09-29: the hourly proof refresh is a scheduled task (OwlProofRefresh);
# make sure it exists after a rebuild of the box
if (-not (Get-ScheduledTask -TaskName "OwlProofRefresh" -ErrorAction SilentlyContinue)) {
    Say "OwlProofRefresh task missing - see lab/proof_refresh.py"
}
# 2026-10-23: brick_watch.py is owned by the scheduled task "KL Brick Watch" (at logon, restarts it on failure);
# launching it here too gave TWO copies every day since 2026-10-22 (both write brick_watch.log/status).
# 2026-11-07 (owner: "pause the old lab, and make sure it doesn't come back after a reboot"): harvest_journal.py removed -
# the harvest bots are retired; its scheduled task "KL Harvest Journal" is disabled too
foreach ($extra in @("owl_mode_switch.py")) {
    if (-not (ProcRunning $extra)) {
        Say ("starting " + $extra)
        Start-Process pythonw -ArgumentList $extra -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
    }
}
# 2026-09-30 (owner): RETIRED - "just kill it". The flip+TOUCH twin
# reached -$90.41 over 118 trades, 61W/57L: it wins slightly more
# often than it loses and still bleeds, because its losers are wider.
# That confirms the 2026-09-11 tick audit (touch alone ~$0 net) with a
# real forward sample, which is all it was ever there to do.
# Do NOT revive: re-enabling it re-opens a question already answered
# twice. See review/ and the memory note mt5-bos-execution-audit.
# # 2d) paper twin of the flip+TOUCH rule (2026-09-11 audit comparison)
# if (-not (Get-CimInstance Win32_Process |
#         Where-Object { $_.CommandLine -like "*bos_paper_touch.py*" })) {
#     Say "starting BOS paper twin (flip+touch, virtual)"
#     Start-Process pythonw -ArgumentList "bos_paper_touch.py" `
#         -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
# }

# 2d) chart feed (aura chart data)
if (-not (ProcRunning "owl_chart_feed.py")) {
    Say "starting chart feed"
    Start-Process pythonw -ArgumentList "owl_chart_feed.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}

# 2b) STANDARD account 134499778 (nest id "std"): the old Owl instance
#     (owl_run_std.py) died on 2026-09-12 (disk full) and was never wanted
#     back - the account is hand-traded now. 2026-09-27: it runs the manual
#     desk instead, started by the mode/manual block above. Do not revive.
}   # end of "not VALERE_ONLY" (fleet terminals and bots)

# 3) OwlNest app server
# 2026-09-27: checked on its PORT, not only its process - a hung server
#     still has a process. No answer within 15 s -> stop it and start again.
$appStarted = $false
$appOk = $false
if (ProcRunning "owl_app_server.py") {
    try { $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8787/join" -TimeoutSec 15; $appOk = ($r.StatusCode -eq 200) } catch { $appOk = $false }
    if (-not $appOk) {
        Say "OwlNest not answering on 8787 - restarting it"
        Get-CimInstance Win32_Process | Where-Object { $_.Name -like "python*" -and $_.CommandLine -like "*owl_app_server.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false }
        Start-Sleep -Seconds 2
    }
}
if (-not (ProcRunning "owl_app_server.py")) {
    Say "starting OwlNest"
    Start-Process python -ArgumentList "owl_app_server.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
    $appStarted = $true
}
# ui_check after a (re)start, and at most every 6 h; a failure lands in this
# log where the notifier pushes it to the owner
$uiMark = "C:\Projects\KinoliveLines\live\owl_ui_check.log"
$uiDue = $appStarted -or (-not (Test-Path $uiMark)) -or (((Get-Date) - (Get-Item $uiMark).LastWriteTime).TotalHours -gt 6)
if ($uiDue) {
    if ($appStarted) { Start-Sleep -Seconds 12 }
    try {
        $p = Start-Process node -ArgumentList "review\ui_check.mjs" -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden -RedirectStandardOutput $uiMark -PassThru -Wait
        if ($p.ExitCode -ne 0) { Say ("UI CHECK FAILED (exit " + $p.ExitCode + ") - see owl_ui_check.log") } else { Say "ui_check OK" }
    } catch { Say ("ui_check could not run: " + $_) }
}

if (-not $VO) {   # VALERE_ONLY: manager, provisioner, publisher, copiers, chart/scanner feeds all open terminals
# 3b) OwlNest worker manager (one stats worker per registered user)
if (-not (ProcRunning "owl_nest_manager.py")) {
    Say "starting OwlNest manager"
    Start-Process python -ArgumentList "owl_nest_manager.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}

# 3b2) OwlNest provisioner (auto-builds terminals for new members)
if (-not (ProcRunning "owl_nest_provision.py")) {
    Say "starting OwlNest provisioner"
    Start-Process python -ArgumentList "owl_nest_provision.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}

}   # VALERE_ONLY pause (manager, provisioner)
# 3b3) phone push notifier (web-push from owl_manual.log events)
if (-not (ProcRunning "owl_push_notifier.py")) {
    Say "starting push notifier"
    Start-Process python -ArgumentList "owl_push_notifier.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
if (-not $VO) {   # VALERE_ONLY: publisher, copiers, chart/scanner feeds

# 3b4) master publisher + family copiers (2026-09-07 go-live: these
#      were missing here - a reboot silently stopped the mirroring)
if (-not (ProcRunning "owl_master_publisher.py")) {
    Say "starting master publisher"
    Start-Process pythonw -ArgumentList "owl_master_publisher.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
try {
    $users = Get-Content "C:\Projects\KinoliveLines\live\owl_nest_users.json" -Raw |
        ConvertFrom-Json
    foreach ($u in $users) {
        # 2026-09-14: a member running his OWN bot instance must NOT
        # also get a copier, or he would trade the same signal twice.
        if ($u.trade -eq $true -and $u.id -ne "kino" -and -not $u.dedicated) {
            if (-not (ProcRunning ("owl_copier.py " + $u.id))) {
                Say ("starting copier " + $u.id)
                Start-Process pythonw -ArgumentList ("owl_copier.py " + $u.id) `
                    -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
            }
        }
    }
} catch {
    Say ("copier revive failed: " + $_)
}

# 3b1) chart data for the other markets (2026-10-12): the chart's symbol switch reads it
if (-not (ProcRunning "owl_chart_multi.py")) {
    Say "starting multi-market chart feed"
    Start-Process pythonw -ArgumentList "owl_chart_multi.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}

# 3b2) setup scanner (2026-10-11): other markets, virtual trades only - reads prices, never trades
if (-not (ProcRunning "owl_scanner.py")) {
    Say "starting setup scanner"
    Start-Process pythonw -ArgumentList "owl_scanner.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}
}   # end of "not VALERE_ONLY" (services that open terminals)

# 3c0) FreeLLMAPI router (owner 2026-11-20): Kino's last backup brain, localhost:3001 only (robot_warm._freellm)
if ((Test-Path "C:\freellmapi_src\repo\server\dist\index.js") -and -not (ProcRunning "server\dist\index.js")) {
    Say "starting FreeLLMAPI"
    Start-Process node -ArgumentList "server\dist\index.js" -WorkingDirectory "C:\freellmapi_src\repo" -WindowStyle Hidden `
        -RedirectStandardOutput "C:\freellmapi_src\server.log" -RedirectStandardError "C:\freellmapi_src\server.err.log"
}

# 3c) Telegram alert daemon
if (-not (ProcRunning "owl_telegram.py")) {
    Say "starting Telegram daemon"
    Start-Process python -ArgumentList "owl_telegram.py" `
        -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden
}

# 4) demo fleet (each restart script brings its own terminal + bot)
# owner 2026-09-18: CROC kept, the rest retired. demo2 sat below its
# own $50 floor and could not enter at all.
# owner 2026-09-24: CROC retired too - -$163 (-33%) over ~30 days on a
# 64% win rate, because it has no stop-loss by design and its avg loss
# ($2.51) runs about 2x its avg win ($1.25), a ratio that 64% cannot
# clear. Positions closed flat, bot stopped. Empty on purpose - do NOT
# revive: same reasoning as sniper/halfdebt below.
$demos = @()
foreach ($d in $demos) {
    if (-not (ProcRunning $d.match)) {
        Say ("starting " + $d.match)
        powershell -NoProfile -ExecutionPolicy Bypass -File $d.script
    }
}
# 2026-09-27: the landing carousel shows REAL renders of the demo - refresh
#     them once a day (needs the app server up; ~20 s of headless Edge)
$shot = "C:\Projects\KinoliveLines\live\static\shot_home.png"
if (-not (Test-Path $shot) -or ((Get-Date) - (Get-Item $shot).LastWriteTime).TotalHours -gt 24) {
    Say "refreshing landing screenshots"
    try { Start-Process node -ArgumentList "review\landing_shots.mjs" -WorkingDirectory "C:\Projects\KinoliveLines\live" -WindowStyle Hidden } catch { Say ("landing shots failed: " + $_) }
}
Say "boot_all done"
$bootLock.ReleaseMutex()
