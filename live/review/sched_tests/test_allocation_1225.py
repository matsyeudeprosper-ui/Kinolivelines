# 12-25 c: provider-lane allocation from on-disk evidence (synthetic data only, temp stores)
import sys, os, json, tempfile, random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_demand as KD
fails = []
N = [0]
def ok(c, m):
    N[0] += 1
    print(("ok   " if c else "FAIL ") + m); c or fails.append(m)
tmp = tempfile.mkdtemp(prefix="alloc_")
KD.MATCH_STORE = os.path.join(tmp, "match.json")
KD.SPEND_STORE = os.path.join(tmp, "spend.json")
KD.LOG = os.path.join(tmp, "demand.log")
now = 1798200000.0
F = {"platform": "bluesky", "lang": "fr", "q": "cherche tresses", "for": "instagram.com/x"}
O = {"platform": "bluesky", "lang": "en", "q": "need a website"}
def lead(i, lane_item, **kw):
    r = {"url": "at://t/%d" % i, "src": "demand_bsky", "found": now - 3600, "qid": KD._qid(lane_item), "channel": "bsky_reply",
         "scan": "pay", "klass": "confirmed_hot", "qualified": True, "country": "FR", "catalogue_eur": 9.99}
    r.update(kw); return r
def store(leads, runs_f=50, runs_o=50):
    return {"plan": {"q": [F, O]}, "lanes": {"for": {"runs": runs_f}, "own": {"runs": runs_o}},
            "leads": {r["url"]: r for r in leads}}
# 1 empty disk: prior 40 %, every missing signal named
a = KD.allocation({}, now)
ok(abs(a["share"] - KD.PROVIDER_SHARE) < 0.01, "no evidence -> 40%% prior (%s)" % a["share"])
ok(any("cost" in x for x in a["nodata"]) and any("demand(for" in x for x in a["nodata"]), "missing signals are named: %s" % a["nodata"])
# 2 genuine reachable payable demand in the provider lane -> share up, capped
a = KD.allocation(store([lead(i, F) for i in range(6)]), now)
ok(a["share"] == KD.SHARE_MAX, "provider lane has genuine payable demand -> capped 65%% (%s)" % a["share"])
# 3 same demand in own lane -> share falls to floor (exploration keeps 15 %)
a = KD.allocation(store([lead(i, O, catalogue_eur=59.0) for i in range(6)]), now)
ok(a["share"] == KD.SHARE_MIN, "own lane wins -> floor 15%% kept (%s)" % a["share"])
# 4 payment feasibility: a sanctioned country is worth nothing
import kino_payelig as PE
bad = next(iter(PE.WHOP_BLOCKED))
a1 = KD.allocation(store([lead(i, F, country="FR") for i in range(3)] + [lead(10 + i, O) for i in range(3)]), now)
a2 = KD.allocation(store([lead(i, F, country=bad) for i in range(3)] + [lead(10 + i, O) for i in range(3)]), now)
ok(a2["share"] < a1["share"] and a2["lanes"]["for"]["pay_no"] == 3, "blocked payer country lowers the lane (%s < %s)" % (a2["share"], a1["share"]))
# 5 unknown country -> prior, said so
a3 = KD.allocation(store([lead(i, F, country="") for i in range(3)]), now)
ok(any(x.startswith("pay(for") for x in a3["nodata"]) and a3["lanes"]["for"]["pay_unknown"] == 3, "unknown country uses the prior and says so")
# 6 margin: bigger own fee -> more weight
a4 = KD.allocation(store([lead(1, F, catalogue_eur=5.0), lead(2, O, catalogue_eur=5.0)]), now)
a5 = KD.allocation(store([lead(1, F, catalogue_eur=50.0), lead(2, O, catalogue_eur=5.0)]), now)
ok(a5["share"] > a4["share"], "higher net margin in a lane raises it (%s > %s)" % (a5["share"], a4["share"]))
# 7 reachability: no channel counts less
a6 = KD.allocation(store([lead(1, F, channel="", contact=None), lead(2, O), lead(3, O)]), now)
a7 = KD.allocation(store([lead(1, F), lead(2, O), lead(3, O)]), now)
ok(a6["share"] < a7["share"], "unreachable lead counts less (%s < %s)" % (a6["share"], a7["share"]))
# 8 provider fit from the match store
json.dump({"profiles": {"p1": {"side": "demand", "url": "at://t/1"}}, "matches": {"m": {"demand": "p1", "fit": "good"}}},
          open(KD.MATCH_STORE, "w"))
