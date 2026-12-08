"""Master evaluation 2026-12-07, "helper dispatch spending-limit race": two real missions sent at the same moment must not
both pass a daily cap that only one fits. Temp store, a fake slow provider, a fake ledger - no money, no network, nobody
contacted. Also: the budget envelope (fund_from_budget) under two calls at once.

    python review/eval/test_spend_race.py
"""
import os, sys, tempfile, threading, time, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
sys.modules["kino_ledger"] = types.SimpleNamespace(add=lambda *a, **k: None)      # never touch the real ledger
import kino_gateway as G
import kino_treasury as KT
KT.can_commit = lambda *a, **k: ""                 # the fake provider has no wallet (treasury tested in test_applied)

tmp = tempfile.mkdtemp(prefix="race_")
G.STORE, G.AUDIT = os.path.join(tmp, "gw.json"), os.path.join(tmp, "audit.jsonl")
fails = []


def ck(n, c, i=""):
    print(("PASS " if c else "FAIL ") + n + ("" if c else "  <- %s" % (i,)))
    c or fails.append(n)


def _q(m, hint):                         # 2026-12-08: the gateway re-quotes right before a send (fresh, firm price)
    return {"ok": True, "cost_eur": m["quotes"][0]["cost_eur"], "fee_eur": 0, "eta_h": 1, "firm": True, "meets": {}}


class Slow:
    sent = []
    quote = staticmethod(_q)

    def dispatch(self, m, brief, key, q):
        time.sleep(0.4)                  # the provider takes its time: both sends are "in flight" together
        Slow.sent.append(key)
        return {"ok": True, "ext": "x-" + key}


G.provider = lambda name: Slow()
G.enabled = lambda name, d=None: True
G._brief = lambda m: {"task": "a stub task long enough", "deadline": 1, "proof": "a photo", "place": "Lyon"}
G.move = lambda *a, **k: "ok"


def mission(mid, cost):
    return {"id": mid, "lab": False, "status": "funded", "chosen": "fake", "uid": "kctest991", "jobs": [], "spent": 0,
            "quotes": [{"provider": "fake", "cost_eur": cost, "fee_eur": 0}], "funds": {"eur": cost + 5, "refs": []},
            "price": {"total": cost + 5, "cost_out": cost}, "deadline": time.time() + 86400,
            "presence": True}                    # someone goes somewhere: no website is used (round 3 site gate: closed by default)


def setup(cap_day, costs):
    def f(d):
        d["budget"].update({"day_eur": cap_day, "month_eur": 1000, "per_mission_eur": 100})
        d["missions"] = {"m%d" % i: mission("m%d" % i, c) for i, c in enumerate(costs)}
        d["spent"], d["reserved"] = {}, {}
    G._mut(f)
    Slow.sent = []


# 1. two 40 EUR sends against a 60 EUR day cap, at the same moment
setup(60, [40, 40])
R = {}
T = [threading.Thread(target=lambda k=k: R.__setitem__(k, G.dispatch(k))) for k in ("m0", "m1")]
[t.start() for t in T]
[t.join() for t in T]
ok = [k for k, v in R.items() if v.get("ok")]
ck("only one of two parallel sends passes the day cap", len(ok) == 1 and len(Slow.sent) == 1, R)
d = G._j()
ck("spent today = 40, nothing left reserved", abs(float(d["spent"].get(time.strftime("%Y-%m-%d"), 0)) - 40) < 0.01
   and not d["reserved"], (d["spent"], d["reserved"]))

# 2. a refused send frees its reservation
setup(100, [40])
G.provider = lambda name: types.SimpleNamespace(dispatch=lambda *a: {"ok": False, "err": "provider down"}, quote=_q)
r = G.dispatch("m0")
ck("failed send frees the held money", "err" in r and not G._j()["reserved"], (r, G._j()["reserved"]))
G.provider = lambda name: Slow()

# 3. the budget envelope: two missions at once, room for one
setup(1000, [30, 30])
G._mut(lambda d: d["budget"].update({"ops_month_eur": 40}))
G.fund = lambda mid, eur, ref, by="": "ok"
G.get = lambda mid: G._j()["missions"].get(mid)
R2 = {}
T = [threading.Thread(target=lambda k=k: R2.__setitem__(k, G.fund_from_budget(k, "ops"))) for k in ("m0", "m1")]
[t.start() for t in T]
[t.join() for t in T]
used = float(G._j()["spent"].get(time.strftime("%Y-%m") + ":ops", 0))
ck("budget envelope never overspent", used <= 40.005 and sum(1 for v in R2.values() if v == "ok") == 1, (used, R2))
# 4. kino_spend (Kino's own purchases): two 30 EUR checks at the same moment against the 50 EUR day limit
sys.modules["kino_mail"] = types.SimpleNamespace(send_now=lambda *a, **k: None, OWNER_EMAIL="")   # no mail goes out
import kino_spend as KS
KS.STORE, KS.OFF, KS.NOTIFY = os.path.join(tmp, "spend.json"), os.path.join(tmp, "off"), None
R3 = []
T = [threading.Thread(target=lambda: R3.append(KS.check(30, "postage", "postcard to a test person"))) for _ in range(2)]
[t.start() for t in T]
[t.join() for t in T]
ck("only one of two parallel 30 EUR purchases passes the 50 EUR day", sum(1 for ok, _ in R3 if ok) == 1, R3)
KS.record(30, "postage", "postcard to a test person")
ck("record consumes the hold (no double count)", KS.totals()["day"] == 30 and not KS._j().get("holds"), (KS.totals(), KS._j().get("holds")))
ok, _ = KS.check(20, "postage", "postcard to a test person"); KS.release(20, "postage")
ck("released hold frees the amount", ok and KS.totals()["day"] == 30, KS.totals())
print("RESULT", "OK" if not fails else "%d FAILED" % len(fails))
sys.exit(1 if fails else 0)
