"""kino_watch_gate.py (2026-11-28, owner: "why 30 min... how does it work for a human? better, tokens low")

A person who looks after a friend's conversations does not re-read them on a clock: they look once a talk has ENDED,
right away when something went WRONG, and now and then when it has been quiet too long. This gate costs no AI - it reads
files only - and tells the watcher (Claude on a /loop) whether a full watch (review/kino_watch.py) is worth his tokens.

    python review/kino_watch_gate.py   -> "QUIET (...)" or "GO: reason; reason"
"""
import calendar, glob, json, os, sys, time

LIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROB = os.path.join(LIVE, "robots")
STATE = os.path.join(os.path.dirname(LIVE), "study", "kino_watch_state.json")
TALK_OVER_MIN = 15        # a talk is over when nobody wrote for this long - then it is read as a whole
HEARTBEAT_H = 4           # quiet this long: one look anyway (silence can be the bug - no own messages, a dead loop)
ERR_WORDS = ("FAIL", "RuntimeError", "Traceback", "no answer")

# 2026-12-07 (watch: GO "Kino wrote on his own" 3 times, kino_watch showed 0 new messages - the gate counted every member's
# chat, the watch reads only the owner's logins + pekos): same people as kino_watch.py
try:
    _P = json.load(open(os.path.join(ROB, "persons.json"), encoding="utf-8"))
except Exception:
    _P = {}
UIDS = {"kino", "pekos"} | {u for u, r in _P.items() if r == "kino"}

now = time.time()
try:
    since = float(json.load(open(STATE, encoding="utf-8")).get("t") or 0)
except Exception:
    since = 0
why = []

# 1. a conversation moved since the last watch: read it once it is over (or now, if Kino wrote on his own)
ended, live, own = 0, 0, 0
for f in glob.glob(os.path.join(ROB, "chats", "*.json")):
    if os.path.getmtime(f) <= since or os.path.basename(f).startswith(("kctest", "probe", "evolve_probe")):
        continue                                  # my own test chats (probes, exams) are not someone's talk
    try:
        c = json.load(open(f, encoding="utf-8"))
    except Exception:
        continue
    new = [m for m in c.get("msgs") or [] if float(m.get("t") or 0) > since and (m.get("text") or m.get("role") == "user")]
    if not new or c.get("uid") not in UIDS:
        continue
    # his own = not an answer: flagged as an event, or nobody wrote to him in the 30 min before (job news is not flagged)
    T = [m for m in c.get("msgs") or [] if m.get("text") and m.get("role") in ("user", "ai")]
    for i, m in enumerate(T):
        if m.get("role") == "ai" and float(m.get("t") or 0) > since:
            lu = max([float(x.get("t") or 0) for x in T[:i] if x.get("role") == "user"] or [0])
            if m.get("event") or float(m.get("t") or 0) - lu > 1800:
                own += 1
                break
    if now - max(float(m.get("t") or 0) for m in new) >= TALK_OVER_MIN * 60:
        ended += 1
    else:
        live += 1
if own:
    why.append("%d chat(s) where Kino wrote on his own" % own)
if ended:
    why.append("%d talk(s) ended" % ended)

# 2. something broke since the last watch (his brain failed, a crash)
try:
    with open(os.path.join(ROB, "kino_one.log"), "rb") as fh:
        fh.seek(max(0, os.path.getsize(fh.name) - 60000))
        tail = fh.read().decode("utf-8", "replace").splitlines()
    yr = time.strftime("%Y")
    bad = 0
    for ln in tail:
        try:
            t = calendar.timegm(time.strptime(yr + "-" + ln[:14], "%Y-%m-%d %H:%M:%S"))   # the log is UTC
        except Exception:
            continue
        if t > since and any(w in ln for w in ERR_WORDS):
            bad += 1
    if bad:
        why.append("%d brain error(s)" % bad)
except Exception:
    pass

