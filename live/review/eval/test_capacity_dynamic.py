"""test_capacity_dynamic.py (2026-12-10, owner: dynamic capacity) - offline, synthetic data, temp stores, own NON-reentrant
lock, no model, no network. Safeguards of capacity_policy "dynamic" (kino_spend_guard.free_cap / dyn_protect):
  - default and rollback are "fixed" = exactly cap x (1 - paid_share)
  - the total room is never raised; a paid job may always use the whole room
  - paid work already held is never starved by free work; a surprise payer always finds room
  - one person spamming free jobs is bounded
  - no nested lock (the helper never re-takes the guard lock it is called under)
Run: python -X utf8 review/eval/test_capacity_dynamic.py"""
import json, os, random, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_spend_guard as G

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
G.HERE, G.STATE, G.CFG = d, os.path.join(d, "g.json"), os.path.join(d, "cfg.json")
for n in G._NAMES:
    setattr(G, n, None)                      # every store next to the temp HERE


class _NoReenter:
    """a lock that FAILS (instead of hanging) when taken twice - proves no nested lock"""
    def __init__(self):
        self.l = threading.Lock()

    def __enter__(self):
        if not self.l.acquire(timeout=2):
            raise RuntimeError("nested lock")
        return self

    def __exit__(self, *a):
        self.l.release()


_NL = _NoReenter()
G._lock = lambda: _NL
NOW = time.time()
DAYCAP = 100.0 * (1 - 0.20) * 0.70           # learned 24h 100 -> mission room 56 USD a day


def setup(policy=None, mode="on", missions=None, limits=None, extra=None):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    c = {"capacity_mode": mode, "capacity": {"learn_every_s": 10 ** 7}}
    if policy is not None:
        c["capacity_policy"] = policy
    c.update(extra or {})
    json.dump(c, open(G.CFG, "w"))
    G._LEARN["mem"] = None
    G._DEMAND.update(t=0.0, path=None, rows=[])
    json.dump({"t": time.time(), "5h": 20.0, "24h": 100.0, "7d": 600.0, "runaway": 150.0, "normal_24h": 50.0, "u7_at": 0.0,
               "n": {}, "src": {}}, open(G._f("CAP_FILE"), "w"))
    if missions is not None:
        json.dump({"missions": missions}, open(G._f("MISSIONS_FILE"), "w"))
    if limits is not None:
        json.dump(limits, open(G._f("LIMITS_FILE"), "w"))


print("switch")
setup()
check("no key -> fixed", G.capacity_policy() == "fixed")
fc, info = G.free_cap(56.0, NOW + 86400, NOW)
check("fixed = cap x 0.70 exactly (%.4f)" % fc, fc == 56.0 * (1.0 - 0.30) and info["policy"] == "fixed")
setup("nonsense")
check("unknown value -> fixed", G.capacity_policy() == "fixed")
setup("dynamic")
check("dynamic read", G.capacity_policy() == "dynamic")
json.dump({"capacity_mode": "on", "capacity_policy": "fixed"}, open(G.CFG, "w"))
check("rollback to fixed takes effect at the very next call", G.capacity_policy() == "fixed"
      and G.free_cap(56.0, NOW + 86400, NOW)[0] == 56.0 * 0.7)

print("low demand: more room for free help, never zero for a surprise payer")
setup("dynamic")
fc, info = G.free_cap(DAYCAP, NOW + 86400, NOW)
check("no paid history: free may use more than the fixed 70%% (%.2f > %.2f) - %s" % (fc, DAYCAP * 0.7, info["why"]),
      fc > DAYCAP * 0.7)
check("but one typical paid job stays protected (cut %.2f >= 4.16)" % (DAYCAP - fc), DAYCAP - fc >= 4.16 - 1e-9)
check("it explains itself in one line", info["why"].startswith("protected ") and "\n" not in info["why"] and len(info["why"]) < 140)

