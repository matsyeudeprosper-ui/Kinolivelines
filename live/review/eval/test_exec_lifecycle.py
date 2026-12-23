"""test_exec_lifecycle.py (2026-12-09) - Kino's general Executive lifecycle (kino_lifecycle: Understand -> Prepare ->
Execute -> Verify -> Correct -> Deliver -> Learn) on the REAL close path kino_missions.update and the real desk step reader,
with temp stores, own locks, stub models (no model call, no real person, no money, no live robots/*.json written).

    python -X utf8 review/eval/test_exec_lifecycle.py
"""
import io, json, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(LIVE, "robots"))
tmp = tempfile.mkdtemp(prefix="exec_lifecycle_")
os.environ["KINO_SKILLS_DIR"] = tmp
os.environ["KINO_WISDOM_DIR"] = tmp
import kino_missions as M
import kino_verify as KV
import kino_skills as KS
import kino_wisdom as KWs
import kino_commit as KC
import kino_lifecycle as LC

M.STORE, M.OUTBOX = os.path.join(tmp, "missions.json"), os.path.join(tmp, "outbox.json")
import kino_recall as _KR, kino_spend_guard as _SG     # 12-23 test isolation: the recall hold and the guard's
_KR.HOLD_FILE = os.path.join(tmp, "recall_hold.txt")     # reservations / capacity files in temp, the guard on its own lock
for _n in ("RES_FILE", "CAP_FILE", "LIMITS_FILE"):
    setattr(_SG, _n, os.path.join(tmp, _SG._NAMES[_n]))
_SG._lock = lambda _x=__import__("kino_state").xlock("kctest_exec_lifecycle_sg"): _x
__import__("kino_missions")._guard_ok = lambda: False    # as before the move: this temp job book never holds room
M._LK = threading.RLock()                      # own lock: never the live cross-process one
M._release = lambda *a, **k: None              # no spend-guard state touched
M._guard_ok = lambda: False
KC.job_outcome = lambda *a, **k: None          # no live promise ledger touched
KS.distill = KS.distill_bg = lambda *a, **k: None
KWs.experience = lambda *a, **k: None
KV.LOG = os.path.join(tmp, "verify.log")
LC.CONFIG = os.path.join(tmp, "economy.json")
LC.LOG = os.path.join(tmp, "lifecycle.log")
ok = fail = 0


def check(name, cond, info=""):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name + ("" if cond else "   <- %s" % (info,)))


def set_mode(v):
    if v is None:
        if os.path.exists(LC.CONFIG):
            os.remove(LC.CONFIG)
        return
    json.dump({"capacity_mode": "on", "exec_lifecycle": v}, io.open(LC.CONFIG, "w", encoding="utf-8"))


ANS, SEEN = [], []


def fake_review(ask, done_when, claim, evidence, closing="done", objective="", **k):
    SEEN.append({"dw": list(done_when or []), "ev": evidence, "closing": closing, "required": k.get("required")})
    a = ANS.pop(0) if ANS else None
    base = {"ok": not k.get("required"), "points": [], "level": "", "missing": [], "untried": "", "ran": False}
    return base if a is None else dict(base, ran=True, **a)


KV.review = fake_review
_N = [0]


def put(**kw):
    """a synthetic job written straight into the temp store (no create(): that sizes the job with a model)"""
    _N[0] += 1
    m = {"id": "mtest%04d" % _N[0], "uid": "kctest991", "cid": "kctest991_%d" % _N[0], "name": "T", "lang": "en",
         "what": "find three printing suppliers with prices for 500 flyers", "status": "working", "t": time.time(),
         "next_t": 0, "log": [{"t": time.time(), "kind": "note", "text": "started"}]}
    m.update(kw)
    M._mut(lambda d: d.setdefault("missions", []).append(m))
    return m["id"]


def st(mid):
    return (M.get(mid) or {}).get("status")


class StubW(object):
    """the desk's model door, stubbed: counts calls, answers a fixed brief"""
    def __init__(self, brief=None):
        self.calls, self.brief = 0, brief

    def ask_json(self, s, u, **k):
        self.calls += 1
        self.last_user = u
        return self.brief


BRIEF = {"objective": "she can order 500 flyers at a fair price", "deliverables": ["3 supplier quotes with price and contact"],
         "acceptance": ["3 quotes, each with a price for 500 flyers", "each quote names a reachable contact"],
         "complexity": 0.4, "strategy": "search printers online, read their price pages, then ask two for a quote by email",
         "steps": ["search", "read price pages", "ask quotes", "compare"], "question": "", "risks": ["prices without tax"]}