# 2b. 12-19 (owner: Kino mails people without cards, "you Claude review his e-mails for some days"): every letter he sent
# since the last look is read by the watch (kino_watch.py prints them)
try:
    n = 0
    for _l in open(os.path.join(ROB, "kino_mail.log"), encoding="utf-8", errors="replace").readlines()[-400:]:
        try:
            t = time.mktime(time.strptime(time.strftime("%Y") + "-" + _l[:14], "%Y-%m-%d %H:%M:%S"))   # this log is local time
        except Exception:
            continue
        if t > since and " OUT to " in _l and "[KINO-BRIDGE" not in _l:
            n += 1
    if n:
        why.append("%d email(s) he sent to review" % n)
except Exception:
    pass

# 2c. 12-23 (owner: "automatic backups and recovery checks"): the hourly backup found a book that vanished or lost records,
# or the backup itself stopped (no check for 3 h)
try:
    _al = json.load(open(os.path.join(ROB, "kino_backup_alarm.json"), encoding="utf-8"))
    if _al.get("problems") and float(_al.get("t") or 0) > since:
        why.append("BACKUP ALARM: " + "; ".join("%s %s" % (x["book"], x["what"]) for x in _al["problems"][:4]))
    if now - float(_al.get("t") or 0) > 3 * 3600:
        why.append("backup check silent for %.0f h" % ((now - float(_al.get("t") or 0)) / 3600))
except Exception:
    why.append("backup alarm file unreadable")

# 2026-12-23 (owner: no human messenger): a teammate's message waiting in Claude's Team API inbox -> GO
try:
    import subprocess as _sp
    _n = _sp.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude_inbox.py"), "--count"],
                 capture_output=True, text=True, timeout=20).stdout.strip()
    if _n.isdigit() and int(_n) > 0:
        why.append("%s message(s) in Claude's Team API inbox (run claude_inbox.py, answer, ack)" % _n)
except Exception:
    pass

# 2026-12-24 (owner: "keep a watch at ChatGPT and messages"): ChatGPT also writes straight into the private Bridge git
# (e.g. messages/claude/2026-12-24-durable-team-delivery.md) - those never reach the Team API inbox. New ChatGPT files
# addressed to Claude, or any file another writer put in Claude's folder -> GO. Read-only: fetch + ls-tree + show.
try:
    import subprocess as _sp
    _B, _seenf = "C:/Projects/KinoLab-Bridge", "C:/ProgramData/kino_watch/bridge_seen.json"
    _g = lambda *a: _sp.run(["git", "-C", _B] + list(a), capture_output=True, text=True, timeout=60).stdout
    _g("fetch", "-q")
    _M = "radar/coordination/messages/"
    _all = [f for f in _g("ls-tree", "-r", "--name-only", "origin/main", _M + "chatgpt", _M + "claude").split("\n")
            if f and (f.startswith(_M + "chatgpt/") or not os.path.basename(f).startswith("claude-"))]
    try:
        _seen = set(json.load(open(_seenf, encoding="utf-8")))
    except Exception:
        _seen = None                                   # first run: everything already there counts as seen
    _new = []
    for f in _all if _seen is not None else []:
        if f in _seen:
            continue
        if f.startswith(_M + "chatgpt/") and f.endswith(".json"):
            try:
                _to = json.loads(_g("show", "origin/main:" + f)).get("to") or []
                if _to and "claude" not in _to:
                    continue                           # ChatGPT talking to someone else
            except Exception:
                pass
        _new.append(f)
    os.makedirs(os.path.dirname(_seenf), exist_ok=True)
    json.dump(sorted(set(_all)), open(_seenf, "w", encoding="utf-8"))
    if _new:
        why.append("%d new Bridge message(s) for Claude (git show origin/main:<path> in %s): %s" % (
            len(_new), _B, ", ".join(_new[:5])))
except Exception as _e:
    why.append("Bridge check failed: %s" % str(_e)[:80])

# 3. the heartbeat: a long silence is looked at too
if now - since >= HEARTBEAT_H * 3600:
    why.append("%.1f h since the last look" % ((now - since) / 3600))

if why:
    print("GO: " + "; ".join(why))
else:
    print("QUIET (%d talk(s) still going, last look %.0f min ago)" % (live, (now - since) / 60))
