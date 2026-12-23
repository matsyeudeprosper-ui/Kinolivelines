"""test_income_gate.py (2026-12-11, owner: "lightweight automated monitoring of verified sources; do not waste expensive
reasoning calls repeatedly checking empty marketplaces") - offline, synthetic items only, temp stores, no network, the model
is a stub that records every call.
1. kino_income.gate: unfunded / deposit / credits / wallet signature / unready source / dropped source / already seen /
   closed / negative expected value (econ: a 100 USD contest with 200 entrants and hours of work) never reach the model;
   a funded new item from a ready source does - once; a 5 USD, 2-minute funded non-contest task passes (12-11: no fixed
   size line); the econ score and its parts are written on the item
2. per-source counters (fetched / passed_gate / judged / blocked)
3. discover never polls a dropped source; weekly feeds polled once a week; HN/fedi leads never model-judged in run_once
4. register: dropped platforms written with status, reason, date; the code wins over a stored 'ready'
5. kino_bounty.qualify_some: model only for NEW + FUNDED + OPEN issue (one GitHub call); a 'later' reuses its verdict"""
import os, sys, tempfile, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_income as I
import kino_calib as KC
import kino_bounty as KB
import kino_sources as KSRC

T = tempfile.mkdtemp()
LIVE_STORE = I.STORE
I.STORE, I.LOG, I.MAIL = os.path.join(T, "income.json"), os.path.join(T, "income.log"), os.path.join(T, "mail.json")
KC.STORE = os.path.join(T, "calib.json")
KB.LOG = os.path.join(T, "bounty.log")


def _no_net(*a, **k):
    raise RuntimeError("network is not allowed in tests")


I._get = _no_net
I._brain = I._brain_json = _no_net
KB._gh_or = _no_net
KSRC.repo_alive = lambda repo, **k: (True, "synthetic", False)
import kino_promotedby as _KPb             # 12-23 test isolation: run_once polls PromotedBy - its book and log in temp, no network
_KPb.FILE, _KPb.HERE = os.path.join(T, "promotedby.json"), T
_KPb._call = lambda *a, **k: (0, {})
KB._room = lambda: ({"steps": 400}, 0.05)
I.COSTS_FILE = os.path.join(T, "no_costs.jsonl")          # no cost log -> the default measured step cost (0.05)
I._STEP.update(t=0.0, usd=None, n=0)
OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


CALLS = []


def stub(system, user):
    CALLS.append(user)
    return {"can_do": True, "why": "synthetic", "minutes": 60, "risk": "low", "ai_allowed": "yes", "looks_real": True,
            "plan": "x", "kind": "code", "recurring": False}


def item(i, **k):
    o = {"id": "syn:%s" % i, "src": "synthready", "via": "synth", "title": "Synthetic task %s" % i,
         "url": "https://example.invalid/%s" % i, "text": "synthetic", "tags": [], "amount": 200.0, "currency": "USD",
         "rail": "paypal", "pay_state": "escrowed", "grade": "B", "lane": "agent", "accept": "human-review",
         "claims_open": True, "status": "eligible", "first": time.time(), "extra": {}}
    o.update(k)
    return o


I.set_account("synthready", "ready", "synthetic")
I.set_account("synthwait", "needs_owner", "synthetic")
I.set_account("makefun", "ready", "synthetic - must stay dropped")
ITEMS = {
    "unfunded": item("unfunded", pay_state="promised"),
    "deposit": item("deposit", extra={"entry_fee": 1.0}),
    "claimdep": item("claimdep", extra={"claim_deposit": 5}),
    "credits": item("credits", rail="credits"),
    "points": item("points", currency="POINTS"),
    "wallet": item("wallet", extra={"requires_signature": True}),
    "unready": item("unready", src="synthwait"),
    "dropped": item("dropped", src="makefun"),
    "contest": item("contest", amount=100.0, accept="contest", extra={"entries": 200, "minutes": 300}),
    "closed": item("closed", claims_open=False),
    "micro": item("micro", amount=5.0, extra={"minutes": 2}),
    "seen": item("seen"),
    "lead": item("lead", kind="lead"),
    "good": item("good"),
}
I._mut(lambda d: (d["opps"].update({o["id"]: o for o in ITEMS.values()}),
                  d.__setitem__("model_seen", {"syn:seen": time.time() - 86400})))

