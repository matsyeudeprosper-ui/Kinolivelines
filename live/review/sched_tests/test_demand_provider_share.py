"""12-25 owner: a share of each hunt round looks for buyers for the providers he already has, never all of it.
Synthetic plan + fake brain + temp store; no network."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "robots"))
import kino_demand as D
D.LOG = os.path.join(tempfile.mkdtemp(), "d.log")        # 12-26: before the first call (pick_queries logs ALLOC lines)

ok = True
def chk(n, c):
    global ok; ok = ok and bool(c); print(("OK  " if c else "FAIL") + " " + n)

plan = [{"platform": "bluesky", "lang": "en", "q": "a%d" % i} for i in range(60)] + \
       [{"platform": "bluesky", "lang": "fr", "q": "p%d" % i, "for": "prov.example"} for i in range(30)]
r = D.pick_queries(plan, {}, 1798200000, n=48)
nf = sum(1 for x in r if x.get("for"))
chk("about 40%% of the round for providers (%d of %d)" % (nf, len(r)), len(r) == 48 and nf == round(48 * D.PROVIDER_SHARE))
r = D.pick_queries([x for x in plan if not x.get("for")], {}, 1798200000, n=48)
chk("no provider searches: the round is full of the rest", len(r) == 48)
chk("the 'for' tag survives cleaning", D._clean_plan([{"platform": "bluesky", "q": "need braids", "for": "p1"}])[0]["for"] == "p1")
seen = {}
def brain(system, user, model):
    seen["sys"] = system
    return [{"platform": "bluesky", "lang": "fr", "q": "q%d" % i, **({"for": "p1"} if i % 2 else {})} for i in range(20)]
store = os.path.join(tempfile.mkdtemp(), "demand.json")
D.LOG = os.path.join(os.path.dirname(store), "d.log")
p = D.plan_queries(now=1798200000, brain=brain, store=store, force=True, providers="- p1 [YES]: braids (where: Paris)")
chk("plan prompt carries the providers", "p1 [YES]: braids" in seen["sys"] and "40%" in seen["sys"])
chk("plan keeps provider-tagged searches", sum(1 for x in p if x.get("for")) == 10)
D.plan_queries(now=1798200000, brain=brain, store=store, force=True, providers="")
chk("no providers: no provider section", "PROVIDERS WHO WAIT" not in seen["sys"])
print("ALL OK" if ok else "SOME FAILED")