print("rising demand: more is protected")
paid = [{"id": "p%d" % i, "paid": True, "t": NOW - i * 3 * 3600} for i in range(16)]   # 16 paid asks in 2 days
setup("dynamic", missions=paid)
fc2, info2 = G.free_cap(DAYCAP, NOW + 86400, NOW)
check("8 paid asks/day recently: protected %.2f > %.2f (low)  - %s" % (DAYCAP - fc2, DAYCAP - fc, info2["why"]), DAYCAP - fc2 > DAYCAP - fc)
check("room for asks not yet made never passes half the room", info2["ahead"] <= 0.5 * DAYCAP + 1e-9)

print("smoothing: demand rises at once, falls slowly")
C = G.capcfg()
P1 = G.dyn_protect(DAYCAP, 1.0, {}, NOW, [], [], dict(C, dyn_quote_weight=0.5), prev={"t": NOW - 600, "rate": 6.0})
check("a quote that vanished 10 min ago does not drop the rate at once (%.2f)" % P1["rate"], P1["rate"] > 5.5)
P2 = G.dyn_protect(DAYCAP, 1.0, {}, NOW, [], [], C, prev={"t": NOW - 86400, "rate": 6.0})
check("a day later it is back near zero (%.3f)" % P2["rate"], P2["rate"] < 0.01)

print("the total room is never raised (2000 random states)")
rnd = random.Random(7)
bad = 0
for _ in range(2000):
    cap = rnd.uniform(0, 400)
    H = {}
    for i in range(rnd.randint(0, 12)):
        tot = rnd.uniform(0.2, 30)
        H[("pre_q%d" if rnd.random() < 0.2 else "m%d") % i] = {"payer": "plan", "paid": rnd.random() < 0.5, "total": tot,
                                                              "consumed": rnd.uniform(0, tot * 1.5)}
    times = [NOW - rnd.uniform(0, 40 * 86400) for _ in range(rnd.randint(0, 60))]
    P = G.dyn_protect(cap, rnd.uniform(-1, 9), H, NOW, times, [rnd.uniform(0.1, 20) for _ in range(rnd.randint(0, 5))], C,
                      trouble=rnd.random() < 0.3, prev={"t": NOW - rnd.uniform(0, 1e5), "rate": rnd.uniform(0, 30)})
    if not (0 <= P["free_cap"] <= cap + 1e-4 and 0 <= P["cut"] <= cap + 1e-4 and 0 <= P["share"] <= 1):
        bad += 1
check("free room always within [0, cap], share within [0, 1] (%d bad)" % bad, bad == 0)

print("mission_reserve under the guard lock (non-reentrant: a nested take would fail)")
setup("dynamic")
dl = NOW + 86400
ok, rec = G.mission_reserve("paid1", exec_usd=10.0, deadline=dl, paid=True, who="alice")
check("a paid job is held (%s)" % (rec if not ok else "ok"), ok)
n_free = 0
for i in range(40):                          # a flood of free jobs from many people
    ok, rec = G.mission_reserve("f%d" % i, exec_usd=2.0, deadline=dl, paid=False, who="u%d" % i)
    if not ok:
        break
    n_free += 1
check("the free flood stops (%d admitted) with a reason naming the paid slice (%s)" % (n_free, str(rec)[:120]),
      not ok and "kept for paid work" in str(rec))
S = G.mission_status()
check("the paid hold is untouched", S["paid1"]["remaining"] == 13.0)
ok, rec = G.mission_reserve("paid2", exec_usd=3.0, deadline=dl, paid=True, who="bob")
check("a surprise payer of a typical size still fits after the flood (%s)" % ("ok" if ok else rec), ok)
held = sum(r["remaining"] for r in G.mission_status().values())
check("everything held stays inside the room (%.2f <= %.2f)" % (held, DAYCAP), held <= DAYCAP + 1e-9)
ok, rec = G.mission_reserve("paid3", exec_usd=DAYCAP, deadline=dl, paid=True)
check("a paid job bigger than what is left is refused: the room is never raised (%s)" % str(rec)[:90], not ok)
check("the smoothed demand is kept in the reservations file", "dyn" in json.load(open(G._f("RES_FILE"))))

print("one person spamming free jobs is bounded")
setup("dynamic")
mine = 0
for i in range(40):
    ok, rec = G.mission_reserve("s%d" % i, exec_usd=1.5, deadline=dl, paid=False, who="spammer")
    if not ok:
        break
    mine += 1
