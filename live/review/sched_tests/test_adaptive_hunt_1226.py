# 12-26 adaptive multi-sector demand hunt: categories, in-round pivot, parallel reading, yield per cell, coverage report.
# Synthetic data only, temp stores, every module's LOG pointed at a temp file (never a live log).
import os
import random
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
# 12-26 b: the real Bluesky record is research only (its own rules call automated replies spam; checked in
# sched_tests/test_source_registry_1226.py). This pipeline test exercises an approved reply lane, so its Bluesky is SYNTHETIC:
_SRm = __import__("kino_source_registry")
_SRm.SEED["bluesky"] = dict(_SRm.SEED["bluesky"], status="live", permissions=_SRm._p(**{k: "yes" for k in _SRm.PERMS}),
                            reason="SYNTHETIC test lane - not the platform's terms")
import kino_demand as KD          # noqa: E402
import kino_hunt_mix as HM        # noqa: E402
import kino_comreport as CR       # noqa: E402
import kino_spend_guard as SG     # noqa: E402

TMP = tempfile.mkdtemp(prefix="adaptive_hunt_")
for _m in (KD, HM, CR, SG):
    if hasattr(_m, "LOG"):
        _m.LOG = os.path.join(TMP, _m.__name__ + ".log")
KD.MATCH_STORE = os.path.join(TMP, "match.json")
KD.SPEND_STORE = os.path.join(TMP, "spend.json")
LIVE_LOG = os.path.join(os.path.dirname(KD.__file__), "kino_demand.log")
_live0 = os.path.getsize(LIVE_LOG) if os.path.exists(LIVE_LOG) else -1

N, fails = [0], []


def ok(c, m):
    N[0] += 1
    print(("ok   " if c else "FAIL ") + m)
    c or fails.append(m)


NOW = 1798300000.0
CATS = ["web design", "plumbing", "tutoring", "social media"]


def plan(cats=CATS, per=20, extra=()):
    out = []
    for c in cats:
        for i in range(per):
            out.append({"platform": "bluesky", "lang": "en", "q": "%s q%d" % (c, i), "cat": c, "sub": c + " sub",
                        "market": "GB", "reach": "local" if c == "plumbing" else "remote"})
    return out + list(extra)


U = [0]


def mkpost(cat, mins=10, text=None, **kw):
    U[0] += 1
    p = {"src": "demand_bsky", "where": "bluesky", "who": "@u%d.example" % U[0], "name": "",
         "text": text or "Need someone for %s, will pay" % cat, "url": "at://did:plc:syn%d/app.bsky.feed.post/%d" % (U[0], U[0]),
         "posted": NOW - mins * 60, "replies": 0, "q": "x", "channel": "bsky_reply", "lang": "en"}
    p.update(kw)
    return p


SEEN_Q = []


def install(per_cat, slow=(), delay=0.0):
    """fake readers: per_cat(cat) -> posts for one search; slow = categories whose reader sleeps `delay` seconds"""
    def rb(q, tok, lang=""):
        cat = q.rsplit(" q", 1)[0]
        SEEN_Q.append(cat)
        if cat in slow:
            time.sleep(delay)
        return per_cat(cat)
    KD.read_bsky = rb
    KD.read_masto = lambda host, tag: []
    KD.read_n8n = lambda: []
    KD._bsky_tok = lambda: "synthetic-token"


def brain(system, user, model):
    if "genuine_buyer" in system:
        return [{"i": k, "genuine_buyer": True, "still_open": True, "contact_ok": True, "open_to_paid": True, "why": "syn"}
                for k in range(1, user.count("ITEM ") + 1)]
    n = user.count("POST ")
    if model == "haiku":
        return [{"i": k, "level": "pay", "seller": False} for k in range(1, n + 1)]
    out = []
    for k in range(1, n + 1):
        blk = user.split("POST %d" % k)[1].split("\n\nPOST ")[0]
        cat = next((c for c in CATS if c in blk), "")
        out.append({"i": k, "intent": "hire", "asks": True, "can_pay": "yes", "buyer": "person", "unresolved": True,
                    "service": "site_fix", "budget_stated": 0, "minutes": 60, "owner_needed": "", "why": "syn",
                    "lang": "en", "country": "GB", "currency": "GBP", "category": cat.title() + "  ", "subcategory": "x"})
    return out


