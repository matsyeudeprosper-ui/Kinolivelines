"""test_goodwill_enforce.py (2026-12-10, goodwill overshoot audit) - offline, synthetic data, temp stores only, own
NON-reentrant locks (a nested take fails instead of hanging), no model, no network. Checks that the free-help budget is
ENFORCED, not only measured:
  - the door counts what free work already accepted still holds (spend guard holds), not only booked cost
  - a hold due in 3 days counts a third today; paid holds and test chats never count
  - the owner's guests: "outside" (default) = not counted, not limited; "inside" = counted and limited
  - once today's free spend reaches the budget, free jobs of limited people are PAUSED (kept, status unchanged, honest new
    time, told once), paid work and guests are not; a step inside a running sitting is stopped; they resume when room returns
  - capacity_policy "fixed" caps unchanged
Run: python -X utf8 review/eval/test_goodwill_enforce.py"""
import json, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_spend_guard as G
import kino_economy as KE
import kino_missions as KM

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


class _NoReenter:
    def __init__(self):
        self.l = threading.Lock()

    def __enter__(self):
        if not self.l.acquire(timeout=2):
            raise RuntimeError("nested lock")
        return self

    def __exit__(self, *a):
        self.l.release()


d = tempfile.mkdtemp()
CFG = os.path.join(d, "cfg.json")
G.HERE, G.STATE, G.CFG = d, os.path.join(d, "g.json"), CFG
for n in G._NAMES:
    setattr(G, n, None)                        # every guard store next to the temp HERE
_GL = _NoReenter()
G._lock = lambda: _GL
KE.CFG, KE.COSTS, KE.TTS, KE.STORE = CFG, os.path.join(d, "costs.jsonl"), os.path.join(d, "tts.jsonl"), os.path.join(d, "eco.json")
KM.STORE, KM.OUTBOX, KM.CONFIG = os.path.join(d, "missions.json"), os.path.join(d, "out.json"), CFG
KM._LK = _NoReenter()                          # never the live cross-process lock
TOLD = []
KM.feedback = lambda uid, text: TOLD.append((uid, text))     # never his live journal
NOW = time.time()
GUEST = "guest1"


def setup(missions, costs=(), holds=None, extra=None):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    c = {"capacity_mode": "on", "all_free_for": [GUEST]}
    c.update(extra or {})
    json.dump(c, open(CFG, "w"))
    json.dump({"missions": missions}, open(KM.STORE, "w"))
    with open(KE.COSTS, "w") as f:
        for t, usd, job in costs:
            f.write(json.dumps({"t": t, "usd": usd, "tag": "kino_work.log", "job": job, "m": "claude-sonnet"}) + "\n")
    json.dump({"m": holds or {}, "closed": []}, open(G._f("RES_FILE"), "w"))
    KE._CC.clear()
    KE._LC.clear()
    KE._GWS.update(t=0.0, v=None)
    del TOLD[:]


def mis(mid, uid, paid=False, by=None, status="open", next_t=None, **kw):
    m = {"id": mid, "uid": uid, "cid": "c_" + uid, "what": "job " + mid, "title": "job " + mid, "paid": paid, "status": status,
         "t": NOW - 3 * 86400, "next_t": NOW - 60 if next_t is None else next_t, "log": []}
    if by:
        m["by"] = by
    m.update(kw)
    return m


def hold(uid, total, consumed=0.0, deadline=None, paid=False):
    return {"payer": "plan", "paid": paid, "total": total, "consumed": consumed, "who": uid,
            "deadline": deadline or NOW + 12 * 3600, "t": NOW - 3600}


print("fixed policy: the owner's numbers, unchanged")
setup([])
check("goodwill_caps = (6, 3, '')", KE.goodwill_caps() == (6.0, 3.0, ""))

print("the door counts what accepted free work still holds")
setup([mis("f1", "alice")], costs=[(NOW - 3600, 1.5, "f1")], holds={"f1": hold("alice", 6.5, 1.5)})
check("booked 1.50", KE.goodwill_used(None, 1.0) == 1.5)
check("held 5.00 (6.50 - 1.50 consumed, never counted twice)", KE.goodwill_held(None) == 5.0)
ok, why = KE.goodwill_ok("bob")
check("bob refused: 1.50 spent + 5.00 held >= 6 (%s)" % why, not ok and "6.50 of 6.00" in why and "5.00 still to be spent" in why)
check("the old door (booked only) would have let it in", KE.goodwill_used(None, 1.0) < 6.0)

setup([mis("f1", "alice")], holds={"f1": hold("alice", 6.0, 0.0, deadline=NOW + 3 * 86400)})
check("a hold due in 3 days counts a third today (%.2f)" % KE.goodwill_held(None), abs(KE.goodwill_held(None) - 2.0) < 0.02)
check("... and all of it for the person's week", KE.goodwill_held("alice", week=True) == 6.0)
ok, why = KE.goodwill_ok("alice")
check("alice refused on her week (6.00 held >= 3) - %s" % why, not ok and "this person this week" in why)
check("bob still admitted (2.00 of 6.00 today, nothing of his own)", KE.goodwill_ok("bob")[0])

setup([mis("p1", "alice", paid=True), mis("t1", "kctest1")],
      holds={"p1": hold("alice", 40.0, paid=True), "t1": hold("kctest1", 9.0)})
check("paid holds and test chats' holds never count (%.2f)" % KE.goodwill_held(None), KE.goodwill_held(None) == 0.0)
check("so bob is admitted", KE.goodwill_ok("bob") == (True, ""))