fc, _ = G.free_cap(DAYCAP, dl, time.time())
held = sum(r["remaining"] for r in G.mission_status().values())
check("spammer stopped at %d jobs, %.2f held <= 25%% of the free room (%.2f) + one job" % (mine, held, 0.25 * fc),
      held <= 0.25 * fc + 1.5 * 1.3 + 1e-9 and "this person" in str(rec))
ok, rec = G.mission_reserve("other1", exec_usd=1.5, deadline=dl, paid=False, who="carol")
check("someone else still gets a free job", ok)
setup("fixed")
for i in range(40):
    ok, rec = G.mission_reserve("s%d" % i, exec_usd=1.5, deadline=dl, paid=False, who="spammer")
    if not ok:
        break
# 2026-12-11 (owner): under "fixed" a free job now keeps to its pool's share (members / guests / prospecting), not to one person
check("fixed policy: free jobs stop at their pool's share (stopped at %d: %s)" % (i, str(rec)[:80]), i >= 5 and "share" in str(rec))

print("recovery room after trouble")
setup("dynamic", limits={"claude_plan": {"until": NOW - 3600, "kind": "5h"}})
G.mission_reserve("pp", exec_usd=10.0, deadline=dl, paid=True)
_, i1 = G.free_cap(DAYCAP, dl, time.time())
setup("dynamic")
G.mission_reserve("pp", exec_usd=10.0, deadline=dl, paid=True)
_, i0 = G.free_cap(DAYCAP, dl, time.time())
check("a provider limit 1 h ago raises the recovery room (%.2f > %.2f)" % (i1["recov"], i0["recov"]), i1["recov"] > i0["recov"])

print("fail-safe")
setup("dynamic")
open(G._f("MISSIONS_FILE"), "w").write("{broken")
fc, info = G.free_cap(DAYCAP, dl, NOW)
check("a broken missions file: still a dynamic answer (no history)", info["policy"] == "dynamic")
open(G._f("RES_FILE"), "w").write("{broken")
fc, info = G.free_cap(DAYCAP, dl, NOW)
check("a broken reservations file: back to the fixed slice (%s)" % info["policy"], fc == DAYCAP * 0.7 and info["policy"].startswith("fixed"))

print("capacity_mode shadow: nothing refused, as before")
setup("dynamic", mode="shadow")
for i in range(30):
    ok, rec = G.mission_reserve("z%d" % i, exec_usd=3.0, deadline=dl, paid=False, who="spammer")
check("shadow: always True, refusal kept in would_refuse", ok and rec.get("would_refuse"))
check("status line for his facts", G.paid_protect_line().startswith("protected "))

print("goodwill (free-help budget) - 2026-12-10 (owner: dynamic capacity)")
import kino_economy as KE
KE.CFG = G.CFG                                # the temp config (never the live one)
_USED = {"day": 0.0, "week": 0.0}
KE.goodwill_used = lambda uid=None, days=1.0, now=None: _USED["day"] if uid is None else _USED["week"]
OLD = lambda: (6.0, 3.0)                      # the owner's numbers (DEFAULTS; no key in the temp config)


def old_goodwill_ok(uid):                     # the code before 2026-12-10, word for word
    if uid in KE.OWNER_UIDS or KE.guest(uid):
        return True, ""
    C = KE.cfg()
    day = KE.goodwill_used(None, 1.0)
    if day >= float(C["goodwill_usd_day"]):
        return False, "%.2f of %.2f USD free-help budget used today for everyone" % (day, float(C["goodwill_usd_day"]))
    wk = KE.goodwill_used(uid, 7.0)
    if wk >= float(C["goodwill_usd_person_week"]):
        return False, "%.2f of %.2f USD free help for this person this week" % (wk, float(C["goodwill_usd_person_week"]))
    return True, ""


for pol in (None, "fixed", "nonsense"):
    setup(pol)
    same = KE.goodwill_caps() == (6.0, 3.0, "")
    for dU, wU in ((0, 0), (5.99, 0), (6.0, 0), (9, 0), (1, 2.99), (1, 3.0), (1, 7)):
        _USED.update(day=dU, week=wU)
        same = same and KE.goodwill_ok("someone") == old_goodwill_ok("someone")
    check("policy %s: goodwill caps and answers identical to the old code" % pol, same)