GOT = []


def to_income(p, v, now):
    GOT.append(p["url"])
    return "demand:syn%d" % len(GOT), "lead_act", 1.0


def ctx(p):
    return {"name": "x", "bio": "", "recent": [], "replies": []}


def run(store, plan_items, now=NOW, b=brain):
    KD.plan_queries = lambda now=None, brain=None, store=None, force=False, providers=None: plan_items
    return KD.hunt(now=now, brain=b, store=store, to_income=to_income, context=ctx)


# 1 category A (plumbing) gives zero -> the same round pivots its remaining budget elsewhere
S1 = os.path.join(TMP, "d1.json")
SEEN_Q.clear()
install(lambda c: [] if c == "plumbing" else [mkpost(c)])
R = run(S1, plan())
ok(R.get("pivot", 0) > 0 and "plumbing" in (R.get("coverage") or {}).get("pivot_from", []),
   "zero category -> same-round pivot (%s searches, from %s)" % (R.get("pivot"), (R.get("coverage") or {}).get("pivot_from")))
w1 = int(round(48 * HM.WAVE1_SHARE))
ok("plumbing" not in SEEN_Q[w1:], "the pivot wave never returns to the dead category")
ok(R["searches"] <= KD.SEARCH_MAX + 1, "search cap kept (%d <= %d + n8n)" % (R["searches"], KD.SEARCH_MAX))
# 2 several categories covered in one round
cv = R["coverage"]
ok(len([c for c in cv["cats"] if c != "?"]) >= 4, "several categories in one round: %s" % cv["cats"])
ok(max(SEEN_Q.count(c) for c in CATS) <= int(48 * HM.CAT_SHARE_MAX) + (48 - w1), "no category takes the whole round")
d1 = KD._j(S1)
leads = list(d1["leads"].values())
ok(leads and all(r.get("category") and r.get("market") == "GB" and r.get("source") == "bluesky" and r.get("service_reach") in ("local", "remote")
                 and r.get("lang") == "en" for r in leads), "every lead carries category / market / source / service_reach / language")
ok(all(r["category"] == HM.norm(r["category"]) and r["category"] in CATS for r in leads),
   "the qualifier's own label is kept (normalised shape only)")
cs = d1.get("cstats") or {}
pl = [v for k, v in cs.items() if k.startswith("plumbing|")]
ok(pl and sum(v["skips"].get("zero_hits", 0) for v in pl) > 0 and sum(v.get("qualified", 0) for v in pl) == 0,
   "zero_hits counted for the dead cell (a tested-coverage zero)")
ok(any(v.get("qualified", 0) > 0 and v.get("contactable", 0) > 0 for v in cs.values()), "qualified + contactable counted per cell")

# 3 a slow source does not block the others
S3 = os.path.join(TMP, "d3.json")
HM.ROUND_READ_S, _old = 1.0, HM.ROUND_READ_S
install(lambda c: [mkpost(c)], slow=("tutoring",), delay=3.0)
t0 = time.time()
R3 = run(S3, plan(), now=NOW + 10)
dt = time.time() - t0
HM.ROUND_READ_S = _old
ok(R3["coverage"]["skips"].get("time_cap", 0) > 0, "slow reader abandoned as time_cap (%s)" % R3["coverage"]["skips"])
ok(dt < 8.0, "round not blocked by the slow source (%.1f s)" % dt)
ok(any(r.get("category") == "web design" for r in KD._j(S3)["leads"].values()), "the fast categories were still read and judged")

