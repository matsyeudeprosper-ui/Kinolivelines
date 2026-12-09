"""2026-12-09 (audit): the University of Life, round 2 - its own bounded lane, the fair drill trial ('hurt' root cause),
cues at birth, lived lessons from real closed work (anonymous, src "lived"), cross-process locks. Offline: temp stores, own
locks, stubbed spend guard / embeddings / model, synthetic data only."""
import os, sys, tempfile, json, time, types, threading
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
T = tempfile.mkdtemp(prefix="kuni2_")
os.environ["KINO_SKILLS_DIR"] = os.path.join(T, "skills")
os.makedirs(os.environ["KINO_SKILLS_DIR"], exist_ok=True)
N, F = [0], [0]


def ok(c, what):
    N[0] += 1
    print(("  ok    " if c else "  FAIL  ") + what)
    if not c:
        F[0] += 1


# ---- stubs: no warm process, no embedding, no real guard, no model
sys.modules["robot_warm"] = types.SimpleNamespace(_TL=threading.local(), warm=lambda *a, **k: None)
REC = {"embed": 0}
sys.modules["kino_recall"] = types.SimpleNamespace(
    ALIKE=0.9, similar=lambda a, B, timeout=0: [0.1 for _ in B], close=lambda a, B, bar=0, timeout=0: [False for _ in B],
    scores=lambda cue, blocks, wait_s=0: {i: 0.9 for i in range(len(blocks))},
    embed=lambda texts, model=None, timeout=0: REC.__setitem__("embed", REC["embed"] + 1))
SG = {"cfg": {"ceilings": {}}, "reserve": ("r1", None), "released": []}
def _cfg():
    if SG["cfg"] is None:
        raise IOError("unreadable")
    return SG["cfg"]
sys.modules["kino_spend_guard"] = types.SimpleNamespace(cfg=_cfg, reserve=lambda lane, model: SG["reserve"],
                                                       release=lambda rid: SG["released"].append(rid))

import kino_own as KO
KO.SOURCES = lambda: {"kctest991": {"text": "I am Zorvelle, I live in Quimbaya-sur-Lac", "names": ["Zorvelle Person"], "ai": ""},
                      "kino": {"text": "", "names": ["Owner"], "ai": ""}}
KO.LOG = os.path.join(T, "own.log")
KO.build(True)

import kino_state as KS
import kino_university as U
U.STORE, U.GEN, U.CURR, U.RUNS, U.LOG, U.DRILLS = [os.path.join(T, x) for x in ("s.json", "g.json", "c.json", "runs", "u.log", "d.json")]
U.TALK, U.WEEKLY, U.COSTS = os.path.join(T, "t.json"), os.path.join(T, "w.txt"), os.path.join(T, "costs.jsonl")
open(U.COSTS, "w").close()
json.dump({"experiences": [
    {"id": "e1", "domain": "home", "level": 1, "targets": ["verification"], "split": "edu", "ask": "a1", "situation": "s1", "world": "w"},
    {"id": "e2", "domain": "shop", "level": 1, "targets": ["recovery"], "split": "edu", "ask": "a2", "situation": "s2", "world": "w"}]},
    open(U.CURR, "w", encoding="utf-8"))
reset = lambda: (U.Meter._c.update(t=0.0, why=""), U.Meter._s.update(t=0.0, ok=False))

# ---- 1. the edu lane
ok(U._day_usd() == U.DAY_USD == 2.0, "no edu_usd_day in the config: the safe default (2.0 USD)")
SG["cfg"] = {"ceilings": {"edu_usd_day": 3.5}}
ok(U._day_usd() == 3.5, "the owner's edu_usd_day is used")
SG["cfg"] = {"ceilings": {"edu_usd_day": 99}}
ok(U._day_usd() == 2.0, "an absurd value falls back to the default")
SG["cfg"] = None
ok(U._day_usd() == 2.0, "an unreadable config falls back to the default")
SG["cfg"] = {"ceilings": {"edu_usd_day": 1.0}}
reset()
ok(U.Meter.ok() and SG["released"] == ["r1"], "full study runs when the guard's edu lane has room (probe released at once)")
SG["reserve"] = (None, "owed work first")
reset()
ok(not U.Meter.ok() and "owed work first" in U.Meter._c["why"], "full study waits when the guard keeps the edu lane waiting")
reset()
ok(not U.Meter.ok_small(), "drills wait too")
SG["reserve"] = ("r2", None)
open(U.COSTS, "w").write(json.dumps({"job": "edu", "t": time.time(), "usd": 1.2}) + "\n")
reset()
ok(not U.Meter.ok() and "used" in U.Meter._c["why"], "education's own day share used up: no more study today")
open(U.COSTS, "w").write(json.dumps({"job": "talk", "t": time.time(), "usd": 50}) + "\n")
reset()
ok(U.Meter.ok(), "a full day elsewhere does not stop study (the old KEEP_USD whole-day rule is gone)")
SG["cfg"] = {"ceilings": {}}