print("1. the gate before any model call")
d = I._j()
for k, o in ITEMS.items():
    ok, code, why = I.gate(o, d.get("model_seen"), d)
    check("%-9s -> %s (%s)" % (k, "pass" if ok else code, why[:110]), ok == (k in ("good", "micro")))
b = {}
I.gate(ITEMS["contest"], None, d, None, b)
check("contest: negative expected value, parts written (%s)" % b.get("econ", {}).get("ev_usd"),
      b.get("econ", {}).get("ev_usd", 1) < 0 and b["econ"]["contest"] and b["econ"]["p"] < 0.01 and b["econ"]["parts"])
b = {}
I.gate(ITEMS["micro"], None, d, None, b)
check("5 USD / 2 min: positive EV above the floor (%s)" % b.get("econ", {}).get("ev_usd"),
      b.get("econ", {}).get("ev_usd", 0) >= I.ECON_FLOOR_USD and b["econ"]["minutes"] == 2)
I.evaluate(n=9, brain=stub)
check("the model was called exactly twice (%d)" % len(CALLS), len(CALLS) == 2)
check("...for the two passing items, best expected value first", len(CALLS) == 2 and "Synthetic task good" in CALLS[0]
      and "Synthetic task micro" in CALLS[1])
O = I._j()["opps"]
check("econ written on passed and failed items", O["syn:micro"].get("econ", {}).get("ok") is True
      and O["syn:contest"].get("econ", {}).get("ok") is False and "expected value" in O["syn:contest"].get("gate", ""))
for k in ITEMS:
    if k not in ("good", "micro"):
        check("%s never reached the model" % k, not any("Synthetic task %s\n" % k in c for c in CALLS))
O = I._j()["opps"]
check("blocked items keep their status and carry the gate reason", O["syn:unfunded"]["status"] == "eligible"
      and "promised" in O["syn:unfunded"].get("gate", ""))
check("judged item is in the persisted seen-set", "syn:good" in I._j().get("model_seen", {}))
I._mut(lambda d: d["opps"]["syn:good"].update(status="eligible"))        # even if it came back eligible
n0 = len(CALLS)
I.evaluate(n=9, brain=stub)
check("a second run: no model call at all (%d)" % (len(CALLS) - n0), len(CALLS) == n0)

print("2. per-source counters")
sc = I.source_counts(1)
check("passed_gate / judged for the ready source (%s)" % sc.get("synthready"),
      sc.get("synthready", {}).get("judged") == 2 and sc["synthready"]["passed_gate"] >= 2
      and sc["synthready"].get("econ_scored", 0) >= 3)
check("blocked reasons counted (%s)" % sc.get("synthready", {}).get("blocked"),
      all(r in sc.get("synthready", {}).get("blocked", {}) for r in ("unfunded", "spend", "credits", "wallet", "econ", "stale", "seen")))
check("unready and dropped sources counted as blocked", "source" in sc.get("synthwait", {}).get("blocked", {})
      and "source" in sc.get("makefun", {}).get("blocked", {}))

print("3. polling")
POLLED = []


def src(name, rows):
    def fn():
        POLLED.append(name)
        return rows
    return fn


I.SOURCES = {"makefun": src("makefun", []), "synthfeed": src("synthfeed", [item("feed1")]), "fedi": src("fedi", [])}
I.discover()
check("dropped source never polled (%s)" % POLLED, "makefun" not in POLLED and "synthfeed" in POLLED)
check("fetched counted per source", I.source_counts(1).get("synthready", {}).get("fetched") == 1)
POLLED.clear()
I.discover()
check("weekly feed not polled again within the week (%s)" % POLLED, "fedi" not in POLLED and "synthfeed" in POLLED)


def boom(*a, **k):
    raise AssertionError("judge_leads must not run")


I.judge_leads = boom
fake_kb = types.SimpleNamespace(run=lambda brain=None, n=10: {"n": n})
fake_src = types.SimpleNamespace(prefilter=lambda: {})
real_kb, real_src = sys.modules["kino_bounty"], sys.modules["kino_sources"]
sys.modules["kino_bounty"], sys.modules["kino_sources"] = fake_kb, fake_src
try:
    n0 = len(CALLS)
    r = I.run_once(brain=stub)
