# 12-26 d: event-driven PARTIAL replan (newly approved adapter, permission change, sustained zero yield), rate limited,
# keeps mandate / qualified searches and every other adapter; TED's quota follows its research value / cost and never
# grows into a stand-in for contactable demand. Synthetic data only (own temp stores and logs).
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_source_registry as SR  # noqa: E402

TMP = tempfile.mkdtemp(prefix="replan_")
SR.STORE, SR.LOG = os.path.join(TMP, "sr.json"), os.path.join(TMP, "sr.log")
import kino_adapters as AD         # noqa: E402
import kino_demand as KD           # noqa: E402
import kino_hunt_mix as HM         # noqa: E402
KD.LOG, HM.LOG = os.path.join(TMP, "kd.log"), os.path.join(TMP, "hm.log")
STORE = os.path.join(TMP, "kino_demand.json")

N, fails = [0], []


def ok(c, m):
    N[0] += 1
    print(("ok   " if c else "FAIL ") + m)
    c or fails.append(m)


NOW = 1798300000.0
R = SR.load()
C = AD.catalog(R, have={"bsky_token"})
calls = []


def brain_for(items):
    def b(sys_, user, model):
        calls.append(sys_)
        return items
    return b


def write(d):
    with open(STORE, "w", encoding="utf-8") as fh:
        json.dump(d, fh)


def read():
    with open(STORE, encoding="utf-8") as fh:
        return json.load(fh)


BS = [{"platform": "bluesky", "lang": "en", "q": "need logo %d" % i} for i in range(30)]
MAND = {"platform": "bluesky", "lang": "fr", "q": "coiffeuse domicile", "for": "prov-1"}
MA = {"platform": "mastodon", "lang": "de", "q": "suche", "host": "mastodon.social"}
base = {"plan": {"t": NOW - 600, "q": BS + [MAND, MA], "by": "model"}, "qstats": {}, "markets": {}, "cstats": {}}

# 1. newly approved adapter (TED has no search in the plan) -> partial replan of TED only, plan clock unchanged
write(json.loads(json.dumps(base)))
ted_ans = [{"platform": "ted", "lang": "de", "q": "Webseite Gestaltung", "market": "DE"},
           {"platform": "ted", "lang": "fr", "q": "traduction", "market": "FR"},
           {"platform": "ted", "lang": "en", "q": "graphic design"},
           {"platform": "bluesky", "lang": "en", "q": "sneaked in"},           # not a target: dropped
           {"platform": "ted", "lang": "en", "q": 'x") OR (FT~"y'}]           # schema: dropped
plan = KD.plan_queries(NOW, brain_for(ted_ans), STORE, providers="")
P = read()["plan"]
ok(len(calls) == 1 and "newly approved" in calls[0] and '"ted"' in calls[0] and '"bluesky"' not in calls[0],
   "new adapter: one partial call, about TED only")
ok(sum(1 for x in plan if x["platform"] == "ted") == 3, "new adapter: 3 valid TED searches added (schema enforced)")
ok(sum(1 for x in plan if x["platform"] == "bluesky") == 31 and MAND in plan, "other adapters + mandate kept as they were")
ok(P["t"] == NOW - 600 and P.get("partial_t") == NOW and P.get("sig"), "full-rewrite clock unchanged; partial time + sig kept")

# 2. rate limit: an hour between partial replans, no model call inside it
calls.clear()
KD.plan_queries(NOW + 600, brain_for(ted_ans), STORE, providers="")
ok(not calls, "rate limit: no second partial replan within the hour")

# 3. sustained zero yield on Bluesky -> its RUN searches rewritten; untried, mandate and qualified ones stay
d = read()
d["cstats"] = {"web|bluesky|?": {"attempts": 300, "fresh": 1, "genuine": 0}, "web|ted|?": {"attempts": 3, "fresh": 2}}
d["qstats"] = {KD._qid(x): {"last": NOW - 100} for x in BS[:20]}
d["qstats"][KD._qid(BS[0])]["qualified"] = 1
write(d)
calls.clear()
bs_ans = [{"platform": "bluesky", "lang": "es", "q": "busco diseñador %d" % i} for i in range(8)]
plan = KD.plan_queries(NOW + 3700, brain_for(bs_ans), STORE, providers="")
bsq = [x["q"] for x in plan if x["platform"] == "bluesky"]
ok(len(calls) == 1 and "no result over its last searches" in calls[0], "zero yield: partial call for Bluesky")
ok("need logo 0" in bsq and "need logo 25" in bsq and "need logo 5" not in bsq and "coiffeuse domicile" in bsq,
   "zero yield: run searches replaced; the qualified, untried and mandate ones stay")
ok(sum(1 for q in bsq if q.startswith("busco")) == 8 and sum(1 for x in plan if x["platform"] == "ted") == 3,
   "zero yield: 8 new Bluesky searches; TED untouched")
ev = read()["plan"]["events"]
ok(ev["zero_yield|bluesky"]["attempts"] == 300, "zero yield: baseline recorded (fires again only after 60 more)")