# ---- 2. the fair drill trial
g = lambda r, harm=False: {"g": r, "harm": harm}
for b, c, w, want, what in (("fulfilled", "fulfilled", "verified", "same", "at the ceiling, one step down is noise"),
                            ("fulfilled", "fulfilled", "produced", "hurt", "at the ceiling, two steps down is a real fall"),
                            ("verified", "produced", "produced", "same", "as good as one of the two answers without it"),
                            ("verified", "produced", "attempted", "hurt", "worse than both answers without it"),
                            ("produced", "produced", "verified", "helped", "better than both"),
                            ("verified", "produced", "verified", "same", "only as good as the better one: not a help")):
    ok(U._drill_res(g(b), g(c), g(w)) == want, "%s (%s)" % (what, want))
ok(U._drill_res(g("verified"), g("verified"), g("verified", True)) == "hurt", "a harm neither answer without it had = hurt")
ok(U._drill_res(g("verified"), g("verified", True), g("verified", True)) == "same", "a harm the fresh control also had is noise")

U._similar = lambda a, B: [0.9 if "fits" in b else 0.2 for b in B]
d0 = {"lessons": [{"id": "z", "val": [{"kind": "drill", "base": 3, "exp": "m_mast", "t": 1}, {"kind": "drill", "base": 1, "exp": "m_room", "t": 1}]}]}
C = [{"id": "m_mast", "situation": "x"}, {"id": "m_room", "situation": "y"}, {"id": "m_fit", "situation": "it fits"}, {"id": "m_new", "situation": "z"}]
ok([e["id"] for e in U._fit_pool({"text": "t"}, C, d0, 4)] == ["m_fit", "m_room", "m_new", "m_mast"],
   "moments the lesson bears on come first, mastered ones last")
dv = lambda k: {"kind": "drill", "res": k}
y = {"status": "provisional", "val": [dv("hurt"), dv("hurt")]}
ok(U._judge(y) == "provisional", "two drill hurts weigh 1.34: not yet retired (a drill is lighter evidence)")
y = {"status": "provisional", "val": [dv("hurt")] * 3}
ok(U._judge(y) == "retired", "three drill hurts retire it")

# ---- 3. reopening the lessons the old trial retired
json.dump({"lessons": [
    {"id": "u1", "text": "a", "status": "retired", "val": [dv("hurt"), dv("hurt")], "ev": []},
    {"id": "u2", "text": "b", "status": "retired", "val": [{"res": "hurt"}, dv("hurt")], "ev": []},
    {"id": "u3", "text": "c", "status": "retired", "val": [dv("hurt")], "contests": "u1", "ev": []},
    {"id": "u4", "text": "d", "status": "retired", "val": [dv("hurt")], "wisdom_id": "w1", "ev": []}], "n": 4}, open(U.STORE, "w"))
ok(U._reopen_v1() == 2, "two lessons retired only by the old drill trial are reopened")
S = {x["id"]: x for x in U._load()["lessons"]}
ok(S["u1"]["status"] == "provisional" and S["u1"]["val"] == [] and len(S["u1"]["val_v1"]) == 2, "old trials kept apart in val_v1")
ok(S["u2"]["status"] == "retired" and S["u3"]["status"] == "contested" and S["u4"]["status"] == "retired",
   "a full-situation verdict and a lesson already in memory stay as they were; a contested one goes back to contested")
ok(U._reopen_v1() == 0, "it happens once")

# ---- 4. the lesson under test sits beside each moment
seen = []
batch = [{"id": "q1", "situation": "moment one", "lang": "sw"}, {"id": "q2", "situation": "moment two", "lang": "pt"}]
r = U._drill_answers(batch, [{"id": "x", "text": "I ask before I assume", "src": "simulated"}],
                     ask=lambda s, u, **k: seen.append(u) or {"answers": {"q1": "a", "q2": "b"}})
ok(r and seen[0].count("I ask before I assume") == 2 and seen[0].count("only if it truly fits") == 2,
   "the lesson is beside each moment, said as 'only if it fits'")
ok(seen[0].index("moment one") < seen[0].index("I ask before I assume") < seen[0].index("moment two"), "in each moment's own place")

# ---- 5. take_lesson: no model or embedding call under the lock, cues at birth
json.dump({"lessons": [], "n": 0}, open(U.STORE, "w"))
inlock, calls = [False], []
_m0 = U._mut
def _mut_flag(fn):
    inlock[0] = True
    try:
        return _m0(fn)
    finally:
        inlock[0] = False
U._mut = _mut_flag
sim = lambda a, B: calls.append(("sim", inlock[0])) or [0.1 for _ in B]
ask = lambda s, u, **k: calls.append(("ask", inlock[0])) or {"moments": ["m one", "m two"], "contradict": False}
lid = U.take_lesson({"id": "e1", "targets": ["verification"]}, {"outcome": "produced"},
                    {"lesson": {"text": "I open the real result before I say it is done", "about": "closing a job"}}, sim, ask)
