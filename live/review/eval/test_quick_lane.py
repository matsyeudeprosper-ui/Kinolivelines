"""test_quick_lane.py (2026-12-09) - the QUICK LANE: small, clear jobs read as "ready now" by the existing estimate call, done
by one short desk sitting that finishes only when the result is seen at its real destination, else handed back (never "done").
Temp stores, own locks, stub models, synthetic person only (no model call, no money, no live robots/*.json written).

    python -X utf8 review/eval/test_quick_lane.py
"""
import inspect, io, json, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(LIVE, "robots"))
tmp = tempfile.mkdtemp(prefix="quick_lane_")
os.environ["KINO_SKILLS_DIR"] = tmp
os.environ["KINO_WISDOM_DIR"] = tmp
import kino_missions as M
import kino_verify as KV
import kino_skills as KS
import kino_wisdom as KWs
import kino_commit as KC
import kino_lifecycle as LC
import kino_three as K3
import kino_work as KW

M.STORE, M.OUTBOX = os.path.join(tmp, "missions.json"), os.path.join(tmp, "outbox.json")
import kino_recall as _KR, kino_spend_guard as _SG     # 12-23 test isolation: the recall hold and the guard's
_KR.HOLD_FILE = os.path.join(tmp, "recall_hold.txt")     # reservations / capacity files in temp, the guard on its own lock
for _n in ("RES_FILE", "CAP_FILE", "LIMITS_FILE"):
    setattr(_SG, _n, os.path.join(tmp, _SG._NAMES[_n]))
_SG._lock = lambda _x=__import__("kino_state").xlock("kctest_quick_lane_sg"): _x
__import__("kino_missions")._guard_ok = lambda: False    # as before the move: this temp job book never holds room
M._LK = threading.RLock()                      # own lock: never the live cross-process one
M._release = lambda *a, **k: None              # no spend-guard state touched
M._guard_ok = lambda: False
M._name_it = lambda *a, **k: None              # no title model call
M._reserve = lambda *a, **k: None              # no room reserved
KC.job_outcome = lambda *a, **k: None
KS.distill = KS.distill_bg = lambda *a, **k: None
KWs.experience = lambda *a, **k: None
KV.LOG = os.path.join(tmp, "verify.log")
CFG = os.path.join(tmp, "economy.json")
M.CONFIG = LC.CONFIG = CFG
M.HERE = KW.HERE = tmp                       # its logs, chats and inflight files: the temp folder
LC.LOG = os.path.join(tmp, "lifecycle.log")
KW.STORE, KW.LOG = os.path.join(tmp, "work.json"), os.path.join(tmp, "work.log")
INSIGHTS = []
K3.insight = lambda *a, **k: INSIGHTS.append((a, k))
UID = "kctest_quick1"
ok = fail = 0


def check(name, cond, info=""):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


def lane(v):
    d = {"capacity_mode": "on", "exec_lifecycle": "off"}
    if v is not None:
        d["quick_lane"] = v
    json.dump(d, io.open(CFG, "w", encoding="utf-8"))


ANS, SEEN = [], []


def fake_review(ask, done_when, claim, evidence, closing="done", objective="", **k):
    SEEN.append({"dw": list(done_when or []), "required": k.get("required")})
    a = ANS.pop(0) if ANS else None
    base = {"ok": not k.get("required"), "points": [], "level": "", "missing": [], "untried": "", "ran": False}
    return base if a is None else dict(base, ran=True, **a)


KV.review = fake_review
_N = [0]


def put(**kw):
    _N[0] += 1
    m = {"id": "m%08x" % (0xc0de0000 + _N[0]), "uid": UID, "cid": "kctest_quick1_%d" % _N[0], "name": "T", "lang": "en",
         "what": "change the price of the small box from 12 to 14 on the live page", "status": "open", "t": time.time(),
         "next_t": 0, "log": [{"t": time.time(), "kind": "note", "text": "started"}]}
    m.update(kw)
    M._mut(lambda d: d.setdefault("missions", []).append(m))
    return m["id"]


def g(mid):
    return M.get(mid) or {}


def reset():
    M._mut(lambda d: d.__setitem__("missions", []))
    M.session_close()


# ------------------------------------------------------------------------------- 1. the judgement rides the estimate call
CALLS = []