finally:
    sys.modules["kino_bounty"], sys.modules["kino_sources"] = real_kb, real_src
check("run_once: no lead judging, bounty step with n=3 (%s)" % r.get("bounty"), "leads" not in r and r.get("bounty") == {"n": 3})
check("run_once: the new funded feed item judged once (%d)" % (len(CALLS) - n0), len(CALLS) - n0 == 1)

print("4. register")
A = I._j()["accounts"]
check("dropped platforms stored with status, reason, date", all(A.get(k, {}).get("status") == "dropped" and A[k].get("need")
                                                                 and A[k].get("dropped") == "2026-12-11" for k in I.DROPPED))
check("code wins over a stored 'ready'", I.account("makefun")["status"] == "dropped")
check("promotedby / bountyhub / github not dropped", not any(k in I.DROPPED for k in ("promotedby", "bountyhub", "github")))

print("5. bounty: model only for new + funded + open")
I.set_account("bountyhub", "ready", "synthetic")
GH_CALLS = []
ISSUES = {"/repos/synth/open/issues/1": {"state": "open", "title": "open"},
          "/repos/synth/closed/issues/2": {"state": "closed", "title": "closed"},
          "/repos/synth/promised/issues/3": {"state": "open", "title": "promised"},
          "/repos/synth/open": {"default_branch": "main"}}


def fake_gh(method, path, default=None, **k):
    GH_CALLS.append(path)
    if path.startswith("/search/issues") and "is%3Amerged" in path:
        return {"total_count": 9}
    if path.startswith("/search/issues"):
        return {"total_count": 0}
    if "/comments" in path or "/contents/" in path:
        return [] if "/comments" in path else None
    return ISSUES.get(path, default)


KB._gh_or = fake_gh


def bh(i, repo, pay):
    return item("bh%d" % i, id="bountyhub:bh%d" % i, src="bountyhub", amount=40.0, pay_state=pay, live=True,
                url="https://github.com/synth/%s/issues/%d" % (repo, i), extra={"repo": "synth/" + repo, "issue": i})


I._mut(lambda d: d["opps"].update({o["id"]: o for o in (bh(1, "open", "escrowed"), bh(2, "closed", "escrowed"),
                                                         bh(3, "promised", "promised"))}))
BCALLS = []
YES = {"ai_allowed": "yes", "why": "ok", "cla": False, "doable": True, "minutes": 60, "odds": "high", "plan": "x",
       "win": "x", "risks": "x"}
KB.qualify_some(n=10, brain=lambda s, u: (BCALLS.append(u), dict(YES))[1])
O = I._j()["opps"]
check("model called once, for the funded open new bounty (%d)" % len(BCALLS), len(BCALLS) == 1 and "synth/open" in BCALLS[0])
check("closed issue declined by code, no model", O["bountyhub:bh2"]["status"] == "declined"
      and "closed" in (O["bountyhub:bh2"].get("bounty") or {}).get("why", ""))
check("closed issue cost exactly one GitHub call", sum(1 for p in GH_CALLS if "synth/closed" in p) == 1)
check("promised (unfunded) bounty: no GitHub call, no model, untouched", O["bountyhub:bh3"]["status"] == "eligible"
      and not any("synth/promised" in p for p in GH_CALLS))
n0 = len(BCALLS)
KB.qualify_some(n=10, brain=lambda s, u: (BCALLS.append(u), dict(YES))[1])
check("second run: nothing new, no model call", len(BCALLS) == n0)
I._mut(lambda d: d["opps"]["bountyhub:bh1"].update(status="later", bounty=dict(d["opps"]["bountyhub:bh1"]["bounty"],
                                                                                 checked=time.time() - 2 * 86400)))
KB.qualify_some(n=10, brain=lambda s, u: (BCALLS.append(u), dict(YES))[1])
check("a 'later' is re-checked with its stored verdict, no model call", len(BCALLS) == n0
      and I._j()["opps"]["bountyhub:bh1"]["status"] in ("qualified", "later"))
check("live store untouched (temp paths only)", I.STORE.startswith(T) and KC.STORE.startswith(T) and I.STORE != LIVE_STORE)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