# ---------------------------------------------------------------------------------------------------------------- the switch
set_mode(None)
check("switch absent -> off", LC.mode() == "off", LC.mode())
set_mode("maybe")
check("switch unknown value -> off", LC.mode() == "off", LC.mode())
set_mode("shadow")
check("switch read at call time (shadow)", LC.mode() == "shadow", LC.mode())
set_mode("on")
check("switch read at call time (on)", LC.mode() == "on", LC.mode())

# ---------------------------------------------------------------------------------------------------------- 1. brief created
set_mode("shadow")
mid = put()
M.session_ids = lambda: [mid]
W = StubW(dict(BRIEF))
S = LC.Session("shadow", "missions", W=W, km=M, sim=lambda q, B: [0.0] * len(B))
S.prepare("do the jobs\n\nMISSIONS DUE NOW:\n- %s printing suppliers" % mid)
b = (M.get(mid) or {}).get("brief") or {}
check("1 brief made and kept on the job", b.get("objective") == BRIEF["objective"] and len(b.get("acceptance") or []) == 2, b)
check("1 brief has deliverables, complexity, strategy, steps", b.get("deliverables") and b.get("complexity") == 0.4
      and b.get("strategy") and len(b.get("steps") or []) == 4, b)
check("1 shadow does not write criteria on the job", not M.get(mid).get("done_when") and not M.get(mid).get("objective"), M.get(mid))
S2 = LC.Session("shadow", "missions", W=W, km=M, sim=lambda q, B: [0.0] * len(B))
S2.prepare("x")
check("1 brief is made once (same ask -> no second reading)", W.calls == 1, W.calls)
S3 = LC.Session("on", "missions", W=W, km=M, sim=lambda q, B: [0.0] * len(B))
S3.prepare("x")
m = M.get(mid)
check("1 on gives the job its objective + acceptance from the kept brief (no new reading)",
      W.calls == 1 and m.get("objective") == BRIEF["objective"] and m.get("done_when") == BRIEF["acceptance"], (W.calls, m))
check("1 on: 2 acceptance points make the independent look mandatory", M.must_verify(m), m)
M._mut(lambda d: [x.__setitem__("what", x["what"] + " - and 1000 business cards") for x in d["missions"] if x["id"] == mid])
LC.Session("shadow", "missions", W=W, km=M, sim=lambda q, B: [0.0] * len(B)).prepare("x")
check("1 the ask changed -> the brief is read again", W.calls == 2, W.calls)
mid_nb = put()
M.session_ids = lambda: [mid_nb]
Wn = StubW(None)                                   # the reading refuses
Sn = LC.Session("shadow", "missions", W=Wn, km=M, sim=lambda q, B: [0.0] * len(B))
Sn.prepare("x")
check("1 reading refused -> brief from the job's own data", (M.get(mid_nb).get("brief") or {}).get("src") == "data",
      M.get(mid_nb).get("brief"))

# -------------------------------------------------------------------------------------------- 2. repeated-action detection
P = LC.Progress()
check("2 a new result is progress", P.step("run", "ls site/", "index.html") == "")
v1 = P.step("run", "ls site/", "index.html")
check("2 same step + same answer -> change of approach", v1 == "change", v1)
P.step("run", "ls site/", "index.html")
v2 = P.step("run", "ls site/", "index.html")
check("2 still the same after the change -> stop", v2 == "stop", v2)
P = LC.Progress()
r = [P.step("read", "page%d" % k, "same empty page") for k in range(4)]
check("2 several steps with no new result -> change (different commands, same nothing)", "change" in r, r)
P = LC.Progress()
r = [P.step("run", "build", "out %d" % k) for k in range(8)]
check("2 steps that bring new results never trip", r == [""] * 8, r)
P = LC.Progress()
r = [P.step("post", "x", "posted", world=True) for k in range(3)]
check("2 an action done in the world counts as moving", "stop" not in r, r)

# ---------------------------------------------------------------------------------------------------- 3. approach change
M.session_ids = lambda: [mid]
Son = LC.Session("on", "missions", W=StubW(dict(BRIEF)), km=M, sim=lambda q, B: [0.0] * len(B))
Son.prepare("x")
j = {"action": "run", "cmd": "curl printer.example/prices"}
Son.after_step(0, j, "run", "403 forbidden")
v = Son.after_step(1, j, "run", "403 forbidden")
_, u = Son.ctx(2, 20, "SYS", "task", "", "mind", [], ["- a | run curl\n  -> 403 forbidden"] * 2)
check("3 on: not moving -> 'change' and the next step carries the change-of-approach note",
      v == "change" and "CHANGE OF APPROACH NEEDED" in u and "curl printer.example/prices" in u, (v, u[:300]))