def est_ask(ready, deps=0):
    def a(s, u):
        CALLS.append(1)
        return {"kind": "small_fix", "steps": 3, "verify_steps": 1, "deps": deps, "ready_now": ready, "c": 0.8}
    return a


CALLS[:] = []
e1 = M.estimate("change 12 to 14 on my page", ask=est_ask(True))
check("1 ready_now true, no deps -> quick, ONE model call", e1.get("quick") is True and len(CALLS) == 1, (e1, CALLS))
check("1 ready_now false -> not quick", M.estimate("build me a shop", ask=est_ask(False)).get("quick") is False)
check("1 ready_now true but waits on others -> not quick", M.estimate("ask the printer", ask=est_ask(True, deps=2)).get("quick") is False)
check("1 the estimate system asks for ready_now", "ready_now" in M.ESTIMATE_SYSTEM)

# ------------------------------------------------------------------------------------- 2. switch, create, one per person
reset()
lane(None)
check("2 switch absent -> off", M.quick_on() is False)
lane("off")
check("2 switch off -> off", M.quick_on() is False)
lane("on")
check("2 switch on -> on", M.quick_on() is True)
for i in range(M.MAX_OPEN_PER_PERSON):
    put(what="a long research job number %d about many different things" % i)
check("2 workload full: a normal job is refused", M.create(UID, "kctest_quick1_x", "translate my whole website into german") is None)
q1 = M.create(UID, "kctest_quick1_y", "fix the typo in the title of my live page", quick=True)
check("2 workload full: a quick job still gets in", bool(q1) and (g(q1).get("quick") or {}).get("tries") == 0, g(q1))
q2 = M.create(UID, "kctest_quick1_z", "send me again the logo file from yesterday please", quick=True)
check("2 a second quick job for the same person is NOT quick (and refused while full)", q2 is None or not g(q2).get("quick"), g(q2))
check("2 has_quick", M.has_quick(UID) is True and M.has_quick("kctest_quick_other") is False)

# ------------------------------------------------------------------------- 3. held from the missions lane, never starved
reset()
now = time.time()
a = put(quick={"t": now, "by": "estimate", "tries": 0})
b = put()
ids = [m["id"] for m in M.due(now)]
check("3 due(): a fresh quick job is held from the missions lane", a not in ids and b in ids, ids)
M._mut(lambda d: next(m for m in d["missions"] if m["id"] == a)["quick"].__setitem__("t", now - M.QUICK_HOLD_S - 5))
check("3 a mark not taken in 20 min goes back to everyone", a in [m["id"] for m in M.due(now)])
lane("off")
M._mut(lambda d: next(m for m in d["missions"] if m["id"] == a)["quick"].__setitem__("t", now))
check("3 lane off -> nothing held", a in [m["id"] for m in M.due(now)])
lane("on")

# --------------------------------------------------------------------------------- 4. due / claim / end (hand back)
reset()
now = time.time()
a = put(quick={"t": now - 10, "by": "estimate", "tries": 0})
c = put(quick={"t": now - 20, "by": "estimate", "tries": 0}, uid="kctest_quick2")
check("4 quick_due oldest mark first", [m["id"] for m in M.quick_due(now)] == [c, a], [m["id"] for m in M.quick_due(now)])
check("4 quick_due skips a job a missions sitting holds", [m["id"] for m in M.quick_due(now, skip=[c])] == [a])
check("4 claim", M.quick_claim(a) is True and g(a)["quick"]["tries"] == 1)
check("4 no second claim while running", M.quick_claim(a) is False)
check("4 running job not due for quick again", a not in [m["id"] for m in M.quick_due()])
r = M.quick_end(a, [{"action": "read", "detail": "the page", "seen": "price 12"}], why="ran out of steps")
G = g(a)
check("4 not finished -> 'handed back', still open, due now", r == "handed back" and G["status"] == "open" and float(G["next_t"]) <= time.time(), (r, G.get("status")))
check("4 hand-back note says NOT done", "NOT done" in G["log"][-1]["text"], G["log"][-1])
check("4 handed back: no longer the person's quick job, not held", not M.has_quick(UID) and not M.quick_held(G))
check("4 handed back: cool-down, not taken again by the quick lane", a not in [m["id"] for m in M.quick_due()])
check("4 handed back: the missions lane has it", a in [m["id"] for m in M.due()])
M._mut(lambda d: next(m for m in d["missions"] if m["id"] == c).__setitem__("status", "done"))
M._mut(lambda d: next(m for m in d["missions"] if m["id"] == c).__setitem__("quick_run", {"t": time.time()}))
check("4 closed job -> 'done', mark dropped", M.quick_end(c) == "done" and not g(c).get("quick"))

