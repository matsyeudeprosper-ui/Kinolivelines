# 12-26 e (owner: measure business, not volume): the report leads with the business ladder; a genuine request outside
# the known kinds of work becomes a new category with its OWN searches (partial replan) and a provider scout; first
# contact within 5 minutes measured p50 / p95. Synthetic data only (own temp stores and logs, no network, no live store).
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_source_registry as SR  # noqa: E402

TMP = tempfile.mkdtemp(prefix="bizladder_")
SR.STORE, SR.LOG = os.path.join(TMP, "sr.json"), os.path.join(TMP, "sr.log")
import kino_adapters as AD         # noqa: E402
import kino_demand as KD           # noqa: E402
import kino_hunt_mix as HM         # noqa: E402
import kino_gapscout as GS         # noqa: E402
import kino_comreport as KR        # noqa: E402
KD.LOG, HM.LOG, GS.LOG = os.path.join(TMP, "kd.log"), os.path.join(TMP, "hm.log"), os.path.join(TMP, "gs.log")
STORE = os.path.join(TMP, "kino_demand.json")
GSTORE = os.path.join(TMP, "gapscout.json")

fails = []


def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    c or fails.append(m)


NOW = 1798300000.0
C = AD.catalog(SR.load(), have={"bsky_token"})
QIDS = AD.query_ids(C)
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


# 1. learning: a GENUINE request of an unknown kind -> new category (evidence) + pending for its own searches;
#    a reject of another unknown kind never makes one
d = {"plan": {"q": []}, "cstats": {}, "catvocab": {"logo design": {"first": NOW - 9e4, "origin": "plan", "requests": 3,
                                                                   "qualified": 1, "queries": [], "sources": {},
                                                                   "markets": {}, "langs": {}, "subs": {}}}}
recs = {"u1": {"klass": "confirmed_warm", "category": "boat varnishing", "plan_cat": "logo design", "where": "bluesky",
               "market": "FR", "lang": "fr", "subcategory": "hull", "service": "repaint a sailing boat hull"},
        "u2": {"klass": "not_buyer", "category": "crypto pump", "plan_cat": "logo design", "where": "bluesky"},
        "u3": {"klass": "confirmed_hot", "category": "logo design", "plan_cat": "logo design", "where": "bluesky"}}
KD._cstats_add(d, {}, recs, NOW)
ok(d.get("_new_cats") == ["boat varnishing"], "genuine unknown kind -> one new category: %s" % d.get("_new_cats"))
ok(d["catvocab"]["boat varnishing"]["origin"] == "evidence", "new category origin = evidence (not the plan's own)")
ok(list(d.get("pending_cats") or {}) == ["boat varnishing"] and d["pending_cats"]["boat varnishing"]["market"] == "FR",
   "new category waits for its own searches (pending_cats, with market)")
KD._cstats_add(d, {}, {"t1": {"klass": "confirmed_warm", "category": "road works", "plan_cat": "logo design", "where": "ted",
                              "market": "RO"}}, NOW)
ok("road works" in d["catvocab"] and "road works" not in d["pending_cats"],
   "a public-tender notice teaches the vocabulary but pulls no searches / scout")
ok("crypto pump" not in d["catvocab"] and "crypto pump" not in (d.get("pending_cats") or {}), "a reject never makes a category")

# 2. its own searches: partial replan, nothing replaced, cat carried, pending spent, event logged
base_q = KD._clean_plan([{"platform": a, "lang": "en", "q": "helpwanted" if a == "mastodon" else "need help %s" % a,
                          "host": "mastodon.social"} for a in QIDS], C)
ok(sorted(set(x["platform"] for x in base_q)) == sorted(QIDS), "fixture: a valid search for every adapter (no adapter event)")
store_d = {"plan": {"t": NOW - 600, "q": base_q, "by": "model", "sig": AD.signature(C)}, "qstats": {}, "markets": {},
           "cstats": {}, "catvocab": d["catvocab"], "pending_cats": d["pending_cats"]}
write(store_d)
before = len(KD._clean_plan(base_q, C))
ans = [{"platform": "bluesky", "lang": "fr", "q": "vernir coque bateau", "cat": "boat varnishing", "market": "FR"},
       {"platform": "bluesky", "lang": "en", "q": "boat hull varnish help", "cat": "boat varnish"},
       {"platform": "bluesky", "lang": "de", "q": "Bootslack erneuern", "market": "DE"},
       {"platform": "nowhere", "lang": "en", "q": "x"}]
