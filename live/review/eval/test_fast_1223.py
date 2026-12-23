"""12-23 owner: a fast commercial execution machine. Hot requests get their own lane (fast_round), never behind the backlog,
never frozen by the share's new-profile pause; the background round leaves them alone; two lanes never double-work a
profile. Synthetic data, temp stores, a fake model."""
import os, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_match as M
M.STORE = os.path.join(tempfile.mkdtemp(), "never_live.json")
tmp = tempfile.mkdtemp()
M.LOG = os.path.join(tmp, "m.log"); M.CALLS_LOG = os.path.join(tmp, "calls.log"); M.FAST = os.path.join(tmp, "fast.json")
ok = fail = 0
def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("ok   " if cond else "FAIL ") + name)

S = os.path.join(tmp, "m.json")
now = 1_800_000_000.0
def lead(text, age, fresh="hot"):
    return {"where": "bluesky", "who": "@a.test", "text": text, "posted": now - age, "found": now - age + 60, "fresh": fresh,
            "lang": "en", "klass": "rejected", "asks": True, "intent": "hire", "can_pay": "likely", "buyer": "business",
            "ctx": {"contact_ok": True, "still_open": True, "genuine_buyer": True}}
UH, UO = "https://bsky.test/hot-logo", "https://bsky.test/old-logo"
M.intake(now, leads={UH: lead("Need a logo for my bakery today", 120)}, suppliers={}, path=S)
M.intake(now - 9 * 3600, leads={UO: lead("Need a logo for my shop", 10 * 3600, "warm")}, suppliers={}, path=S)
h, o = M.pid(UH), M.pid(UO)
P = M.load(S)["profiles"]
check("a fresh request under 6 h is hot", M.is_hot(P[h], now))
check("a request in his book for 9 h is not hot", not M.is_hot(P[o], now))
check("a mandated request is hot whatever its age", M.is_hot(dict(P[o], mandate={"provider": "x"}), now))
check("a closed request is never hot", not M.is_hot(dict(P[h], closed=True), now))
check("hot work: the hot one needs reading, the old one is not listed", M.hot_work(M.load(S), now) == {h: "read"})

seen = []
def ask(sys_, user):
    seen.append(user)
    n = user.count("\n\n") + 1
    if "privacy" in sys_.lower() and "route" not in sys_.lower()[:200]:
        return {"items": [{"n": i, "ok": True, "verdict": "ok", "privacy": "ok"} for i in range(1, n + 1)]}
    return {"items": [{"n": i, "route": "self", "model": "own_work", "service": "logo", "why": "he draws logos",
                       "service_key": "logo"} for i in range(1, n + 1)]}

# the fast lane touches only the hot profile
M._mut(lambda d: [p.update(state="open", privacy="ok", read={"service": "logo"}) for p in d["profiles"].values()], S)
M._SCOPE.v = ("fast", {h})
r = M.route_round(now, ask=ask, path=S, know="YOUR SERVICES: logo")
M._SCOPE.v = None
check("fast scope: only the hot request is routed", set(r) == {h} and o not in r)
check("fast scope used one model call", len(seen) == 1)

# the background lane leaves the hot one alone
seen.clear()
M._mut(lambda d: d["profiles"][h].pop("route", None), S)
M._SCOPE.v = ("bg", {h}, {h, o})
r = M.route_round(now, ask=ask, path=S, know="YOUR SERVICES: logo")
M._SCOPE.v = None
check("background scope: the hot request is left to its lane", h not in r and o in r)

# a profile that arrives during a background round belongs to the next round, not this one
M._SCOPE.v = ("bg", set(), {h})
check("background: a profile born after the round started is not in it", not M._scoped(o) and M._scoped(h))
M._SCOPE.v = None
check("no scope (single run, tests, old callers): everything in", M._scoped(o) and M._scoped(h))

# fast_round end to end on the test store: routes the hot one, records what still waits, never posts
seen.clear()
r = M.fast_round(now, ask=ask, path=S)
check("fast_round: hot one already routed -> own step waiting (no income writer on a test store)",
      r.get("hot") == 1 and r.get("waiting") == {"own": 1})
check("fast_round routed the hot one (its route was removed above) in one call", len(seen) == 1)
seen.clear()
r = M.fast_round(now + 5, ask=ask, path=S)
check("a second pass makes no model call for an already-decided request", len(seen) == 0 and r.get("waiting") == {"own": 1})
check("fast_round returns its time", "took_s" in r)

# the scope is per thread: a background round in one thread does not narrow a fast pass in another
res = {}
def bg():
    M._SCOPE.v = ("bg", set(), set())
    threading.Event().wait(0.2)
    res["bg"] = M._scoped(h)
    M._SCOPE.v = None
t = threading.Thread(target=bg); t.start()
threading.Event().wait(0.05)
M._SCOPE.v = ("fast", {h})
res["fast"] = M._scoped(h)
M._SCOPE.v = None
t.join()
check("scopes are per thread (lanes run side by side)", res == {"bg": False, "fast": True})

# nothing hot -> nothing done, no model
M._mut(lambda d: d["profiles"][h].update(closed=True), S)
seen.clear()
check("nothing hot -> fast_round is a no-op", M.fast_round(now, ask=ask, path=S) == {} and len(seen) == 0)
check("the live state file was not written by a test", not os.path.exists(M.FAST))
# a member's Facebook customer is never matched here: it must not keep the fast lane awake forever
_hm = {"profiles": {"mm": {"id": "mm", "side": "demand", "state": "open", "privacy": "ok", "fp": "f", "first": 0,
                           "mandate": {"member": "u1"}, "route": {"route": "external", "fp": "f", "by": "mandate"}}},
       "matches": {}}
check("a member's mandated customer is no endless 'match' step", M.hot_work(_hm, time.time()) == {})
print("%d ok, %d fail" % (ok, fail))