setup([])
_USED = KE.goodwill_used
check("no holds: the answer and its words are the old ones", KE.goodwill_ok("bob") == (True, ""))
KE.goodwill_used = lambda uid=None, days=1.0, now=None: 9.0 if uid is None else 0.0
check("no holds, 9 booked: the old refusal word for word",
      KE.goodwill_ok("bob") == (False, "9.00 of 6.00 USD free-help budget used today for everyone"))
KE.goodwill_used = _USED

print("the owner's guests")
setup([mis("g1", GUEST), mis("f1", "alice")], costs=[(NOW - 3600, 10.0, "g1")], holds={"g1": hold(GUEST, 20.0)})
check("outside (default): the guest's 10.00 is not counted", KE.goodwill_used(None, 1.0) == 0.0 and KE.goodwill_held(None) == 0.0)
check("outside: members are admitted", KE.goodwill_ok("bob")[0])
check("outside: the guest is admitted", KE.goodwill_ok(GUEST)[0])
check("the owner's ids are never limited", not KE.goodwill_limited("std") and KE.goodwill_ok("std")[0])
setup([mis("g1", GUEST), mis("f1", "alice")], costs=[(NOW - 3600, 10.0, "g1")], holds={"g1": hold(GUEST, 20.0)},
      extra={"goodwill_guests": "inside"})
check("inside: counted (10.00 booked)", KE.goodwill_used(None, 1.0) == 10.0)
check("inside: the guest is refused like everyone", not KE.goodwill_ok(GUEST)[0] and not KE.goodwill_ok("bob")[0])

print("free jobs pause when today's free spend reaches the budget")
by_soon = NOW + 1800
M = [mis("f1", "alice", by=by_soon, status="working"), mis("f2", "bob", status="waiting"), mis("p1", "alice", paid=True),
     mis("r1", "carol", ref="inv123"), mis("g1", GUEST)]
t_cost = NOW - 20 * 3600
# 2026-12-11 (50588bc0, owner: "budgets gate acceptance, not completion"): by default an ACCEPTED free job is never paused
# for the budget - the pause below is the old behaviour, kept behind "goodwill_pause_accepted": "on"
setup(M, costs=[(t_cost, 4.0, "f1"), (NOW - 600, 2.5, "f2")])
check("default (switch off): over the budget, accepted free jobs still run, nobody told",
      KE.goodwill_day_over() and sorted(m["id"] for m in KM.due()) == ["f1", "f2", "g1", "p1", "r1"] and not TOLD)
setup(M, costs=[(t_cost, 4.0, "f1"), (NOW - 600, 2.5, "f2")], extra={"goodwill_pause_accepted": "on"})
st = KE.goodwill_day_over()
check("over: 6.50 of 6.00 spent (%s)" % (st or {}).get("why"), st and abs(st["used"] - 6.5) < 1e-9)
check("honest return time = when the oldest cost ages out (%s)" % KM._hhmm(st["until"]), abs(st["until"] - (t_cost + 86400)) < 2)
D = [m["id"] for m in KM.due()]
check("due now: paid, price-card and guest jobs only (%s)" % D, sorted(D) == ["g1", "p1", "r1"])
S = {m["id"]: m for m in KM._load()["missions"]}
check("f1 and f2 kept: status unchanged (working / waiting)", S["f1"]["status"] == "working" and S["f2"]["status"] == "waiting")
check("their next time moved to the return time", abs(S["f1"]["next_t"] - st["until"]) < 1 and abs(S["f2"]["next_t"] - st["until"]) < 1)
check("a PAUSED note on the job", "PAUSED, not dropped" in S["f1"]["log"][-1]["text"])
check("told once each (2 notes)", len(TOLD) == 2 and all("resumes by itself around" in t for _, t in TOLD))
check("the time he gave alice can no longer be kept: he is told to say so",
      any(u == "alice" and "can no longer be kept" in t for u, t in TOLD))
check("paid job untouched", S["p1"]["next_t"] < NOW and "gw_pause" not in S["p1"])
n = len(TOLD)
KM.due()
check("asked again: nothing new written or told", len(TOLD) == n)
KM.wake("f1")                                  # a new word of theirs wakes it
D = [m["id"] for m in KM.due()]
check("woken inside the same pause: still paused, no second note (%s)" % D, "f1" not in D and len(TOLD) == n)
check("the quick lane does not take it either", "f1" not in [m["id"] for m in KM.quick_due()])

print("a sitting already running stops its steps on the free job")
KM._SES.owner, KM._SES.quick = "alice", None
KM._who = lambda m: m.get("uid")
w = KM.foreign_why("f1")
check("a step naming f1 is not run (%s)" % w[:70], w.startswith("PAUSED for the free-help budget"))
check("a step on her PAID job still runs", KM.foreign_why("p1") == "")
KM.session_close()

print("resume when room comes back")
later = st["until"] + 60
D = [m["id"] for m in KM.due(later)]
check("after the return time (the old cost aged out): f1 and f2 run again (%s)" % D, "f1" in D and "f2" in D)

print("under the budget: nothing paused, the due list as before")
setup(M, costs=[(NOW - 600, 2.0, "f1")])
check("not over", KE.goodwill_day_over() is None)
check("all five due", sorted(m["id"] for m in KM.due()) == ["f1", "f2", "g1", "p1", "r1"] and not TOLD)

print("guests inside: the guest's free job pauses too, paid never")
setup([mis("g1", GUEST), mis("p1", GUEST, paid=True)], costs=[(NOW - 600, 7.0, "g1")],
      extra={"goodwill_guests": "inside", "goodwill_pause_accepted": "on"})
check("g1 paused, p1 due", [m["id"] for m in KM.due()] == ["p1"])

print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
