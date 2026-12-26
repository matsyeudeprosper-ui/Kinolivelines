# 12-26 global acquisition phase 3: cross-source dedupe with provenance, counterexample book + audit, coverage-gap provider
# scout, local-hour dimension, report sections. Synthetic data only, temp stores, every LOG pointed at a temp file.
import json
import os
import random
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_demand as KD          # noqa: E402
import kino_hunt_mix as HM        # noqa: E402
import kino_comreport as CR       # noqa: E402
import kino_dedupe as DD          # noqa: E402
import kino_counterex as CX       # noqa: E402
import kino_gapscout as GS        # noqa: E402
import kino_spend_guard as SG     # noqa: E402
import kino_source_registry as SR  # noqa: E402

TMP = tempfile.mkdtemp(prefix="acq_p3_")
SR.STORE = os.path.join(TMP, "sr.json")              # the seed registry only - never the live store
for _m in (KD, HM, CR, DD, CX, GS, SG, SR):
    if hasattr(_m, "LOG"):
        _m.LOG = os.path.join(TMP, _m.__name__ + ".log")
for _m in (DD, CX, GS):
    _m.STORE = os.path.join(TMP, "NEVER_" + _m.__name__ + ".json")     # a default-path write would show here
KD.MATCH_STORE = os.path.join(TMP, "match.json")
KD.SPEND_STORE = os.path.join(TMP, "spend.json")
ROB = os.path.dirname(KD.__file__)
LIVE = {n: (os.path.getmtime(os.path.join(ROB, n)) if os.path.exists(os.path.join(ROB, n)) else None)
        for n in ("kino_dedupe.json", "kino_counterex.json", "kino_gapscout.json", "kino_demand.log", "kino_match.log")}

N, fails = [0], []


def ok(c, m):
    N[0] += 1
    print(("ok   " if c else "FAIL ") + m)
    c or fails.append(m)


# 12-26 (stale-test fix): the 12-26 platform-rule re-read made Bluesky and Mastodon research_only in the seed register, so
# this file's synthetic posts could no longer become contacts and 3 checks failed. The rule itself is checked first, on the
# real seed; then THIS PROCESS's copy of the seed marks the two synthetic sources contactable so the dedupe / counting
# mechanics below are tested on their own. In memory only - no file, the live register is never touched.
ok(DD._restricted({"src": "demand_bsky", "where": "bluesky", "url": "at://did:plc:syn0/app.bsky.feed.post/r0"}) is True,
   "seed register 12-26: a Bluesky copy is restricted (research only, never a contact route)")
for _sid in ("bluesky", "mastodon"):
    SR.SEED[_sid] = dict(SR.SEED[_sid], status="pilot", permissions=dict(SR.SEED["radar"]["permissions"]),
                         note="SYNTHETIC TEST FIXTURE")


NOW = 1798300000.0
LONG = "Looking for someone to redesign the website of my small bakery in Leeds, will pay a fair price, budget around 300"
CALLS = []


def brain(system, user, model, verdict=None):
    CALLS.append((model, user.count("POST ")))
    if "genuine_buyer" in system:
        return [{"i": k, "genuine_buyer": True, "still_open": True, "contact_ok": True, "open_to_paid": True, "why": "syn"}
                for k in range(1, user.count("ITEM ") + 1)]
    n = user.count("POST ")
    if model == "haiku":
        return [{"i": k, "level": "pay", "seller": False} for k in range(1, n + 1)]
    return [{"i": k, "intent": "hire", "asks": True, "can_pay": "yes", "buyer": "person", "unresolved": True,
             "service": "site_fix", "budget_stated": 0, "minutes": 60, "owner_needed": "", "why": "syn", "lang": "en",
             "country": "GB", "currency": "GBP", "category": "web design", "subcategory": "redesign"} for k in range(1, n + 1)]


GOT = []


def to_income(p, v, now):
    GOT.append(p["url"])
    return "demand:syn%d" % len(GOT), "lead_act", 1.0


def ctx(p):
    return {"name": "x", "bio": "", "recent": [], "replies": []}