_, u2 = Son.ctx(3, 20, "SYS", "task", "", "mind", [], [])
check("3 the note is given once", "CHANGE OF APPROACH" not in u2, u2[:200])
Ssh = LC.Session("shadow", "missions", W=StubW(dict(BRIEF)), km=M, sim=lambda q, B: [0.0] * len(B))
Ssh.prepare("x")
Ssh.after_step(0, j, "run", "403 forbidden")
vs = Ssh.after_step(1, j, "run", "403 forbidden")
_, us = Ssh.ctx(2, 20, "SYS", "task", "", "mind", [], [])
check("3 shadow: verdict logged, nothing changes in the step", vs == "" and "CHANGE OF APPROACH" not in us
      and "CHANGE" in io.open(LC.LOG, encoding="utf-8").read(), (vs, us[:200]))
Son.end({"steps": [1, 2]})
check("3 the road that did not move is kept on the job's brief", any("403" in x or "curl" in x for x in
                                                                     (M.get(mid).get("brief") or {}).get("stalls") or []),
      (M.get(mid).get("brief") or {}).get("stalls"))
check("3 what came back is kept on the job for its next independent look", any("403" in e.get("x", "") for e in
                                                                                M.get(mid).get("evidence") or []),
      M.get(mid).get("evidence"))
check("3 room from complexity: c=0.4 -> fewer than 30 steps, at least 8", 8 <= Son.cap(30) < 30, Son.cap(30))

# -------------------------------------------------------------------------- 4. verification gate blocks unverified delivery
KV.session(None)                                    # a close from the CHAT (no desk session)
for md, expect_closed in (("off", True), ("on", False)):
    set_mode(md)
    m4 = put(brief=dict(BRIEF, key="k", t=time.time()))
    SEEN[:] = []
    ANS[:] = []                                     # the look cannot run
    M.update(m4, status="done", verified="I sent the list")
    check("4 %s: brief with acceptance, chat close, look cannot run -> %s" % (md, "closes (old)" if expect_closed else "NOT closed"),
          (st(m4) == "done") == expect_closed, (st(m4), SEEN))
    if md == "on":
        check("4 on: the work is kept, pending verification", bool(M.get(m4).get("pending_verify")), M.get(m4))
        check("4 on: the look judged the brief's acceptance", SEEN and SEEN[-1]["dw"] == BRIEF["acceptance"], SEEN)
set_mode("on")
m4b = put(brief=dict(BRIEF, key="k", t=time.time()), evidence=[{"t": time.time() - 7200, "x": "read 3 price pages -> 39 EUR, 42 EUR, 55 EUR"}])
KV.session([])
ANS[:] = [{"ok": False, "level": "produced", "missing": ["no contact for the third printer"]}]
out = M.update(m4b, status="done", verified="three quotes")
check("4 on: refused by the look -> stays open, what is missing named", st(m4b) == "working" and "third printer" in str(out),
      (st(m4b), str(out)[:200]))
check("4 on: the look read what came back in an EARLIER sitting", "39 EUR" in str(SEEN[-1]["ev"]), str(SEEN[-1]["ev"])[:300])

# ------------------------------------------------------------------------------------------- 5. partial delivered honestly
ANS[:] = [{"ok": False, "level": "produced", "missing": ["no contact for the third printer"]}] * 3
M.update(m4b, status="done", verified="three quotes, again")
M.update(m4b, status="done", verified="three quotes, once more")
m5 = M.get(m4b)
check("5 after the last return: ends as NOT finished (stuck), never 'done'", m5.get("status") == "stuck", m5.get("status"))
check("5 marked as an honest partial with what is missing", (m5.get("partial") or {}).get("missing") == ["no contact for the third printer"],
      m5.get("partial"))

# --------------------------------------------------------------------------------------------------- 6. learned note stored
check("6 a learned note is kept on the closed job (partial)", "not finished" in ((m5.get("learned") or {}).get("text") or ""),
      m5.get("learned"))