# 4 fairness under heavy social volume: one category floods, the reading allowance is still shared
S4 = os.path.join(TMP, "d4.json")
install(lambda c: [mkpost(c, mins=200) for _ in range(30)] if c == "social media" else [mkpost(c, mins=200)])
R4 = run(S4, plan(), now=NOW + 20)
L4 = [r for r in KD._j(S4)["leads"].values() if r.get("found") == NOW + 20]
soc = sum(1 for r in L4 if r.get("plan_cat") == "social media")
cap = max(HM.CAT_READ_MIN, -(-KD.READ_MAX * HM.CAT_READ_SHARE // 1))
ok(R4["new"] <= KD.READ_MAX, "reading cap kept (%d <= %d)" % (R4["new"], KD.READ_MAX))
ok(soc <= cap and len(set(r.get("plan_cat") for r in L4)) >= 3,
   "a flooding category is held to its share (%d <= %d) and others are read" % (soc, cap))
ok(R4.get("read_held", 0) > 0, "posts held by the category cap are counted (read_cap)")

# 5 HOT bypass: hot posts are never held back by the category reading cap
hot = [dict(mkpost("social media"), q_cat="social media", fresh="hot") for _ in range(12)]
warm = [dict(mkpost("tutoring"), q_cat="tutoring", fresh="warm") for _ in range(4)]
rd, held = HM.cap_read(hot + warm, 24)
ok(sum(1 for p in rd if p["fresh"] == "hot") == 12 and len(rd) == 16, "HOT posts bypass the category cap")

# 6 caps and mandates kept: provider searches come first and their leads stay for the provider
mand = [{"platform": "bluesky", "lang": "en", "q": "plumbing q-for%d" % i, "cat": "plumbing", "for": "provider:syn1", "market": "GB"}
        for i in range(30)]
pk = KD.pick_queries(plan() + mand, {}, NOW, n=48, rnd=random.Random(3))
nf = sum(1 for x in pk if x.get("for"))
ok(len(pk) == 48 and pk[0].get("for") and nf == int(round(48 * KD.PROVIDER_SHARE)),
   "provider mandates first and at their share, never cut by the category cap (%d)" % nf)
S6 = os.path.join(TMP, "d6.json")
install(lambda c: [mkpost(c)])
R6 = run(S6, plan() + mand, now=NOW + 30)
L6 = KD._j(S6)["leads"].values()
ok(any(r.get("search_for") == "provider:syn1" for r in L6), "the provider a search hunted for travels on its leads")
# HOT requests first: every HOT post is read, even past the category reading cap and the flood of older posts
S6b = os.path.join(TMP, "d6b.json")
HOTN = [0]
def _p6(c):
    if c == "tutoring":
        HOTN[0] += 1
        return [mkpost(c, mins=5)]
    return [mkpost(c, mins=200) for _ in range(10)]
install(_p6)
R6b = run(S6b, plan(), now=NOW)
L6b = KD._j(S6b)["leads"].values()
nh = sum(1 for r in L6b if r.get("fresh") == "hot")
ok(HOTN[0] > 9 and nh == HOTN[0], "HOT requests all read first (%d of %d, category cap 9)" % (nh, HOTN[0]))

# 7 no duplicate leads: the same post from several searches = one lead; next round it is not judged again
S7 = os.path.join(TMP, "d7.json")
same = mkpost("web design")
install(lambda c: [dict(same)])
GOT.clear()
R7 = run(S7, plan(), now=NOW + 40)
ok(len(KD._j(S7)["leads"]) == 1 and len(GOT) == 1, "one post seen by many searches -> one lead, one agenda item")
R7b = run(S7, plan(), now=NOW + 1000)
ok(len(GOT) == 1 and R7b["coverage"]["skips"].get("seen", 0) > 0, "next round: already seen, not judged again")

# 8 yield changes selection (and the exploration floor keeps an untried category in)
P8 = plan(cats=["a", "b", "c", "d", "e", "f"], per=10)
for x in P8:
    x.pop("market", None)
base = {"cstats": {HM.cell(c, "bluesky", "?"): {"attempts": 30, "fresh": 2} for c in "abcdef"}}
hi = {"cstats": dict(base["cstats"], **{HM.cell("c", "bluesky", "?"): {"attempts": 30, "fresh": 9, "qualified": 6, "contactable": 6}})}
firsts_hi = [KD.pick_queries(P8, hi, NOW, n=12, rnd=random.Random(s))[0]["cat"] for s in range(8)]
firsts_lo = [KD.pick_queries(P8, base, NOW, n=12, rnd=random.Random(s))[0]["cat"] for s in range(8)]
ok(firsts_hi.count("c") == 8 and firsts_lo.count("c") < 8, "a category that yielded qualified leads ranks first (%s vs %s)"
   % (firsts_hi.count("c"), firsts_lo.count("c")))
pk8 = KD.pick_queries(P8, hi, NOW, n=12, rnd=random.Random(1))
ok(sum(1 for x in pk8 if x["cat"] == "c") <= 3, "... but never above its share of the round")
un = {"cstats": {k: v for k, v in hi["cstats"].items() if not k.startswith("f|")}}
pk8b = KD.pick_queries(P8, dict(un, cstats=dict(un["cstats"], **{HM.cell(c, "bluesky", "?"): {"attempts": 30, "fresh": 9, "qualified": 6}
                                                                 for c in "abcde"})), NOW, n=12, rnd=random.Random(1))
ok(any(x["cat"] == "f" for x in pk8b), "exploration floor: an untried category still gets searched")

# 9 budget cap vs model failure are told apart
S9 = os.path.join(TMP, "d9.json")
install(lambda c: [mkpost(c)])
_hr = SG.headroom
SG.headroom = lambda key, *a, **k: 0.0
R9 = run(S9, plan(), now=NOW + 50, b=lambda s, u, m: None)
SG.headroom = lambda key, *a, **k: 1.0
R9b = run(os.path.join(TMP, "d9b.json"), plan(), now=NOW + 60, b=lambda s, u, m: None)
SG.headroom = _hr
ok(R9["coverage"]["skips"].get("budget_cap", 0) > 0 and R9b["coverage"]["skips"].get("model_fail", 0) > 0,
   "no model answer: budget_cap when the hunt's ceiling is spent, else model_fail")

# 10 blocked sources never read
S10 = os.path.join(TMP, "d10.json")
install(lambda c: [mkpost(c, url="https://www.leboncoin.fr/ad/%d" % random.randint(1, 10 ** 9))] if c == "plumbing" else [mkpost(c)])
R10 = run(S10, plan(), now=NOW + 70)
ok(R10["coverage"]["skips"].get("blocked", 0) > 0 and not any("leboncoin" in u for u in KD._j(S10)["leads"]),
   "Leboncoin posts are skipped (blocked) and never stored")

# 11 legacy readers (stream / radar / tests): one parallel wave, no pivot, old counts
S11 = os.path.join(TMP, "d11.json")
R11 = KD.hunt(now=NOW, readers=[lambda: [mkpost("x")]], brain=brain, store=S11, to_income=to_income, context=ctx)
ok(R11["searches"] == 1 and not R11.get("pivot") and R11["new"] == 1, "given readers: one wave, no pivot")

# 12 the plan keeps open labels; the registry is honest
C = KD._clean_plan([{"platform": "bluesky", "lang": "fr", "q": "x", "cat": "  Garden  Care ", "sub": "Hedges", "market": "fr"},
                    {"platform": "bluesky", "lang": "fr", "q": "y", "market": "France"}])
ok(C[0]["cat"] == "garden care" and C[0]["sub"] == "hedges" and C[0]["market"] == "FR" and "market" not in C[1] and "cat" not in C[1],
   "plan cleaning keeps cat/sub/market (shape only)")
ok("cat" in KD.PLAN_SYS and "category" in KD.QUAL_SYS, "planner and qualifier are asked for the category")
ok(HM.SOURCES["leboncoin"]["blocked"] and HM.SOURCES["allovoisins"]["blocked"]
   and not any(v["wired"] for k, v in HM.SOURCES.items() if v.get("blocked")), "blocked sources are never wired")

# 13 report section
rep = CR.category_coverage(KD._j(S1).get("cstats"), KD._j(S1).get("leads"), {}, {}, NOW + 100)
ok("plumbing" in rep["categories"] and "tested coverage" in rep["categories"]["plumbing"]["result"]
   and rep["categories"]["web design"]["qualified"] > 0 and rep["sources_registry"].get("reddit_forhire", {}).get("wired") is False,
   "category_coverage: per category results, zero said as tested coverage, registry listed")
ok(HM.coverage_line(R).startswith("COVERAGE "), "one COVERAGE line per round")

# ---- 12-26 b owner-locked open-market flow: categories never gate, learned from evidence, zero-stage diagnosis
# 14 a genuinely unfamiliar request, found by an unlabelled search (no seed category), survives and qualifies
S14 = os.path.join(TMP, "d14.json")
def brain_odd(system, user, model):
    out = brain(system, user, model)
    if model == "sonnet" and isinstance(out, list):
        for v in out:
            v["category"], v["subcategory"] = "Falconry Training", "hawk handling"
    return out
R14 = KD.hunt(now=NOW, readers=[(lambda: [mkpost("odd", text="Need someone to train my young hawk, will pay")],
                                 {"platform": "bluesky", "lang": "en", "q": "q"})], brain=brain_odd, store=S14,
              to_income=to_income, context=ctx)
L14 = list(KD._j(S14)["leads"].values())
ok(L14 and L14[0]["category"] == "falconry training" and L14[0]["plan_cat"] == "?" and L14[0]["qualified"],
   "an unfamiliar request with no seed category is judged like any other and qualifies")
# 15 a novel category is added from market evidence and reaches the next plan
V = KD._j(S14).get("catvocab") or {}
ok("falconry training" in V and V["falconry training"]["origin"] == "evidence" and "falconry training" in (R14.get("new_cats") or []),
   "a new category is created from the request itself (origin=evidence)")
ok("falconry training" in KD.market_lines(KD._j(S14)) and "keep exploring" in KD.market_lines(KD._j(S14)),
   "the planner sees the learned category and is told to keep exploring")
# 16 zero result: a failing source is diagnosed as source failure (not 'no demand') and independent searches proceed
S16 = os.path.join(TMP, "d16.json")
install(lambda c: [mkpost(c)])
def _bad(host, tag):
    raise RuntimeError("synthetic 503")
KD.read_masto = _bad
P16 = [{"platform": "mastodon", "lang": "en", "q": "gardening%d" % i, "host": "mastodon.social", "cat": "gardening", "market": "GB"}
       for i in range(30)] + plan(cats=["gardening"], per=30)
SEEN_Q.clear()
R16 = run(S16, P16, now=NOW + 80)
cells16 = R16["coverage"]["cells"]
mc = [v for k, v in cells16.items() if k.startswith("gardening|mastodon")]
ok(mc and mc[0]["diag"][1] == "source_failure", "failing source diagnosed as source_failure (%s)" % str(mc and mc[0]["diag"]))
ok(R16["searches"] <= KD.SEARCH_MAX + 1 and SEEN_Q.count("gardening") > 0, "bounded independent searches (bluesky) still ran")
w1n = int(round(48 * HM.WAVE1_SHARE))
ok(R16["errors"] <= w1n, "the pivot wave does not retry the failing source (%d errors)" % R16["errors"])
ok(HM.diagnose({"attempts": 5, "hits": 0}) == ("raw", "query_mismatch")
   and HM.diagnose({"attempts": 5, "hits": 9, "fresh": 0}) == ("fresh", "stale_low_demand")
   and HM.diagnose({"attempts": 1, "hits": 0}) == ("raw", "inadequate_coverage")
   and HM.diagnose({"attempts": 4, "hits": 0, "skips": {"blocked": 3}}) == ("raw", "blocked_access")
   and HM.diagnose({"attempts": 5, "hits": 4, "fresh": 3, "skips": {"model_fail": 3}}) == ("genuine", "classifier_uncertainty")
   and HM.diagnose({"attempts": 5, "hits": 4, "fresh": 3, "genuine": 2}) == ("qualified", "not_qualified")
   and HM.diagnose({"attempts": 5, "hits": 4, "fresh": 3, "genuine": 2, "qualified": 1}) == ("contactable", "no_contact")
   and HM.diagnose({"attempts": 5, "hits": 4, "fresh": 3, "genuine": 2, "qualified": 1, "contactable": 1}) == ("", ""),
   "zero stages recorded separately: raw / fresh / genuine / qualified / contactable, with their causes")
rep16 = CR.category_coverage(KD._j(S16).get("cstats"), {}, {}, {}, NOW + 100)
ok("cause" in rep16["categories"]["gardening"], "report gives each category its zero stage and cause")

_live1 = os.path.getsize(LIVE_LOG) if os.path.exists(LIVE_LOG) else -1
ok(_live0 == _live1 or _live1 > _live0 and "syn" not in open(LIVE_LOG, encoding="utf-8").read()[_live0:],
   "the live demand log got nothing from this test")
print("ALL OK %d" % N[0] if not fails else "%d FAILED of %d" % (len(fails), N[0]))
sys.exit(1 if fails else 0)