def post(i, where="bluesky", text=LONG, mins=10, **kw):
    p = {"src": "demand_bsky" if where == "bluesky" else "demand_fedi", "where": where, "who": "@syn%d.example" % i,
         "name": "", "text": text, "posted": NOW - mins * 60, "replies": 0, "q": "x",
         "channel": "bsky_reply" if where == "bluesky" else "fedi_reply", "lang": "en",
         "url": "at://did:plc:syn%d/app.bsky.feed.post/r%d" % (i, i) if where == "bluesky" else "https://fedi.example/@syn%d/%d" % (i, i)}
    p.update(kw)
    return p


def hunt(store, posts, now=NOW, b=brain):
    return KD.hunt(now=now, readers=[(lambda ps=posts: list(ps), {"platform": "test", "lang": "", "q": "t"})], brain=b,
                   store=store, to_income=to_income, context=ctx)


# ---------------------------------------------------------------- 1. dedupe
S1 = os.path.join(TMP, "d1.json")
R1 = hunt(S1, [post(1), post(2, where="mastodon", text=LONG.replace("bakery", "Bakery") + " http://x.example/a")])
L1 = KD._j(S1)["leads"]
ok(R1["copies"] == 1 and len(L1) == 1, "same request on Bluesky and Mastodon in one round -> ONE lead, one copy")
ok(len(GOT) == 1, "one opportunity only (no duplicate sale count)")
ok(sum(n for m, n in CALLS if m == "haiku") == 1, "the copy was never read by a model")
lead = list(L1.values())[0]
ok(sorted(lead.get("sources") or []) == ["bluesky", "mastodon"] and len(lead.get("provenance") or []) == 2,
   "the lead carries both sources in its provenance")
ok(os.path.exists(S1 + ".dedupe.json") and not os.path.exists(DD.STORE), "dedupe store next to the test store, never the default")

# 2. later round: the same Bluesky post under its web-link shape (a teammate's radar) -> copy, not re-judged
CALLS[:] = []
web = post(3, text="totally different words but same post link here for the test", url="https://bsky.app/profile/did:plc:syn1/post/r1",
           radar_by="dot", channel="email", contact="someone@example.test")
R2 = hunt(S1, [web], now=NOW + 600)
L2 = KD._j(S1)["leads"]
ok(R2["copies"] == 1 and len(L2) == 1 and not CALLS, "at:// and bsky.app links of one post = one request; no model call")
lead2 = list(L2.values())[0]
ok(len(lead2["provenance"]) == 3 and lead2.get("contact") != "someone@example.test",
   "provenance appended; the copy's contact details are never merged onto the lead")

# 3. short texts by two people are not merged (too common to identify one request)
S3 = os.path.join(TMP, "d3.json")
GOT[:] = []
R3 = hunt(S3, [post(10, text="need a plumber asap"), post(11, text="need a plumber asap")])
ok(R3["copies"] == 0 and len(KD._j(S3)["leads"]) == 2, "short identical texts from two people stay two requests")

# 4. restricted provenance + summary
rd = DD.Round(os.path.join(TMP, "dd4.json"), NOW)
a = post(20)
ok(rd.dup_of(a) is None, "first copy is not a duplicate")
b = post(21, where="n8n", url="https://community.n8n.io/t/syn/12345678", src="n8n")
ok(rd.dup_of(b) == a["url"], "a forum copy of the same text -> its first copy")
pv = rd.commit({a["url"]: a})
ok(pv[a["url"]][-1]["restricted"] is True and pv[a["url"]][0]["restricted"] is False,
   "a research-only source's copy is marked restricted in the provenance (registry rule)")
sm = DD.summary(os.path.join(TMP, "dd4.json"), NOW)
ok(sm["leads_with_copies"] == 1 and sm["leads_with_restricted_provenance"] == 1 and "bluesky+n8n" in sm["source_overlap"],
   "dedupe summary: copies, overlap pair, restricted provenance (counts only)")
ok(DD.keys({"text": "x " * 3}) == set(), "no keys from an empty post")