setup("dynamic")
_USED.update(day=0.0, week=0.0)
dd, ww, why = KE.goodwill_caps()
check("dynamic, idle room, no paid demand: day grows to 2x (%.2f), person week +50%% (%.2f) - %s" % (dd, ww, why),
      abs(dd - 12.0) < 1e-6 and abs(ww - 4.5) < 1e-6 and chr(10) not in why and len(why) < 140)
_USED.update(day=8.0)
ok, w = KE.goodwill_ok("someone")
check("8 USD used: refused with fixed, allowed with the grown budget", ok and not old_goodwill_ok("someone")[0])
_USED.update(day=12.0)
ok, w = KE.goodwill_ok("someone")
check("12 USD used: refused, the why says the budget and its reason (%s)" % w, not ok and "12.00 of 12.00" in w and "idle" in w)
_USED.update(day=0.0, week=4.5)
check("person week still a guard: 4.5 USD used -> refused", not KE.goodwill_ok("someone")[0])
_USED.update(day=0.0, week=0.0)

C = G.capcfg()
H = {"p1": {"payer": "plan", "paid": True, "total": 0.6 * DAYCAP, "consumed": 0.0}}
dd, ww, why = G.goodwill_caps(6.0, 3.0, DAYCAP, H, NOW, [], [], C)[:3]
check("paid work holds 60%% of the room: day shrinks (%.2f < 6), never below 3; week stays 3 - %s" % (dd, why),
      3.0 - 1e-9 <= dd < 6.0 and ww == 3.0)
H = {"f1": {"payer": "plan", "paid": False, "total": 0.6 * DAYCAP, "consumed": 0.0}}
dd = G.goodwill_caps(6.0, 3.0, DAYCAP, H, NOW, [], [], C)[0]
check("free work holding 60%% of the room does not lower the budget (no feedback loop): %.2f" % dd, abs(dd - 12.0) < 1e-9)
H = {"p1": {"payer": "plan", "paid": True, "total": 0.3 * DAYCAP, "consumed": 0.0}}
dd = G.goodwill_caps(6.0, 3.0, DAYCAP, H, NOW, [], [], C)[0]
check("paid work holding 30%% of the room (+ kept): near the owner's number, no growth (%.2f)" % dd, 4.5 <= dd <= 6.0 + 1e-9)
dd = G.goodwill_caps(6.0, 3.0, 2.0, {}, NOW, [], [], C)[0]
check("a tiny room (2 USD/day): growth never past the idle room (%.2f <= 6 + 2)" % dd, dd <= 8.0 + 1e-9)
rnd = random.Random(11)
bad = 0
for _ in range(2000):
    H = {}
    for i in range(rnd.randint(0, 10)):
        tot = rnd.uniform(0.2, 40)
        H[("pre_q%d" if rnd.random() < 0.2 else "m%d") % i] = {"payer": "plan", "paid": rnd.random() < 0.5, "total": tot,
                                                              "consumed": rnd.uniform(0, tot * 1.5)}
    times = [NOW - rnd.uniform(0, 40 * 86400) for _ in range(rnd.randint(0, 60))]
    dc = rnd.uniform(0.5, 300)
    dd, ww = G.goodwill_caps(6.0, 3.0, dc, H, NOW, times, [], C, trouble=rnd.random() < 0.3)[:2]
    if not (3.0 - 1e-9 <= dd <= 12.0 + 1e-9 and 3.0 - 1e-9 <= ww <= 4.5 + 1e-9 and (dd <= 6.0 + 1e-9 or dd <= 6.0 + dc + 1e-9)):
        bad += 1
check("2000 random states: day within [3, 12], person week within [3, 4.5] (%d bad)" % bad, bad == 0)
open(G._f("RES_FILE"), "w").write("{broken")
check("fail-safe: a broken reservations file -> the owner's numbers", KE.goodwill_caps()[:2] == (6.0, 3.0))

print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