plan = KD.plan_queries(NOW, brain_for(ans), STORE, providers="")
R = read()
ok(len(calls) == 1 and "GENUINE request just showed" in calls[0] and "boat varnishing" in calls[0],
   "one model call, about the new category")
own = [x for x in plan if x.get("cat") == "boat varnishing"]
ok(len(own) == 3, "3 own searches added, every one labelled with the category: %d" % len(own))
ok(len(plan) == before + 3, "every other search kept (nothing replaced): %d -> %d" % (before, len(plan)))
ok(not R.get("pending_cats") and (R["plan"]["events"].get("new_category|boat varnishing") or {}).get("searches") == 3,
   "pending spent; event new_category|boat varnishing recorded with 3 searches")
ok(R["plan"]["t"] == NOW - 600 and R["plan"]["partial_t"] == NOW, "full-rewrite clock unchanged; hourly limit armed")
log = open(KD.LOG, encoding="utf-8").read()
ok("REPLAN new category (boat varnishing): 3 own searches added" in log, "logged")

# 3. rate limit: a second new category within the hour waits; then a bad answer spends the trigger
R["pending_cats"] = {"piano tuning": {"t": NOW + 60, "source": "bluesky", "market": "DE"}}
write(R)
calls.clear()
KD.plan_queries(NOW + 600, brain_for(ans), STORE, providers="")
ok(not calls and "piano tuning" in read()["pending_cats"], "within the hour: no call, the category still waits")
KD.plan_queries(NOW + 3700, brain_for("garbage"), STORE, providers="")
R = read()
ok(len(calls) == 1 and not R.get("pending_cats") and len(R["plan"]["q"]) == len(plan),
   "bad answer: trigger spent, plan unchanged")

# 4. the round logs NEW CATEGORY; a test store never queues the real scout
open(KD.LOG, "w").close()
KD._learned_after({"learned_cats": ["boat varnishing"]}, NOW, STORE)
ok("NEW CATEGORY 'boat varnishing'" in open(KD.LOG, encoding="utf-8").read(), "round logs NEW CATEGORY")

# 5. provider scout from ONE request (no GAP_MIN wait), candidates only, own fakes
k = GS.learned("boat varnishing", "FR", "fr", "repaint a sailing boat hull", NOW, path=GSTORE)
ok(k == "boat varnishing|FR", "learned -> scout key %s" % k)
added = []
asks = []


def g_ask(s, u, m):
    asks.append(s)
    if s == GS.GAP_Q_SYS:
        return {"query": "entreprise vernissage coque bateau"}
    return {"picks": [{"name": "Chantier Test", "website": "https://example.test/chantier", "why": "does hulls"}]}


done = GS.round_(NOW + 60, path=GSTORE, match={"profiles": {}, "matches": {}}, ask=g_ask,
                 search=lambda q, n: [{"title": "Chantier Test", "url": "https://example.test/chantier", "snippet": "x"}],
                 add=lambda rec, by=None, now=None: added.append(rec) or True)
G = GS.load(GSTORE)["gaps"]
ok(done == [k] and added and added[0]["lead_id"] == "gap:" + k, "scouted from one request; candidate tagged gap:<key>")
ok(G[k].get("origin") == "learned" and G[k]["scouts"][0]["new"] == 1, "gap state says origin learned, 1 candidate")
done2 = GS.round_(NOW + 120, path=GSTORE, match={"profiles": {}, "matches": {}}, ask=g_ask,
                  search=lambda q, n: [], add=lambda rec, by=None, now=None: True)
ok(done2 == [], "not scouted again at once (RESCOUT rule)")

# 6. report: category learning block
dd = read()
dd["catvocab"]["boat varnishing"]["first"] = NOW
CL = KR.category_learning(dd, NOW + 200, gap=G)
row = next((r for r in CL["cases"] if r["category"] == "boat varnishing"), {})
tr = next((r for r in CL["cases"] if r["category"] == "road works"), {})
ok(CL["new_categories"] == 2 and CL["acted_on"] == 1 and row.get("acted_on") and tr.get("acted_on") is False
   and tr.get("why_not"), "report: 2 new categories, 1 acted on, the tender one says why not (plan's own left out)")
ok(row.get("searches_in_plan") == 3 and row.get("searches_added") and row.get("provider_scout") == {k: "scouted"},
   "report: its own searches + scout state shown: %s" % row)

