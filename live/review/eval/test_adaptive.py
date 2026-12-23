"""test_adaptive.py (2026-12-07, ARCHITECTURE OF ADAPTIVE INTELLIGENCE) - offline: temp mission store + temp skill library, a
stub model for the distiller, no embedding needed (find() is stubbed by meaning-free identity where noted), no chat, no AI.
Checks the mechanism's data path: objective / done_when / road / failed kept on the job, the brief shows them, a job with
done_when cannot close without a check, a closed job is distilled into the skill library, a failed job teaches roads and
limits but never a success, reliability needs verified evidence, and a test account never teaches the real library."""
import os, sys, tempfile, json, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "robots"))
tmp = tempfile.mkdtemp()
os.environ["KINO_SKILLS_DIR"] = tmp
import kino_missions as M
import kino_skills as S
M.STORE = os.path.join(tmp, "missions.json")
import kino_recall as _KR, kino_spend_guard as _SG     # 12-23 test isolation: the recall hold and the guard's
_KR.HOLD_FILE = os.path.join(tmp, "recall_hold.txt")     # reservations / capacity files in temp, the guard on its own lock
for _n in ("RES_FILE", "CAP_FILE", "LIMITS_FILE"):
    setattr(_SG, _n, os.path.join(tmp, _SG._NAMES[_n]))
_SG._lock = lambda _x=__import__("kino_state").xlock("kctest_adaptive_sg"): _x
__import__("kino_missions")._guard_ok = lambda: False    # as before the move: this temp job book never holds room
M.OUTBOX = os.path.join(tmp, "outbox.json")
M._name_it = lambda *a, **k: None
import kino_verify as _KV                  # 12-09: a close with done_when now needs an independent second look (kino_verify.review, a model call) - scripted here: offline, never a real model
_KV.LOG = os.path.join(tmp, "verify.log")
_KV.review = lambda *a, **k: {"ok": True, "ran": True, "level": "verified", "points": [], "missing": [], "untried": ""}
import kino_wisdom as _KWis              # a passed close now records what was learned (kino_wisdom) - in temp, own lock
_KWis.STORE, _KWis.LOG = os.path.join(tmp, "wisdom.json"), os.path.join(tmp, "wisdom.log")
_KWis._LOCK = __import__("kino_state").xlock("kctest_adaptive_wisdom")
S.distill_bg = lambda m, **kw: None             # closing in the test does not start a thread; distill is tested directly
ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  ok    " if cond else "  FAIL  ") + name)


mid = M.create("u1", "c1", "find a plumber for tomorrow morning", name="T", lang="en")
M.update(mid, objective="a working sink by tomorrow noon", done_when=["a plumber confirmed a time", "the person agreed"],
         road="email three plumbers")
m = M.get(mid)
check("objective, done_when, road kept on the job", m.get("objective") and len(m.get("done_when") or []) == 2 and m.get("road"))
M.update(mid, failed="first plumber's form is broken")
m = M.get(mid)
check("a failed road is kept with why, and the road is cleared", m["failed"][-1]["road"] == "email three plumbers" and not m.get("road"))
r = M.update(mid, status="done")
check("done_when set -> close refused without a check (free job too)", M.get(mid)["status"] != "done" and "NOT closed" in r)
r = M.update(mid, status="done", verified="plumber B confirmed 9-11; person said yes")
check("with a check it closes", M.get(mid)["status"] == "done")
M.update(M.create("u2", "c2", "write a birthday poem", lang="en"), status="done")
check("a job without done_when closes on his word as before", any(x["status"] == "done" for x in M._load()["missions"] if x["uid"] == "u2"))

# the brief (block) shows the adaptive fields - make a due job
mid2 = M.create("u3", "c3", "get my orders out of an API", lang="en")
M.update(mid2, objective="20 orders in a CSV", road="read the docs", failed="Bearer auth refused")
S.find = lambda text, k=2, wait_s=1.5, th=0.55: []          # nothing known -> the new-job approach
b = M.block()
check("brief shows OBJECTIVE / ROADS THAT FAILED / new-job approach", "OBJECTIVE: 20 orders" in b and "ROADS THAT FAILED" in b
      and "NEW TO YOU" in b)

# distill: success -> new skill; same kind again -> merged; failure -> roads/limits only
stub = lambda s, u: {"task": "integrate a SaaS API into a spreadsheet", "goal": "data out of a service", "steps": ["read docs", "test call", "write CSV"],
                     "tools": ["python"], "needs": ["API key"], "limits": [], "failed": [{"road": "Bearer header", "why": "401"}], "lesson": "read auth first"}
m1 = {"id": "x1", "uid": "p1", "what": "orders to csv", "status": "done", "closed_t": time.time(), "log": [{"kind": "verify", "text": "20 rows"}]}
sid = S.distill(m1, ask=stub)
sk = S._load()["skills"]
check("a verified success creates a skill with steps", len(sk) == 1 and sk[0]["steps"] and sk[0]["ev"][0]["verified"])
check("one success is 'tried', not proven", S.status(sk[0]) == "tried")
S.find = lambda text, k=2, wait_s=1.5, th=0.55: [(0.9, S._load()["skills"][0])]
m2 = dict(m1, id="x2", uid="p2", closed_t=time.time() + 3 * 86400)
S.distill(m2, ask=stub)
sk = S._load()["skills"]
check("a second verified success from another job merges and is proven", len(sk) == 1 and S.status(sk[0]) == "proven")
fstub = lambda s, u: dict(stub(s, u), steps=["guess"], failed=[{"road": "webhook", "why": "402 paid plan"}], limits=["webhooks need paid plan"])
S.find = lambda text, k=2, wait_s=1.5, th=0.55: []
S.distill(dict(m1, id="x3", uid="p3", status="stuck", log=[]), ask=fstub)
sk = S._load()["skills"]
new = [s for s in sk if s["id"] != sid][0]
check("a failed job alone teaches roads + limits, never steps", new["steps"] == [] and new["failed"] and new["limits"]
      and S.status(new) == "shaky")
check("block shows a known way with reliability and failed roads",
      (lambda b: "A WAY YOU KNOW" in b and "roads that failed" in b)(
          (S.__dict__.__setitem__("find", lambda text, k=2, wait_s=1.5, th=0.55: [(0.9, sk[0])]), S.block("x", "en"))[1]))
S._DIR = S.HERE                                  # pretend live library: a kctest account's job must not teach it
check("a test account never teaches the real library", S.distill(dict(m1, id="x4", uid="kctest991"), ask=stub) is None)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
sys.exit(1 if fail else 0)