# 5. a copy whose first copy was not kept (read cap / refused) is dropped - both come again
rd5 = DD.Round(os.path.join(TMP, "dd5.json"), NOW)
rd5.dup_of(post(30))
rd5.dup_of(post(31, where="mastodon"))
ok(rd5.commit({}) == {} and DD.load(os.path.join(TMP, "dd5.json"))["leads"] == {}, "no provenance onto a first copy never kept")

# ---------------------------------------------------------------- 6. counterexample book
CX_P = os.path.join(TMP, "cx.json")
recs = {}
for i in range(10):
    recs["u%d" % i] = {"url": "https://x.example/%d" % i, "where": "bluesky", "lang": "de", "scan": "none", "seller": False,
                       "text": "Ich suche jemanden %d" % i, "category": "?"}
recs["q1"] = {"url": "https://x.example/q1", "where": "bluesky", "lang": "en", "scan": "pay", "seller": False,
              "klass": "noncommercial", "klass_why": "a joke", "text": "who will build me a rocket lol"}
recs["yes"] = {"url": "https://x.example/yes", "where": "bluesky", "lang": "en", "scan": "pay", "klass": "confirmed_hot",
               "text": "paying customer", "qualified": True}
recs["vet"] = {"url": "https://x.example/vet", "where": "radar", "lang": "en", "scan": "teammate_verified", "klass": "rejected",
               "text": "teammate find, judged no"}
n6 = CX.add(recs, NOW, CX_P, rnd=random.Random(1))
B = CX.load(CX_P)["book"]
st = {}
for e in B:
    st[(e["stage"], e["lang"])] = st.get((e["stage"], e["lang"]), 0) + 1
ok(st.get(("scan_no", "de")) == CX.PER_DAY and st.get(("qual_no", "en")) == 2 and not any(e["url"].endswith("yes") for e in B),
   "book: first-reading no's capped per day x language; full-judgement no's kept; a yes never enters")
ok(CX.add(recs, NOW + 60, CX_P) == 0 or len(CX.load(CX_P)["book"]) == len(B), "the same post is never booked twice")
# fill English scan_no too
CX.add({"e%d" % i: {"url": "https://x.example/e%d" % i, "where": "bluesky", "lang": "en", "scan": "advice", "text": "tip?"}
        for i in range(3)}, NOW, CX_P)
ok(CX.audit_round(NOW, CX_P) is None, "a test store never calls the real model")
E0 = os.path.join(TMP, "cx_empty.json")
ok(CX.audit_round(NOW, E0, qualify=lambda ps: {}) is None and not CX.load(E0).get("last_audit"),
   "an empty book does not use up the day's audit")
SEEN = []


def fake_q(posts):
    SEEN.extend(p["lang"] for p in posts)
    return {k + 1: ({"intent": "hire", "asks": True, "buyer": "person", "category": "Home Cleaning", "why": "syn"} if k == 0
                    else {"intent": "advice", "asks": False, "buyer": "person", "category": "", "why": "syn"})
            for k in range(len(posts))}


A6 = CX.audit_round(NOW + 100, CX_P, qualify=fake_q)
ok(A6 == {"audited": CX.AUDIT_N, "false_negative": 1} and SEEN[0] == "de", "daily audit: other languages first, one false negative")
ok(CX.audit_round(NOW + 200, CX_P, qualify=fake_q) is None, "the audit runs once a day")
ok("home cleaning" in CX.plan_line(CX_P, NOW + 300) and "de" in CX.plan_line(CX_P, NOW + 300),
   "the recovered category (and its language) reaches the search plan")
s6 = CX.summary(CX_P, NOW + 300)
ok(s6["audited"] == CX.AUDIT_N and s6["per_language"]["de"]["false_negative"] == 1 and "text" not in json.dumps(s6).replace("rule", ""),
   "summary: audits and false negatives per language, counts only")
ok(CX.stage_of({"scan": "teammate_verified", "klass": "confirmed_hot"}) is None and CX.stage_of({"scan": "pay"}) is None,
   "a qualified or not-yet-judged post is never a counterexample")