m6 = put(brief=dict(BRIEF, key="k", t=time.time()))
ANS[:] = [{"ok": True, "level": "verified"}]
M.update(m6, status="done", verified="3 quotes with contacts in quotes.md")
L6 = M.get(m6).get("learned") or {}
check("6 verified job -> lesson says what worked", st(m6) == "done" and L6.get("ok") and BRIEF["strategy"][:30] in L6.get("text", ""), L6)
new = {"id": "mnew", "what": "find printers for 200 posters"}
notes = LC.learned_notes(new, M._load()["missions"], sim=lambda q, B: [0.9 if "flyers" in x else 0.1 for x in B])
check("6 a similar new job gets the lessons (matched by the meaning stub)", any("verified job" in n for n in notes), notes)
W6 = StubW(dict(BRIEF))
LC.build_brief(new, "", W6.ask_json, notes)
check("6 the lessons reach the brief reading", "WHAT SIMILAR PAST JOBS TAUGHT" in W6.last_user, W6.last_user[-300:])
check("6 no meaning backend -> no notes (never words)", LC.learned_notes(new, M._load()["missions"], sim=lambda q, B: None) == [])
set_mode("off")
m6o = put()
M.update(m6o, status="done", verified="ok")
check("6 off: no lesson, no brief fields written", not M.get(m6o).get("learned") and not M.get(m6o).get("partial"), M.get(m6o))

# ------------------------------------------------------------------------------------- 7. token reuse (context built once)
set_mode("on")
m7 = put(brief=dict(BRIEF, key="", t=0))
M.session_ids = lambda: [m7]
blocks = [0]
_old_block = M.block
M.block = lambda limit=6: (blocks.__setitem__(0, blocks[0] + 1) or ("- %s FULL BLOCK " % m7) + "x" * 12000)
S7 = LC.Session("on", "missions", W=StubW(dict(BRIEF)), km=M, sim=lambda q, B: [0.0] * len(B))
S7.prepare("MISSION TIME\n\nMISSIONS DUE NOW:\n" + M.block())
blocks[0] = 0
task = "MISSION TIME " + "p" * 10000 + "\n\nMISSIONS DUE NOW:\n" + "x" * 12000
sizes, sysids = [], set()
for i in range(5):
    s_, u_ = S7.ctx(i, 20, "SYSTEM" * 1000, task, "", "mind " * 1200, [], ["- step %d | run x\n  -> out %d" % (k, k) for k in range(i)])
    sizes.append(len(u_))
    sysids.add(id(s_))
check("7 the stable frame is built once for the sitting", S7.built == 1 and len(sysids) == 1, (S7.built, len(sysids)))
check("7 the full missions block is sent once while no job changes", S7.n_full == 1 and S7.n_short == 4 and blocks[0] == 1,
      (S7.n_full, S7.n_short, blocks[0]))
old_like = len(task) + 6000 + 200
check("7 later steps send far less than the old step (task+mind every time)", max(sizes[1:]) < old_like / 5, (sizes, old_like))
M.update(m7, note="a supplier answered")       # the job moved
S7.ctx(5, 20, "SYSTEM", task, "", "mind", [], [])
check("7 a job that moved -> the full block is sent again", S7.n_full == 2, S7.n_full)
M.block = _old_block

# ---------------------------------------------------------------------------------------- the desk step reader (kino_work)
import kino_work as KW


class StepW(object):
    def __init__(self, raw):
        self.raw, self.sys = raw, None

    def ask_text(self, system, ctx, **k):
        self.sys = system
        return self.raw


inv = '<invoke name="run">\n<parameter name="cmd">ls site/</parameter>\n<parameter name="thought">look</parameter>\n</invoke>'
w = StepW(inv)
check("8 off: the old reader, the old system prompt (invoke answer stays unread, as before)",
      KW._step(w, "ctx", None) is None and w.sys == KW.SYSTEM)
j8 = KW._step(StepW(inv), "ctx", None, xml=True)
check("8 on: an answer in the tool-call format is read as the step", isinstance(j8, dict) and j8.get("action") == "run"
      and j8.get("cmd") == "ls site/", j8)
w = StepW('{"action": "done", "text": "x"}')
KW._step(w, "u", None, system="FRAME")
check("8 on: the sitting's frame goes as the system part", w.sys == "FRAME", w.sys)
check("8 JSON answers are untouched by the format reader", KW._step(StepW('{"action": "read", "path": "a"}'), "c", None, xml=True)
      == {"action": "read", "path": "a"})
set_mode(None)
check("8 off (switch absent): kino_work makes no lifecycle sitting", LC.mode() == "off")

print("\n%d ok, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