a8 = KD.allocation(store([lead(1, F, catalogue_eur=None), lead(2, O), lead(3, O)]), now)
a7b = KD.allocation(store([lead(1, F, catalogue_eur=None), lead(2, O), lead(3, O)]), now) if False else None
os.remove(KD.MATCH_STORE)
a7b = KD.allocation(store([lead(1, F, catalogue_eur=None), lead(2, O), lead(3, O)]), now)
ok(a8["lanes"]["for"]["fit_known"] == 1 and a8["share"] > a7b["share"], "a good provider match raises fit (%s > %s)" % (a8["share"], a7b["share"]))
# 9 conversion: replies after contact
c1 = KD.allocation(store([lead(i, F, income_status="applied") for i in range(5)] + [lead(9, O)]), now)
c2 = KD.allocation(store([lead(i, F, income_status="applied", replied=now) for i in range(5)] + [lead(9, O)]), now)
ok(c2["lanes"]["for"]["conv"] > c1["lanes"]["for"]["conv"] and c2["share"] >= c1["share"], "replies raise conversion (%s > %s)" % (c2["lanes"]["for"]["conv"], c1["lanes"]["for"]["conv"]))
# 10 rejected / seller / radar / old leads do not count
junk = [lead(1, F, klass="rejected", qualified=False), lead(2, F, seller=True), lead(3, F, src="radar_muse"),
        lead(4, F, found=now - 30 * 86400)]
a9 = KD.allocation(store(junk), now)
ok(a9["lanes"]["for"]["genuine"] == 0 and a9["not_search_leads"] == 1, "rejected, sellers, radar and old leads are not demand")
# 11 cost from the spend guard, same both lanes, not moving the share
json.dump({"hours": {str(int(now - 1800)): {"demand": 1.5}}}, open(KD.SPEND_STORE, "w"))
s1 = store([lead(1, F), lead(2, O), lead(3, O)]); s1["rounds"] = [{"t": now - 600, "searches": 30}]
a10 = KD.allocation(s1, now)
ok(a10["cost_usd_per_run"] == 0.05 and a10["share"] == a7["share"], "cost/run read from spend guard (%s), share unchanged" % a10["cost_usd_per_run"])
# 12 pick_queries logs the inputs and uses the share
plan = [F, O] + [dict(F, q="f%d" % i) for i in range(9)] + [dict(O, q="o%d" % i) for i in range(9)]
d = store([lead(i, F) for i in range(6)]); d["plan"] = {"q": plan}
r = KD.pick_queries(plan, d, now, n=10, rnd=random.Random(1))
nf = sum(1 for x in r if x.get("for"))
log = open(KD.LOG, encoding="utf-8").read() if os.path.exists(KD.LOG) else ""
ok("ALLOC share=" in log and "worth/run=" in log and "prior for:" in log, "round logs the inputs and the share")
ok(d["alloc"]["share"] == KD.SHARE_MAX and nf >= int(round(10 * d["alloc"]["share"])), "round takes share x searches for providers (%d)" % nf)
# 13 lane tag on a new lead wins over the plan
ok(KD._lead_lane({"lane": "own", "for_provider": "x"}, {}) == "own", "stored lane tag is the truth")
print("ALL OK %d" % N[0] if not fails else "FAILED %d" % len(fails))
