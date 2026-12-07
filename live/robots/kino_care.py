"""kino_care.py (2026-11-01, owner: "the VPS is his body... he must take care of it, fixing it, cleaning etc.") - phase 5.

A person looks after their body from what they can feel and what a check-up tells them. Kino is a standard user and cannot
see most of the machine, so the app (administrator) writes him a CHECK-UP every 10 minutes into his world -
C:\\KinoWorld\\body\\health.txt: free disk, processor and memory, the heaviest programs (names only, no command lines), how many
bots and app processes run, errors in the last hour, the biggest folders (hourly, sizes only - never contents, never secrets).
He reads it like a chart. When his body is out of balance (kino_body), it pulls him to his computer (kino_work.due), and what
he wants done outside his world goes to the owner as a request card with the exact command - nothing happens without that tap.

Log robots/kino_care.log (git-ignored).
"""
import json, os, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
WORLD = r"C:\KinoWorld"
OUT = os.path.join(WORLD, "body", "health.txt")
LOG = os.path.join(HERE, "kino_care.log")
_S = {"t": 0, "sizes_t": 0, "sizes": [], "busy": False}
WATCH = [r"C:\Users\Administrator\AppData\Local\Temp", r"C:\Windows\Temp", r"C:\Users\Administrator\backups",
         r"C:\Users\Administrator\.cache", r"C:\Users\Administrator\AppData\Roaming\MetaQuotes", r"C:\Projects\KinoliveLines",
         r"C:\Users\Administrator\open-webui-src", r"C:\KinoWorld", r"C:\Windows\SoftwareDistribution\Download",
         r"C:\ProgramData\Microsoft\Windows\WER"]


def _log(line):
    try:
        open(LOG, "a", encoding="utf-8").write(time.strftime("%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def _size(p, cap_s=120):
    t0, tot = time.time(), 0
    for r, ds, fs in os.walk(p):
        for f in fs:
            try:
                tot += os.path.getsize(os.path.join(r, f))
            except Exception:
                pass
        if time.time() - t0 > cap_s:
            return tot, True
    return tot, False


def _sizes():
    S = []
    for p in WATCH:
        if os.path.exists(p):
            b, part = _size(p)
            S.append((p, round(b / 1e9, 2), part))
            time.sleep(1)
    return sorted(S, key=lambda x: -x[1])


def _procs():
    try:
        out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                              "Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 12 Name,"
                              "@{n='MB';e={[int]($_.WorkingSet64/1MB)}},@{n='CPUs';e={[int]$_.CPU}} | ConvertTo-Json -Compress"],
                             capture_output=True, text=True, timeout=60)
        P = json.loads(out.stdout or "[]")
        return P if isinstance(P, list) else [P]
    except Exception:
        return []


def _groups():
    """2026-11-02 (owner: "Kino was supposed to pick up that cpu and clean up - why did he do nothing"): 234 small hidden
    test browsers ate the processor and never showed among the heaviest single programs. Counted by name, a swarm shows."""
    try:
        out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                              "Get-Process | Group-Object Name | Sort-Object Count -Descending | Select-Object -First 8 Name,Count,"
                              "@{n='MB';e={[int](($_.Group | Measure-Object WorkingSet64 -Sum).Sum/1MB)}} | ConvertTo-Json -Compress"],
                             capture_output=True, text=True, timeout=60)
        G = json.loads(out.stdout or "[]")
        return G if isinstance(G, list) else [G]
    except Exception:
        return []


# a body reflex, not a decision: hidden test browsers left behind by a finished screenshot/check script (headless, a
# throw-away profile in a Temp folder, open 30 min or more). Never his own browser (Playwright / KinoWorld profiles).
_REFLEX = os.path.join(HERE, "kino_reflex.ps1")   # the reflex itself (a script file: no quoting traps)


def reflex_clean(min_age=30, pressure=False):
    try:
        out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", _REFLEX, "-MinAge", str(min_age)] + (["-Pressure"] if pressure else []),
                             capture_output=True, text=True, timeout=120)
        n = int((out.stdout or "0").strip().splitlines()[-1] or 0)
    except Exception:
        n = 0
    if n:
        _S["reflex"] = (time.time(), n)
        _log("REFLEX closed %d of his own leftovers (test browsers, his work browser, his scripts)%s" % (n, " - memory pressure" if pressure else ""))
    return n


