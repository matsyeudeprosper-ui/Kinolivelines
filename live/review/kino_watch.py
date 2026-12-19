"""kino_watch.py (2026-10-23, owner: "keep a permanent watch on my conversations with Kino to fix anything odd")

Prints what is NEW since the last run, compactly, for the watcher (Claude, on a /loop) to judge:
  - the owner's chats: every message (member / Kino / system / error) since the last watermark, with the chat id
  - chat_errors.log lines, commitment status changes, surprises, live calls (START/END/WHY)
State: study/kino_watch_state.json (watermark). --all shows the last 6 h regardless. --uid X watches another member.
"""
import io, json, os, re, sys, time, glob

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
LIVE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROB = os.path.join(LIVE, "robots")
STATE = os.path.join(os.path.dirname(LIVE), "study", "kino_watch_state.json")
UID = sys.argv[sys.argv.index("--uid") + 1] if "--uid" in sys.argv else "kino"
# 2026-10-27: one person can have several logins (robots/persons.json {"std": "kino"}) - his main chat lives on std,
# so watching uid "kino" alone missed every message of the night
try:
    _P = json.load(open(os.path.join(ROB, "persons.json"), encoding="utf-8"))
except Exception:
    _P = {}
_ROOT = _P.get(UID, UID)
UIDS = {_ROOT} | {u for u, r in _P.items() if r == _ROOT}
# 2026-11-12 (owner: "Pekos is me, to test Kino as a stranger"): watched too, but NOT in persons.json - Kino must keep
# treating Pekos as a stranger
if UID == "kino":
    UIDS |= {"pekos"}
now = time.time()
try:
    st = json.load(open(STATE, encoding="utf-8"))
except Exception:
    st = {}
since = now - 6 * 3600 if "--all" in sys.argv else float(st.get("t") or now - 6 * 3600)
hm = lambda t: time.strftime("%d/%m %H:%M", time.gmtime(float(t or 0)))
print("WATCH since %s UTC (now %s)" % (hm(since), hm(now)))

# 1 the chats
n = 0
for f in sorted(glob.glob(os.path.join(ROB, "chats", "*.json")), key=os.path.getmtime):
    try:
        c = json.load(open(f, encoding="utf-8"))
    except Exception:
        continue
    if c.get("uid") not in UIDS:
        continue
    M = [m for m in c.get("msgs") or [] if float(m.get("t") or 0) > since]
    if not M:
        continue
    print("\n== chat %s | thread: %s | robot: %s" % (c["id"], str(c.get("thread") or "")[:60], (c.get("robot") or {}).get("name")))
    if isinstance(c.get("mind"), dict) and c["mind"].get("pursuing"):
        print("   mind: pursuing %s | holding %s | next %s" % (str(c["mind"].get("pursuing"))[:70], str(c["mind"].get("holding"))[:50], str(c["mind"].get("next"))[:70]))
    for m in M:
        r = m.get("role")
        tag = {"user": "MEMBER", "ai": "KINO", "sys": "system", "card": "card", "demo": "chart", "result": "RESULT", "ideacard": "idea card",
               "moved": "moved", "setting": "setting", "proposal": "proposal", "image": "image", "doc": "doc"}.get(r, r)
        extra = []
        if m.get("err"):
            extra.append("ERROR")
        if m.get("event"):
            extra.append("on his own")
        if m.get("quick"):
            extra.append("quick")
        if m.get("night"):
            extra.append("night")
        if m.get("via"):
            extra.append(str(m["via"]))
        if r == "result":
            rr = m.get("result") or {}
            txt = "net %s over %s trades" % (rr.get("net"), rr.get("trades"))
        elif r == "ideacard":
            txt = str((m.get("card") or {}).get("summary") or "")[:200]
        else:
            txt = str(m.get("text") or m.get("kind") or "")[:600].replace("\n", " / ")
        print("  %s %-9s %s%s" % (hm(m.get("t")), tag, txt, (" [" + ", ".join(extra) + "]") if extra else ""))
        n += 1
print("\n%d new messages" % n)