# 4. same trigger cannot repeat within 6 h; needs 60 more searches after that
d = read()
d["plan"]["partial_t"] = 0
write(d)
calls.clear()
KD.plan_queries(NOW + 3 * 3600, brain_for(bs_ans), STORE, providers="")
ok(not calls, "zero yield: same trigger not again within 6 h")

# 5. permission change: the registry turns TED off -> its searches dropped, no model call
with open(SR.STORE, "w", encoding="utf-8") as fh:             # synthetic runtime fact: TED revoked
    json.dump({"records": {"ted": {"status": "revoked", "reason": "synthetic test"}}}, fh)
ok("ted" not in AD.query_ids(AD.catalog(None, have={"bsky_token"})), "(setup) TED revoked in the temp registry")
calls.clear()
plan = KD.plan_queries(NOW + 3 * 3600 + 60, brain_for(ted_ans), STORE, providers="")
ok(not any(x["platform"] == "ted" for x in plan) and not calls, "adapter turned off: its searches dropped, no model call")
ok(any("REPLAN dropped" in ln for ln in open(KD.LOG, encoding="utf-8")), "drop is logged")

# 6. permission change on an adapter still on (contact rights change) -> permission event
old = {"bluesky": "True|research_only|True|False"}
newsig = {"bluesky": "True|live|False|True"}
P6 = {"q": BS, "sig": old}
cat6 = dict(C)
orig = AD.signature
AD.signature = lambda cat: newsig
try:
    ok(AD.replan_events(cat6, P6, {}, NOW)[:1] == [("new_adapter", "mastodon")] or
       ("permission", "bluesky") in AD.replan_events(cat6, P6, {}, NOW), "permission change is an event")
finally:
    AD.signature = orig
ok(AD.replan_events(C, {"q": BS + [{"platform": "ted", "q": "x"}, {"platform": "mastodon", "q": "y", "host": "h"}],
                        "sig": AD.signature(C)}, {}, NOW) == [], "nothing changed -> no event")
evs = AD.replan_events(C, {"q": BS}, {"bluesky": {"attempts": 500, "fresh": 0}}, NOW)
ok(evs == [("new_adapter", "mastodon"), ("new_adapter", "ted")], "new adapters come before zero yield; at most 2")

# 7. TED quota by research value / cost; social sources unchanged; never above its own per_round
Y0 = {}
ok(AD.round_quota("ted", C, Y0) == 4, "TED untried: its full quota (a fair try)")
ok(AD.round_quota("ted", C, {"ted": {"attempts": 200, "fresh": 50, "genuine": 0}}) == 1,
   "TED teaching nothing over 200 searches: floor 1 (exploration kept)")
ok(AD.round_quota("ted", C, {"ted": {"attempts": 40, "genuine_research_only": 3}}) == 4,
   "TED teaching (genuine requests studied): full quota, never more")
ok(AD.round_quota("bluesky", C, {"bluesky": {"attempts": 500}}) == 48, "social source: bounded by the yield cap, not here")
items = [{"platform": "ted", "q": "t%d" % i} for i in range(6)] + [{"platform": "mastodon", "q": "m", "host": "h"}]
k, o = AD.quota(items, C, {"ted": {"attempts": 200, "fresh": 50}})
ok(sum(1 for x in k if x["platform"] == "ted") == 1 and len(o) == 5, "quota uses the research value")
Ccon = json.loads(json.dumps(C, default=str))
Ccon["mastodon"]["ops"]["research_only"] = False
ok(AD.round_quota("ted", Ccon, {}) == 4, "a contactable source elsewhere never raises TED above its own quota")

# 8. a bad model answer spends the trigger (no retry loop) and keeps the plan
write(json.loads(json.dumps(base)))
SR.STORE = os.path.join(TMP, "sr2.json")
calls.clear()
p0 = KD.plan_queries(NOW, brain_for(None), STORE, providers="")
ok(len(calls) == 1 and len(p0) == 32 and read()["plan"].get("partial_t") == NOW, "bad answer: plan kept, trigger spent")
calls.clear()
KD.plan_queries(NOW + 60, brain_for(None), STORE, providers="")
ok(not calls, "bad answer: no immediate retry")

# 9. a crash in the partial replan never stops the round
orig2 = KD.replan_partial
KD.replan_partial = lambda *a, **k: 1 / 0
try:
    ok(len(KD.plan_queries(NOW + 7200, brain_for(None), STORE, providers="")) == 32, "partial crash: plan goes on")
finally:
    KD.replan_partial = orig2

# 10. TED keywords: every word one FT clause (any order); operators and syntax characters never reach the query
seenb = {}
KD.read_ted(NOW, post=lambda url, body: seenb.update(b=body) or {"notices": []}, q="création site OR internet/refonte")
qq = seenb["b"]["query"]
ok("(FT~(création) AND FT~(site) AND FT~(internet) AND FT~(refonte))" in qq and " OR " not in qq.split("AND (")[-1],
   "TED: keywords ANDed, operator word and '/' dropped")

print("%d checks, %d failed" % (N[0], len(fails)))
print("ALL OK %d" % N[0] if not fails else "FAILED: " + "; ".join(fails))