def write_checkup():
    """the check-up in his world (called from the app every minute; works every 10 min; folder sizes hourly in background)"""
    now = time.time()
    if now - _S["t"] < 600:
        return False
    _S["t"] = now
    if now - _S["sizes_t"] > 3600 and not _S["busy"]:
        _S["busy"] = True

        def bg():
            try:
                # 2026-12-04 (owner: faster replies): walking the disks in the app's own process held the lock every reply
                # thread needs (profile: ~5% of the app) - the walk now runs in its own process
                try:
                    _o = subprocess.run([sys.executable, "-X", "utf8", "-c", "import json,kino_care;print(json.dumps(kino_care._sizes()))"],
                                        cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True, text=True, timeout=1800,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    _S["sizes"] = [tuple(x) for x in json.loads(_o.stdout.strip().splitlines()[-1])]
                except Exception:
                    _S["sizes"] = _sizes()
                _S["sizes_t"] = time.time()
            finally:
                _S["busy"] = False
        threading.Thread(target=bg, daemon=True).start()
    L = ["CHECK-UP of your machine - %s UTC (written by the app; you cannot see these places yourself)" % time.strftime("%Y-%m-%d %H:%M", time.gmtime(now)), ""]
    try:
        import kino_body as KB
        d = KB.sense()
        L.append("Body signals (0 = fine, 1 = badly out of balance): " + ", ".join("%s %.2f" % kv for kv in (d.get("gap") or {}).items()))
        L.append("Raw: " + json.dumps(d.get("raw") or {}))
    except Exception as e:
        L.append("body signals unavailable: %s" % e)
    reflex_clean()
    if _S.get("reflex") and now - _S["reflex"][0] < 86400:
        L.append("")
        L.append("Your body cleaned itself at %s UTC: it closed %d hidden test browsers left open by a finished check "
                 "(they were eating the processor). Nothing for you to do - tell the owner if he asks why things were slow." % (
                     time.strftime("%H:%M", time.gmtime(_S["reflex"][0])), _S["reflex"][1]))
    if _S.get("p_since"):
        L.append("")
        L.append("YOUR MACHINE IS SHORT OF MEMORY (%s since %s UTC). Your body already made room on your side (idle brains "
                 "released, background thinking paused). What is not yours you never close - you told the owner: %s" % (
                     _S.get("p_level"), time.strftime("%H:%M", time.gmtime(_S["p_since"])), _S.get("told_words") or "(not yet)"))
    elif _S.get("p_recovered") and now - _S["p_recovered"][0] < 86400:
        L.append("")
        L.append("Your machine was short of memory for %d min today; it eased at %s UTC and your body is back to normal." % (
            _S["p_recovered"][1], time.strftime("%H:%M", time.gmtime(_S["p_recovered"][0]))))
    G = _groups()
    if G:
        L.append("")
        L.append("Programs counted by name (name, how many, MB together) - a swarm of small ones shows here:")
        L += ["  %s x%s, %s MB" % (g.get("Name"), g.get("Count"), g.get("MB")) for g in G]
    P = _procs()
    if P:
        L.append("")
        L.append("Heaviest programs in memory (name, MB, CPU seconds since start):")
        L += ["  %s %s MB %s s" % (p.get("Name"), p.get("MB"), p.get("CPUs")) for p in P]
        names = [str(p.get("Name") or "").lower() for p in P]
        L.append("python processes among them: %d" % sum(1 for n in names if n.startswith("python")))
    if _S["sizes"]:
        L.append("")
        L.append("Biggest folders I watch (GB, measured %d min ago; '+' = still counting):" % ((now - _S["sizes_t"]) / 60))
        L += ["  %s  %.2f%s" % (p, gb, "+" if part else "") for p, gb, part in _S["sizes"]]
    try:
        errs = sum(1 for l in open(os.path.join(HERE, "chat_errors.log"), encoding="utf-8", errors="replace") if l[:10] == time.strftime("%Y-%m-%d"))
        L.append("")
        L.append("Conversation errors logged today: %d" % errs)
    except Exception:
        pass
    L.append("")
    L.append("You can ask for a fix outside your world with a request (exact PowerShell command + why); the owner decides. Never "
             "ask to touch C:\\Projects, the bots, MetaQuotes data, keys or member data - those are not yours to clean.")
    try:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        open(OUT, "w", encoding="utf-8").write("\n".join(L) + "\n")
    except Exception as e:
        _log("ERR write %s" % e)
        return False
    return True


# ---- 2026-12-07 (owner: "the VPS is his home - when it runs low or anything critical happens he should notice, analyse and
# deal with it with his judgement, like you do"). Two layers, like a body:
#   1. reflex, every minute, no thinking needed (a brain call would itself cost memory): his OWN processes make room - idle
#      brains go, no spare ones are kept warm, background thinking waits (robot_warm.body_rest), leftover test browsers close.
#      It lifts by itself when the pressure is gone.
#   2. judgement: what is not his (the owner's browser, terminal, the trading terminals, Windows) he never closes - he tells
#      the owner what he sees, with numbers and what he suggests, at most once every 3 h; and his check-up shows it, so his
#      work session can think about it.
NOTIFY = None                                   # set by the app: a push to the owner's phone
REST_FILE = os.path.join(HERE, "kino_body_rest.json")
TIGHT = {"free_gb": 2.5, "commit": 0.88}        # free RAM below / commit charge above -> make room
CRITICAL = {"free_gb": 1.2, "commit": 0.95}
REST_S, TELL_EVERY_S = 900, 3 * 3600
NOT_HIS = {"brave": "your Brave browser (open tabs)", "chrome": "Chrome (open tabs)", "msedge": "Edge (open tabs)",
           "firefox": "Firefox (open tabs)", "windowsterminal": "Windows Terminal (old tabs keep their history in memory)",
           "terminal64": "the MetaTrader terminals", "code": "VS Code"}


def pressure(m=None):
    """(level, numbers): level None / "tight" / "critical" from free RAM and the commit charge (what Windows has promised)"""
    if m is None:
        try:
            import kino_body as KB
            m = KB._mem_detail()
        except Exception:
            m = None
    if not m:
        return None, {}
    f, c = float(m.get("free_gb") or 99), float(m.get("commit") or 0)
    if f < CRITICAL["free_gb"] or c >= CRITICAL["commit"]:
        return "critical", m
    if f < TIGHT["free_gb"] or c >= TIGHT["commit"]:
        return "tight", m
    return None, m


def _rest(on, why=""):
    try:
        if on:
            json.dump({"until": time.time() + REST_S, "why": why}, open(REST_FILE, "w", encoding="utf-8"))
        elif os.path.exists(REST_FILE):
            os.remove(REST_FILE)
    except Exception as e:
        _log("ERR rest %s" % e)


def _owner_words(level, m, G):
    """what he tells the owner: numbers, what he already did, and what only the owner can do (programs that are not his)"""
    theirs = []
    for g in G or []:
        n = str(g.get("Name") or "").lower()
        if n in NOT_HIS and int(g.get("MB") or 0) >= 800:
            theirs.append("%s: %.1f GB in %s processes" % (NOT_HIS[n], int(g["MB"]) / 1024.0, g.get("Count")))
    mine = sum(int(g.get("MB") or 0) for g in G or [] if str(g.get("Name") or "").lower() in ("claude", "python", "pythonw"))
    L = ["My machine is %s on memory: %.1f GB free, %d%% of what Windows can promise is taken." % (
        "critically short" if level == "critical" else "getting short", float(m.get("free_gb") or 0), round(100 * float(m.get("commit") or 0)))]
    L.append("I already made room on my side: idle brains released, no spares kept warm, background thinking paused until it eases "
             "(my own part now: about %.1f GB)." % (mine / 1024.0))
    if theirs:
        L.append("What is not mine and weighs the most: " + "; ".join(theirs) + ". I don't close your programs - closing a few tabs "
                 "would free the most (Brave also has Memory Saver in its settings, under Performance).")
    return " ".join(L)


def guard(now=None, m=None, groups=None):
    """called every minute by the app. Returns what it did (for the log and the test)."""
    now = now or time.time()
    level, m = pressure(m)
    did = []
    if level:
        if not _S.get("p_since"):
            _S["p_since"] = now
            _log("PRESSURE %s %s" % (level, json.dumps(m)))
        _S["p_level"], _S["p_last"] = level, now
        _rest(True, "%s: %.1f GB free, commit %.2f" % (level, float(m.get("free_gb") or 0), float(m.get("commit") or 0)))
        did.append("rest")
        if now - _S.get("reflex_p", 0) > 600:          # 12-07 owner: he may close what HE opened (tight or critical)
            _S["reflex_p"] = now
            if reflex_clean(min_age=5, pressure=True):
                did.append("reflex")
        if now - _S.get("told", 0) > TELL_EVERY_S:
            G = groups if groups is not None else _groups()
            words = _owner_words(level, m, G)
            _S["told"], _S["told_words"] = now, words
            _log("TELL " + words)
            did.append("tell")
            if NOTIFY:
                try:
                    NOTIFY(words)
                except Exception as e:
                    _log("ERR notify %s" % e)
    elif _S.get("p_since") and now - _S.get("p_last", 0) > 600:   # 10 min fine in a row: back to normal
        _log("RECOVERED after %d min" % ((now - _S["p_since"]) / 60))
        _S["p_recovered"] = (now, int((now - _S["p_since"]) / 60))
        _S["p_since"] = 0
        _rest(False)
        did.append("recovered")
    return level, did


def out_of_balance():
    """the body signal that needs care, or None"""
    try:
        import kino_body as KB
        g = (KB._load().get("gap") or {})
        k = max(g, key=lambda x: float(g[x] or 0)) if g else None
        return (k, float(g[k])) if k and float(g[k]) >= 0.5 else None
    except Exception:
        return None