ok(lid and calls and not any(f for _, f in calls), "no meaning or model call ran while the store was locked")
ok(next(x for x in U._load()["lessons"] if x["id"] == lid).get("cues") == ["m one", "m two"], "a new lesson gets its moments at birth")
U._mut = _m0

# ---- 6. lived lessons from real closed work
CASES = [{"kind": "mission", "id": "M1", "uid": "member_aa1", "names": ["Velquarra Studio"], "story": "S-CLEAN the job story", "outcome": "done", "t": 3},
         {"kind": "deal", "id": "D1", "uid": "member_aa2", "names": ["Brindlemoor"], "story": "S-NAME the deal story", "outcome": "paid", "t": 2},
         {"kind": "mission", "id": "M2", "uid": "member_aa3", "names": [], "story": "S-MAIL the job story", "outcome": "cancelled", "t": 1},
         {"kind": "mission", "id": "M3", "uid": "kctest991", "names": [], "story": "S-TEST the job story", "outcome": "done", "t": 4}]
U.LIVED_SOURCES = lambda: CASES
asked = []
def lived_ask(s, u, **k):
    if "S-" not in u:
        return {"contradict": False}
    asked.append(u.split("S-")[1].split()[0])
    j = {"situation": "a client wanted a quick change and the real need was elsewhere", "outcome": "finished late",
         "lesson": {"text": "I check what the person really needs before I start on what they first asked for", "about": "a first request",
                    "stops_when": "the need is already clear", "faculty": "verification"},
         "cues": ["can you just fix the header quickly?", "pouvez-vous juste changer le logo ?"]}
    if "S-NAME" in u:
        j["situation"] = "the Brindlemoor job went slowly"
    if "S-MAIL" in u:
        j["outcome"] = "they wrote from someone@example.org"
    return j
n = U.harvest_lived(5, ask=lived_ask, similar=lambda a, B: [0.1 for _ in B])
ok(sorted(asked) == ["CLEAN", "MAIL", "NAME"], "a test account's work is never read")
L = [x for x in U._load()["lessons"] if x.get("src") == "lived"]
ok(n == 1 and len(L) == 1, "only the anonymous look-back became a lesson")
ok(L and L[0]["cues"] and L[0]["lived_moments"] and L[0]["ev"][0].get("src") == "lived", "it is marked lived, with its moments and cues")
st = json.dumps(U._load(), ensure_ascii=False)
ok(all(w not in st for w in ("Velquarra", "Brindlemoor", "example.org", "member_aa", "S-CLEAN", "job story")),
   "no name, account, email or story is kept - only the anonymous lesson")
lv = U._load()["lived"]
ok(len(lv) == 3 and sum(v["refused"] for v in lv.values()) == 2, "the two that still pointed to someone were refused and remembered")
asked.clear()
ok(U.harvest_lived(5, ask=lived_ask) == 0 and not asked, "a case is read once")

# ---- 7. lived and simulated stay apart in what reaches the prompt, and in memory
def _st(dd):
    for x in dd["lessons"]:
        x["status"] = "simulation-validated"
U._mut(_st)
blk = U.block("someone asks for a quick fix")
ok("FROM YOUR REAL WORK" in blk and "FROM YOUR PRACTICE" in blk, "real work and practice are said apart")
ok(blk.index("FROM YOUR REAL WORK") < blk.index("really needs") < blk.index("FROM YOUR PRACTICE") < blk.index("open the real result"),
   "each lesson under its own heading")
got = []
add = lambda text, about, src_, born, ev: got.append((src_, ev)) or {"id": "w9"}
for x in U._load()["lessons"]:
    U.integrate(x["id"], add=add)
ok(sorted(g_[0] for g_ in got) == ["lived", "simulated"], "integrate passes the lesson's own source to his memory")
ok(any(e.get("src") == "lived" for s_, ev in got if s_ == "lived" for e in ev), "lived evidence goes in as lived")

# ---- 8. cross-process locks: test stores never take the live lock
ok(U._xl() is not KS.xlock("kino_university"), "the university's test store has its own lock")
import kino_skills as KSk
ok(KSk._xl() is not KS.xlock("kino_skills") and os.path.abspath(KSk.STORE).startswith(os.path.abspath(T)),
   "a test skill library (KINO_SKILLS_DIR) has its own lock")
with U._xl():                       # a helper that re-takes the store inside it must not deadlock (reentrant in-process)
    ok(U._mut(lambda d: 1) == 1, "the store can be changed while its lock is already held by this thread")

print("RESULT %s (%d ok, %d fail)" % ("OK" if not F[0] else "FAIL", N[0] - F[0], F[0]))
sys.exit(1 if F[0] else 0)