ok(CX.is_false_negative({"intent": "hire", "asks": True, "buyer": "seller"}) is False, "a seller is never a false negative")
# the hunt writes its round's no's into a book next to its store
S7 = os.path.join(TMP, "d7.json")


def brain_no(system, user, model):
    if model == "haiku":
        return [{"i": k, "level": "none", "seller": False} for k in range(1, user.count("POST ") + 1)]
    return brain(system, user, model)


hunt(S7, [post(40, text="Just sharing my holiday photos from the lake district, lovely weather all week long")], b=brain_no)
ok(len(CX.load(S7 + ".counterex.json")["book"]) == 1, "the hunt books its first-reading no next to its store")
ok(not os.path.exists(CX.STORE), "never the default counterexample store")

# ---------------------------------------------------------------- 8. coverage gaps + provider scout
def prof(i, sector, country="DE", remote="no", n=0, found=NOW - 3600, **kw):
    p = {"id": "p%d" % i, "side": "demand", "who": "@g%d" % i, "url": "https://g.example/%d" % i, "lang": "de",
         "found": found, "matched_at": found + 60, "last_match": {"n": n}, "privacy": "ok",
         "read": {"sector": sector, "service": sector + " job", "country": country, "remote": remote}}
    p.update(kw)
    return p


MATCH = {"profiles": {p["id"]: p for p in [
    prof(1, "plumbing"), prof(2, "Plumbing"), prof(3, "plumbing", who="@g1"),        # @g1 twice = one person
    prof(4, "moving transport", country="FR"), prof(5, "removals", country="FR"),
    prof(6, "tarot", country="", remote="yes"), prof(7, "tarot reading", country="", remote="yes"),
    prof(8, "sewing", country="JP"),                                                   # one person: no gap
    prof(9, "plumbing", n=2), prof(10, "plumbing", mandate={"provider": "s1"}),        # matched / mandate: not a gap
    prof(11, "plumbing", found=NOW - 30 * 86400),                                      # too old
    prof(12, "roofing", country="AT"), prof(13, "roofing", country="AT", lang="de"),
]}}
for p in MATCH["profiles"].values():
    if p["id"] == "p3":
        p["who"] = "@g1"
GP = os.path.join(TMP, "gs.json")


def g_ask(system, user, model="haiku"):
    if "group labels" in system:
        return {"map": {"roofing": "roofing", "moving transport": "moving", "removals": "moving", "tarot": "tarot", "tarot reading": "tarot",
                        "plumbing": "plumbing", "sewing": "sewing"}}
    if "ONE web search" in system:
        return {"query": "Klempner Notdienst" if "plumbing" in user else "q " + user.split("\n")[0], "why": "syn"}
    return {"picks": [{"name": "Syn GmbH", "website": "https://syn.example/a", "services": "x", "coverage": "x", "why": "syn"}]}


ADDED = []
WEB = []


def g_search(q, n):
    WEB.append(q)
    return [{"title": "Syn", "url": "https://syn.example/a", "snippet": "s"}]


def g_add(rec, by="kino", now=None):
    ADDED.append(rec)
    return True


canon = GS.refresh_canon(MATCH, NOW, GP, g_ask)
G8 = GS.gaps(MATCH, NOW, canon)
ok(set(G8) == {"plumbing|DE", "moving|FR", "tarot|remote", "roofing|AT"} and G8["plumbing|DE"]["people"] == 2,
   "gaps: 2+ different people, same kind (grouped by the model) and market; mandate / matched / old / single left out")
ok(GS.round_(NOW, GP, MATCH) == [], "a test store without its own ask/search/add never scouts")
d8 = GS.round_(NOW, GP, MATCH, ask=g_ask, search=g_search, add=g_add, usable_for=lambda k, live: False)
ok(d8 == ["plumbing|DE"] and ADDED and ADDED[0]["lead_id"] == "gap:plumbing|DE" and WEB == ["Klempner Notdienst"],
   "one gap a round, the biggest first: a search in the local trade words -> registry candidates tagged with the gap")