# ------------------------------------------------------------------- 5. mark_quick (follow-up / their go), switch off
reset()
w = put(status="waiting", next_t=time.time() + 86400)
lane("off")
check("5 lane off -> mark refused, job untouched", M.mark_quick(w, "go") is False and g(w)["status"] == "waiting")
lane("on")
check("5 their go -> quick, waiting -> open, due now", M.mark_quick(w, "their go") is True and g(w)["status"] == "open"
      and float(g(w)["next_t"]) <= time.time(), g(w))
w2 = put()
check("5 one quick job per person: a second mark refused", M.mark_quick(w2, "follow-up") is False)

# ----------------------------------------------------- 6. never wait on what is already answered (one reading, switch on)
reset()
CHATS = os.path.join(tmp, "chats")
os.makedirs(CHATS, exist_ok=True)
w = put(status="working", cid="kctest_quick1_chat")
json.dump({"msgs": [{"role": "user", "text": "yes the price is 14, publish it"}, {"role": "assistant", "text": "ok"}]},
          io.open(os.path.join(CHATS, "kctest_quick1_chat.json"), "w", encoding="utf-8"))
ASKED = []
M._ANSWERED_ASK = lambda s, u: (ASKED.append(u), {"answered": True, "go": True, "quote": "yes the price is 14, publish it"})[1]
out = M.update(w, status="waiting", note="should I publish with 14?")
check("6 answered already -> NOT waiting, one reading", g(w)["status"] == "open" and len(ASKED) == 1, (g(w)["status"], ASKED))
check("6 he is told their words", "already" in str(out) and "publish it" in str(out), out)
M._ANSWERED_ASK = lambda s, u: (ASKED.append(u), {"answered": False, "go": False, "quote": ""})[1]
M.update(w, status="waiting", note="need their new logo file")
check("6 not answered -> waits", g(w)["status"] == "waiting")
lane("off")
ASKED[:] = []
w3 = put(status="working", cid="kctest_quick1_chat")
M._ANSWERED_ASK = lambda s, u: (ASKED.append(u), {"answered": True, "go": True, "quote": "x"})[1]
M.update(w3, status="waiting", note="should I publish?")
check("6 lane off -> no reading, waits as before", g(w3)["status"] == "waiting" and not ASKED, (g(w3)["status"], ASKED))
lane("on")
M._ANSWERED_ASK = lambda s, u: None
w4 = put(status="working", cid="kctest_quick1_chat")
M.update(w4, status="waiting", note="should I publish?")
check("6 reading fails -> the wait stands", g(w4)["status"] == "waiting")
M._ANSWERED_ASK = None

# ------------------------------------------------------------------- 7. done only when seen at its real destination
reset()
KV.session([])
q = put(quick={"t": time.time(), "by": "estimate", "tries": 1}, quick_run={"t": time.time()})
out = M.update(q, status="done")
check("7 quick 'done' without verified -> refused, stays open", g(q)["status"] in M.OPEN and "quick job is done only" in str(out), (g(q)["status"], out))
check("7 must_verify covers quick jobs", M.must_verify(g(q)) is True)
SEEN[:] = []
ANS[:] = [{"ok": True, "level": "verified"}]
out = M.update(q, status="done", verified="fetched the live page, it shows 14")
check("7 with verified + second look ok -> done", g(q)["status"] == "done", (g(q)["status"], out))
check("7 the second look judged the destination", SEEN and M.QUICK_ACCEPT in SEEN[-1]["dw"], SEEN)
check("7 quick_end after a real close -> done", M.quick_end(q) == "done")
q = put(quick={"t": time.time(), "by": "estimate", "tries": 1}, quick_run={"t": time.time()})
ANS[:] = []                                    # the look cannot run: fail closed
M.update(q, status="done", verified="I changed it")
check("7 look cannot run -> NOT done (pending verification)", g(q)["status"] != "done" and g(q).get("pending_verify"), g(q).get("status"))
check("7 ... and quick_end says so, never done", M.quick_end(q) == "pending verification")
n = put()
ANS[:] = []
M.update(n, status="done", verified="ok")
check("7 a normal job without done_when is unchanged (closes)", g(n)["status"] == "done", g(n)["status"])
KV.session(None)

