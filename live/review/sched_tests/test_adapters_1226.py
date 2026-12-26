# 12-26 c: registry-driven adapter catalog - planning and validation see only authorized adapters, unknown fails closed,
# research-only never feeds outreach, quotas hold, the yield cap can move budget into a new source. Synthetic data only.
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_source_registry as SR  # noqa: E402

TMP = tempfile.mkdtemp(prefix="adapters_")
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
ok(set(AD.query_ids(C)) == {"bluesky", "mastodon", "ted"}, "query adapters on now: bluesky, mastodon, ted")
ok(C["gb-contracts-finder"]["kind"] == "fixed" and C["gb-contracts-finder"]["eligible"], "Contracts Finder: fixed reader")
ok(C["radar"]["kind"] == "intake" and "supplier_registry" in C, "intake lanes are in the same catalog")
ok(all(C[k]["ops"]["research_only"] and not C[k]["ops"]["contact_native"] for k in ("bluesky", "mastodon", "ted")),
   "permitted operations come from the registry: these three are read-only now")
ok(not AD.catalog(R, have=set())["bluesky"]["eligible"], "an adapter whose needs are not met is off")

# unknown / unsupported fails closed
R2 = SR.load()
R2["ted"] = dict(R2["ted"], permissions=dict(R2["ted"]["permissions"], discover_read="unknown"))
ok("ted" not in AD.query_ids(AD.catalog(R2, have={"bsky_token"})), "reading 'unknown' -> adapter off")
R3 = {k: v for k, v in SR.load().items() if k != "mastodon"}
ok("mastodon" not in AD.catalog(R3), "an unregistered source is no adapter at all")
items = [{"platform": "bluesky", "q": "need a logo designer", "lang": "en"},
         {"platform": "reddit", "q": "hiring web dev", "lang": "en"},
         {"platform": "ted", "q": "website redesign", "lang": "en", "market": "fr"},
         {"platform": "ted", "q": 'x") OR (FT~"y', "lang": "en"},
         {"platform": "mastodon", "q": "hiring", "host": "mastodon.social"},
         {"platform": "mastodon", "q": "two words", "host": "mastodon.social"},
         {"platform": "made_up", "q": "anything"}]
cl = KD._clean_plan(items, C)
ok([x["platform"] for x in cl] == ["bluesky", "ted", "mastodon"], "plan: only eligible adapters, each by its own schema")
ok(cl[1]["market"] == "FR", "plan: a TED search keeps its market")
ok([x["platform"] for x in KD._clean_plan(items, AD.catalog(R2, have={"bsky_token"}))] == ["bluesky", "mastodon"],
   "plan: a TED search is dropped when TED may not be read")

# plan prompt carries the catalog
sec = AD.plan_section(C, {"bluesky": {"attempts": 307, "fresh": 0, "genuine": 0}})
ok('"ted"' in sec and "307 searches, 0 fresh" in sec and "READ ONLY" in sec and "Contracts" not in sec,
   "plan prompt: eligible query adapters, their yield, read-only said; fixed readers are not searched")
seen = {}


def brain(sys_, user, model):
    seen["sys"] = sys_
    return [{"platform": "ted", "q": "kw%d" % i, "lang": "en"} for i in range(4)] + \
           [{"platform": "bluesky", "q": "b %d" % i, "lang": "en"} for i in range(12)]


plan = KD.plan_queries(NOW, brain, STORE, force=True, providers="")
ok('SOURCES YOU MAY SEARCH NOW' in seen["sys"] and '"ted"' in seen["sys"], "plan_queries sends the catalog")
ok(sum(1 for x in plan if x["platform"] == "ted") == 4, "plan_queries keeps TED searches")

# quota + yield cap move budget into the new source
d = {"qstats": {}, "markets": {}, "cstats": {"web|bluesky|?": {"attempts": 300, "fresh": 0, "genuine": 0}}}
plan2 = [{"platform": "bluesky", "q": "b%d" % i, "lang": "en"} for i in range(40)] + \
        [{"platform": "ted", "q": "t%d" % i, "lang": "en"} for i in range(8)]
try:
    ch, rs = KD.pick_round(plan2, d, NOW, n=20)
except Exception as e:
    ch, rs = [], []
    ok(False, "pick_round raised %s" % e)
nt = sum(1 for x in ch if x["platform"] == "ted")
nb = sum(1 for x in ch if x["platform"] == "bluesky")
ok(nt == 4 and nb <= 7, "round: low-yield Bluesky capped (%d), TED gets its quota of 4 (%d)" % (nb, nt))
ok(sum(1 for x in ch + rs if x["platform"] == "ted") <= 4, "TED quota holds across round + pivot reserve")

# reader + research-only ingestion
rd, it = KD._reader({"platform": "ted", "q": "website", "lang": "en"}, None)
got = {}
orig = KD.read_ted
KD.read_ted = lambda now=None, post=None, q="": got.setdefault("q", q) or []
rd()
KD.read_ted = orig
ok(got.get("q") == "website", "TED adapter reader passes the plan's keywords")
body = {}
out = KD.read_ted(NOW, post=lambda u, b: body.update(b) or {"notices": [
    {"publication-number": "123-2026", "notice-title": {"eng": "Website redesign"}, "buyer-name": {"fra": ["Ville X"]},
     "buyer-country": ["FRA"], "publication-date": "2026-12-25+01:00", "deadline-receipt-tender-date-lot": []}]}, q="website")
ok('(FT~(website))' in body["query"] and "classification-cpv" not in body["query"] and out[0]["q"] == "website",
   "TED full-text query built safely; the lead remembers its search")
x = dict(out[0])
ok(SR.ingest_gate(x, R) == "" and x["research_only"] and x["contact"] is None, "a TED find is research only: no door")
ok(not KD._door_ok(dict(x, qualified=True, channel="email", contact="a@b.test")), "research only never feeds outreach")

# one allocation picture incl. intake lanes
rows = AD.report(C, {"bluesky": {"attempts": 5, "fresh": 1, "genuine": 0}},
                 {"by_source": {"supplier_registry": {"qualified": 2, "contactable": 2}}})
ok(rows["supplier_registry"]["kind"] == "intake" and rows["supplier_registry"]["yield"]["contactable"] == 2
   and rows["bluesky"]["yield"]["attempts"] == 5, "report: query, fixed and intake lanes with their yield")
ln = AD.report_line(rows)
ok(ln.startswith("ADAPTERS ") and "ted query on read-only" in ln and "radar intake" in ln, "report line")

print("\n%d checks, %d failed" % (N[0], len(fails)))
print("ALL OK %d" % N[0] if not fails else "")
sys.exit(1 if fails else 0)