GS.round_(NOW + 60, GP, MATCH, ask=g_ask, search=g_search, add=g_add, usable_for=lambda k, live: False)
GS.round_(NOW + 120, GP, MATCH, ask=g_ask, search=g_search, add=g_add, usable_for=lambda k, live: False)
ok(GS.round_(NOW + 180, GP, MATCH, ask=g_ask, search=g_search, add=g_add, usable_for=lambda k, live: False) == [],
   "at most SCOUT_PER_DAY scouts a day (a 4th gap waits for tomorrow)")
ok(GS.round_(NOW + 86400 + 60, GP, MATCH, ask=g_ask, search=g_search, add=g_add, usable_for=lambda k, live: False) == ["roofing|AT"],
   "... and is scouted the next day")
ok(len(GS.load(GP)["gaps"]["plumbing|DE"]["scouts"]) == 1, "a gap is not scouted again before 72 h and more people")
# a gap where nothing is ever found -> source scout needed
GP2 = os.path.join(TMP, "gs2.json")
M2 = {"profiles": {p["id"]: p for p in [prof(1, "plumbing"), prof(2, "plumbing")]}}
t = NOW
for r in range(3):
    M2["profiles"]["x%d" % r] = prof(100 + r, "plumbing", id="x%d" % r, found=t - 60)
    GS.round_(t, GP2, M2, ask=g_ask, search=lambda q, n: [], add=g_add, usable_for=lambda k, live: False)
    t += GS.RESCOUT_S + 1
ok(GS.source_scout_needed(GP2) == ["plumbing|DE"], "3 scouts with no candidate -> a SOURCE scout is needed")
GS.round_(t, os.path.join(TMP, "gs3.json"), MATCH, ask=g_ask, search=g_search, add=g_add, usable_for=lambda k, live: k == "tarot|remote")
ok(GS.load(os.path.join(TMP, "gs3.json"))["gaps"]["tarot|remote"].get("state") == "covered",
   "a gap with a usable provider from its scout is covered, not scouted again")
s8 = GS.summary(GP, NOW + 200)
ok(s8["gaps"] == 4 and s8["candidates_added"] >= 1 and all("who" not in json.dumps(r) for r in s8["rows"]), "gap summary: counts only")

# ---------------------------------------------------------------- 9. local hour dimension + report
S9 = os.path.join(TMP, "d9.json")
hunt(S9, [post(50, text="Ich suche jemanden der meine Webseite neu gestaltet, Budget etwa 300 Euro, bitte melden", lang="de")])
A9 = KD._j(S9).get("acq") or {}
day = time.strftime("%Y-%m-%d", time.gmtime(NOW))
keys9 = list((A9.get(day) or {}))
ok(len(keys9) == 1 and keys9[0].split("|")[0] == "web design" and keys9[0].split("|")[3] == "en" and keys9[0].split("|")[4] != "",
   "acq cell = category|source|market|language|local hour")
ok(A9[day][keys9[0]] == [1, 1, 1, 1], "read / maybe / genuine / qualified counted")
rep = CR.acquisition(NOW + 60, A9, paths={"dedupe": S1 + ".dedupe.json", "counterex": CX_P, "gapscout": GP})
ok(rep["local_hour"]["by_local_hour"] and rep["dedupe"]["leads_with_copies"] == 1 and rep["counterexamples"]["audited"] == CX.AUDIT_N
   and rep["coverage_gaps"]["gaps"] == 4, "report: local hour + dedupe + counterexamples + gaps sections")
ok(not any(os.path.exists(m.STORE) for m in (DD, CX, GS)), "no default store touched")
for n, t0 in LIVE.items():
    p = os.path.join(ROB, n)
    t1 = os.path.getmtime(p) if os.path.exists(p) else None
    ok(t0 == t1, "live %s untouched" % n)
print("ALL OK %d" % N[0] if not fails else "%d FAILED of %d" % (len(fails), N[0]))
sys.exit(1 if fails else 0)