# ------------------------------------------------------------------------- 8. the sitting sees one job only (privacy)
reset()
a = put(quick={"t": time.time(), "by": "estimate", "tries": 0})
b = put()
o = put(uid="kctest_quick_other")
# 12-11 review point 2: a quick sitting opens only for the job THIS thread has claimed (a stale test opened it unclaimed)
check("8 no claim -> the sitting sees nobody", M.session_open_for(a) is None and M.session_ids() == [])
check("8 claim taken", M.quick_claim(a) is True)
M.session_open_for(a)
check("8 session_ids = the quick job only", M.session_ids() == [a])
check("8 same person's other job is foreign here", "quick sitting" in M.foreign_why(b))
check("8 another person's job is foreign", "another person" in M.foreign_why(o))
check("8 its own job is not", M.foreign_why(a) == "")
blk = M.block(only=a)
check("8 block(only=) shows just that job", a in blk and b not in blk, blk[:200])
M.session_close()
M._mut(lambda d: next(m for m in d["missions"] if m["id"] == a).__setitem__("quick_run", {"t": time.time()}))
M._SES.owner, M._SES.quick = M._who(g(a)), None
check("8 a missions sitting leaves a running quick job alone", "quick lane is doing" in M.foreign_why(a))
M.session_close()

# ------------------------------------------------------------------------------------------ 9. the desk (kino_work)
reset()
lane("on")
a = put(quick={"t": time.time(), "by": "estimate", "tries": 0})
b = put()
KW._BUSY["quick"] = False
check("9 quick_now picks the quick job", KW.quick_now() == a)
KW._BUSY["quick"] = True
check("9 lane busy -> nothing", KW.quick_now() is False)
KW._BUSY["quick"] = False
lane("off")
check("9 switch off -> nothing", KW.quick_now() is False)
check("9 switch off -> no capability line", KW.quick_line(UID) == "")
lane("on")
t = KW.quick_task(a)
check("9 quick_task names the one job", ("QUICK JOB ID: %s" % a) in t and KW.quick_mid(t) == a and "THE JOB NOW:" in t)
time.sleep(0.2)
check("9 the lesson stored once in his learning store", len(INSIGHTS) == 1 and INSIGHTS[0][1].get("kind") == "skill", INSIGHTS)
KW.quick_task(a)
time.sleep(0.1)
check("9 ... not twice", len(INSIGHTS) == 1)
j, r = KW.quick_guard({"action": "mission", "id": b, "status": "done"}, a)
check("9 guard: another job named -> refused", "only" in r, r)
j, r = KW.quick_guard({"action": "mission", "tell": "working on it!", "note": ""}, a)
check("9 guard: progress words held as a note, id filled", not r and "tell" not in j and "working on it" in j["note"] and j["id"] == a, j)
j, r = KW.quick_guard({"action": "mission", "id": a, "status": "done", "tell": "done: https://x.example"}, a)
check("9 guard: the finish words pass", not r and j.get("tell"), j)
ln = KW.quick_line(UID)
check("9 capability line: free -> 'a few minutes'", "within a few minutes" in ln and "already on it" in ln, ln)
KW._BUSY["quick"] = True
check("9 capability line: busy -> no promise of minutes", "may take longer" in KW.quick_line(UID))
KW._BUSY["quick"] = False
src = inspect.getsource(KW.session)
check("9 session: quick lane kept by the desk pause like missions", '"missions", "quick"' in src and "session_open_for(_qmid)" in src)
check("9 session: hand-back at the end and in finally", src.count("quick_end(") >= 2 and "QUICK_STEPS" in src)
check("9 session: circle strings untouched", "agenda_pick(t0)" in src and 'bool((nt or {}).get("agenda_key"))' in src)

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