# 2 errors
try:
    L = [l for l in io.open(os.path.join(ROB, "chat_errors.log"), encoding="utf-8", errors="replace").read().splitlines()
         if re.match(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ", l)]
    E = [l for l in L if time.mktime(time.strptime(l[:19], "%Y-%m-%d %H:%M:%S")) > since - time.timezone]
    if E:
        print("\n== chat errors (%d):" % len(E))
        for l in E[-8:]:
            print("  " + l[:220])
except Exception:
    pass

# 3 commitments
try:
    d = json.load(open(os.path.join(ROB, "kino_commitments.json"), encoding="utf-8"))
    C = [x for x in d.get("items") or [] if x.get("uid") in UIDS and (float(x.get("t") or 0) > since or float(x.get("done_t") or 0) > since)]
    if C:
        print("\n== commitments:")
        for x in C[-12:]:
            print("  %s [%s] %s %s | %s%s" % (hm(x["t"]), x["id"], x["kind"], x["status"].upper(), x["what"][:100], (" | " + str(x.get("how"))) if x.get("how") else ""))
except Exception:
    pass

# 4 surprises, plan, readings
try:
    S = [x for x in (json.load(open(os.path.join(ROB, "kino_surprise.json"), encoding="utf-8")).get("log") or []) if float(x["t"]) > since and (x.get("uid") is None or x.get("uid") in UIDS)]
    if S:
        print("\n== surprises:")
        for x in S[-6:]:
            print("  %s %s" % (hm(x["t"]), x["text"][:200]))
except Exception:
    pass
try:
    X = json.load(open(os.path.join(ROB, "kino_exec.json"), encoding="utf-8"))
    P = (X.get("plans") or [None])[-1]
    if P and float(P.get("t") or 0) > since:
        print("\n== new plan %s: %s" % (P["day"], " | ".join("[%s] %s" % (i["id"], i["what"][:80]) for i in P["items"])))
    R = (X.get("reviews") or [None])[-1]
    if R and float(R.get("t") or 0) > since:
        print("\n== new review %s: %s" % (R["day"], R["text"][:500]))
except Exception:
    pass
try:
    PS = json.load(open(os.path.join(ROB, "kino_person.json"), encoding="utf-8")).get(UID) or {}
    pr = [p for p in PS.get("preds") or [] if float(p.get("t") or 0) > since]
    if pr:
        print("\n== readings: %s" % ", ".join("%s->%s %s" % (p.get("next"), p.get("actual") or "?", "ok" if p.get("right") else ("MISS" if p.get("checked") else "")) for p in pr[-10:]))
except Exception:
    pass

# 5 live calls
try:
    L = [l.rstrip() for l in io.open(os.path.join(ROB, "live.log"), encoding="utf-8", errors="replace") if re.match(r"^\d{4}", l)]
    V = [l for l in L if time.mktime(time.strptime(l[:19], "%Y-%m-%d %H:%M:%S")) > since - time.timezone and (" START " in l or " END " in l or " WHY " in l)]
    if V:
        print("\n== calls:")
        for l in V[-6:]:
            print("  " + l[:160])
except Exception:
    pass

# 6 12-19 (owner: Kino mails without cards, "you Claude review his e-mails for some days"): every letter since the last look
try:
    sys.path.insert(0, ROB)
    import kino_mail as _KM
    _S = [x for x in (_KM._load().get("sent") or []) if float(x.get("t") or 0) > since
          and "[KINO-BRIDGE" not in str(x.get("subject") or "")]
    if _S:
        print("\n== emails he sent (review each: right person, true claims, honest price, no owner name):")
        for x in _S[-8:]:
            print("  -- %s  to %s | %s\n%s" % (hm(x.get("t")), x.get("to"), x.get("subject"),
                                              "\n".join("     " + l for l in str(x.get("text") or "").splitlines()[:40])))
except Exception as e:
    print("\n== emails: could not read (%s)" % str(e)[:80])

if "--all" not in sys.argv and "--peek" not in sys.argv:
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({"t": now, "ran": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))}, open(STATE, "w", encoding="utf-8"))

# 2026-10-29: the humanity numbers of the last 12 h (review/kino_humanity.py, logged to study/kino_humanity.csv)
try:
    import subprocess as _sp
    # 2026-11-28: the owner now lives in Kino Chat as pekos - measure him too (24 h: own messages are rarer there)
    for _hu, _hh in (("std", "12"), ("pekos", "24")):
        _o = _sp.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_humanity.py"), "--hours", _hh,
                      "--uid", _hu], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
        print("\n== " + "\n   ".join(l for l in _o.splitlines()[:3]))
except Exception:
    pass
# 2026-10-23: today's humanity scorecard on the real conversation (robots/kino_scorecard.py)
try:
    import sys as _sys, os as _os
    _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "robots"))
    import kino_scorecard as _KSC
    _S = _KSC.score_day("kino")
    print("\n== scorecard today: " + ", ".join("%s=%s" % (k, v) for k, v in _S.items() if k not in ("day", "uid")))
except Exception as _e:
    print("\n== scorecard: " + str(_e)[:80])
try:                                   # 2026-11-07 (owner: "keep me posted on Kino's conversations on social media")
    import kino_friends as _KFw
    _sl = _KFw.watch_lines(since)
    print("\n== SOCIAL since last watch: " + ("\n   " + "\n   ".join(_sl) if _sl else "nothing new"))
except Exception as _e:
    print("\n== social: " + str(_e)[:80])
try:                                   # 2026-11-07 (owner: "make sure these 3 run properly"): emails, postcards, friends
    import kino_work as _KWr
    print("\n== " + _KWr.routine_line())
except Exception as _e:
    print("\n== routine: " + str(_e)[:80])
# 2026-11-28 (owner: "build it" - the weekly friend-or-coach check): once a week the judge reads the real chats in the
# background (review/kino_quality.py --due, a few minutes); the watch shows the latest weekly averages from study/kino_quality.csv
try:
    import subprocess as _sq
    _sq.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "kino_quality.py"), "--due"],
              stdout=open(os.path.join(os.path.dirname(LIVE), "study", "kino_quality_last.txt"), "a", encoding="utf-8"),
              stderr=_sq.STDOUT, creationflags=getattr(_sq, "CREATE_NO_WINDOW", 0))
    _qr = [l for l in open(os.path.join(os.path.dirname(LIVE), "study", "kino_quality.csv"), encoding="utf-8").read().splitlines()
           if ",weekly" in l]
    if _qr:
        _hd = open(os.path.join(os.path.dirname(LIVE), "study", "kino_quality.csv"), encoding="utf-8").readline().strip().split(",")
        print("\n== QUALITY (weekly judge, 0-10): " + "  ".join("%s %s" % (k, v) for k, v in zip(_hd[3:], _qr[-1].split(",")[3:])))
except Exception as _e:
    print("\n== quality: " + str(_e)[:80])