# 7. first contact within 5 minutes: contactable = a door offered; p50 / p95 found->draft and found->send
T = NOW - 3600
match = {"profiles": {
    "a": {"id": "a", "side": "demand", "found": T}, "b": {"id": "b", "side": "demand", "found": T},
    "c": {"id": "c", "side": "demand", "found": T}, "n": {"id": "n", "side": "demand", "found": T},
    "s": {"id": "s", "side": "supply", "found": T}, "old": {"id": "old", "side": "demand", "found": NOW - 30 * 86400}},
    "matches": {"m1": {"demand": "a", "offered": T + 60, "sent": T + 120},
                "m2": {"demand": "b", "offered": T + 200}, "m2b": {"demand": "b", "offered": T + 250, "sent": T + 1000},
                "m3": {"demand": "c", "offered": T + 900},
                "m4": {"demand": "n"}, "m5": {"demand": "old", "offered": NOW - 30 * 86400 + 5}}}
F = KR.first_contact(match, NOW)
ok(F["contactable_found"] == 3, "3 contactable requests (no door / old / supply out): %s" % F["contactable_found"])
fd, fs = F["found_to_first_draft"], F["found_to_first_send"]
ok((fd["p50_s"], fd["p95_s"], fd["within_target"]) == (200.0, 900.0, 2), "draft p50 200 / p95 900 / 2 within 5 min: %s" % fd)
ok((fs["n"], fs["p50_s"], fs["p95_s"], fs["within_target"], fs["not_sent_yet"]) == (2, 120.0, 1000.0, 1, 1),
   "send n 2, p50 120 / p95 1000, 1 within 5 min, 1 not sent yet: %s" % fs)
E = KR.first_contact({"profiles": {}, "matches": {}}, NOW)
ok(E["contactable_found"] == 0 and E["found_to_first_send"]["p50_s"] is None, "no case: n=0, None (unproven, not met)")

# 8. business ladder first, volume at the bottom; synthetic suppliers / people / catalog
sup = {"s1": {"status": "consented", "consent": {"at": NOW - 100}}, "s2": {"status": "consented", "consent": {"at": NOW - 30 * 86400}},
       "s3": {"status": "candidate"}}
people = {"replied": 2, "in_conversation": 1, "quoted": 1, "agreed": 0, "served": 0, "verified_bookings": 0,
          "paid_orders": 0, "money_received": {}}
B = KR.build(NOW, match=match, leads={}, opps={}, book={}, lines=[], whop=({}, {}, 0, set()),
             promo={"services": {}, "paid": []}, people=people, search={"by_geography": {"FR": 400}}, ops={},
             cstats={}, acq={}, conv={}, demand=dd, cat=C, sup=sup, gap=G)
keys = list(B)
ok(keys[2:5] == ["business", "first_contact", "category_learning"], "report leads with the business ladder: %s" % keys[:6])
ok(keys.index("search") > keys.index("hot_latency") and keys.index("radar") > keys.index("people"),
   "searches / radar volume moved below the business blocks")
bz = B["business"]
ok(list(bz) == ["actionable_sources", "providers_agreed", "customer_conversations", "quotes_negotiations",
                "missions_done", "verified_payments"], "ladder order exact")
ok(bz["providers_agreed"] == {"total": 2, "new_in_window": 1}, "providers agreed: consented only, 1 new: %s" % bz["providers_agreed"])
ok(bz["customer_conversations"]["in_conversation"] == 1 and bz["quotes_negotiations"]["quoted"] == 1,
   "conversations + quotes from the funnel")
ok(set(bz["actionable_sources"]["read_only"]) >= {"ted"} and "ted" not in bz["actionable_sources"]["public"],
   "TED is read-only, never an actionable contact source")
ok(B["first_contact"]["contactable_found"] == 3 and B["category_learning"]["acted_on"] == 1, "both new blocks in build")
B0 = KR.build(NOW, match={"profiles": {}, "matches": {}}, leads={}, opps={}, book={}, lines=[], whop=({}, {}, 0, set()),
              promo={"services": {}, "paid": []}, people={}, search={}, ops={}, cstats={}, acq={}, conv={})
ok(B0["category_learning"]["new_categories"] == 0 and B0["business"]["providers_agreed"]["total"] == 0,
   "a caller passing its own book never gets a live store in the new blocks")

print("\n%d failed" % len(fails))
sys.exit(1 if fails else 0)
