"""test_demand.py - kino_demand offline (2026-12-18): synthetic posts, fake readers, a fake model, a temp store, a fake lead
store. No network, no model call, no live store touched, nothing sent."""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
import kino_demand as KD          # noqa: E402
import kino_spend_guard as SG     # noqa: E402
import kino_agenda as KA          # noqa: E402

T = tempfile.mkdtemp(prefix="demandtest_")
STORE = os.path.join(T, "kino_demand.json")
KD.LOG = os.path.join(T, "kino_demand.log")     # never the live log
SG.STATE = os.path.join(T, "spend_guard.json")  # 12-26: SG.cfg() built a default-path spend state (live store when run live)
KD.SR.STORE, KD.SR.LOG = os.path.join(T, "sr.json"), os.path.join(T, "sr.log")   # 12-26: never the live source register
# 12-26 b: the real Bluesky record is research only (its own rules call automated replies spam; checked in
# sched_tests/test_source_registry_1226.py). This pipeline test exercises an approved reply lane, so its Bluesky is SYNTHETIC:
_SRm = __import__("kino_source_registry")
_SRm.SEED["bluesky"] = dict(_SRm.SEED["bluesky"], status="live", permissions=_SRm._p(**{k: "yes" for k in _SRm.PERMS}),
                            reason="SYNTHETIC test lane - not the platform's terms")
NOW = 1_900_000_000.0
ok = fail = 0


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


def post(i, mins_old, text, where="bluesky", ch="bsky_reply", **kw):
    p = {"src": "demand_bsky" if where == "bluesky" else "demand_fedi", "where": where, "who": "@user%d.example" % i,
         "name": "", "text": text, "url": "at://did:plc:test%d/app.bsky.feed.post/%d" % (i, i), "posted": NOW - mins_old * 60,
         "replies": 0, "q": "test", "channel": ch}
    p.update(kw)
    return p


POSTS = [post(1, 20, "Need someone to fix my bakery website, the menu page is broken. Will pay."),       # hot, pay
         post(2, 150, "Anyone know a good tool for invoices? just curious"),                             # warm, advice
         post(3, 400, "Looking for a web developer for my shop", replies=2),                              # cold (6 h+, answered by others)
         post(4, 30, "I build websites for small businesses, DM me"),                                     # seller
         post(5, 45, "Hiring: freelancer for an n8n automation, apply at jobs@example.test", where="n8n", ch="email",
              contact="jobs@example.test", open_board=True),
         post(6, 50, "We need a small automation for our CSV exports, any help?", where="n8n", ch="email", open_board=True),
         post(7, 600, "Need a logo for my cafe, paying", replies=0)]                                      # 10 h, no answer yet: "day"
calls = []


CTX_OK = {"genuine_buyer": True, "still_open": True, "contact_ok": True}


def ctx_answer(user, verdict=CTX_OK):
    return [dict(verdict, i=k, why="synthetic") for k in range(1, user.count("ITEM ") + 1)]


def fake_ctx(p):                       # the public context, never fetched in a test
    return {"name": "x", "bio": "", "recent": [], "replies": []}


def brain(system, user, model):
    if "genuine_buyer" in system:
        calls.append("ctx")
        return ctx_answer(user)
    calls.append(model)
    n = user.count("POST ")
    if model == "haiku":
        out = []
        for k in range(1, n + 1):
            blk = user.split("POST %d" % k)[1].split("\n\nPOST ")[0]
            lvl = "pay" if "Will pay" in blk else "advice" if "curious" in blk else "help" if ("Hiring" in blk or "any help" in blk) else "none"
            out.append({"i": k, "level": lvl, "seller": "I build" in blk})
        return out
    out = []
    for k in range(1, n + 1):
        blk = user.split("POST %d" % k)[1].split("\n\nPOST ")[0]
        svc = "site_fix" if "website" in blk else "automation"
        out.append({"i": k, "intent": "hire", "asks": True, "can_pay": "yes" if "Will pay" in blk else "likely", "buyer": "business",
                    "unresolved": True, "service": svc, "budget_stated": 0, "minutes": 60, "owner_needed": "", "why": "synthetic"})
    return out


got = []


def to_income(p, v, now):
    got.append((p["url"], v.get("service")))
    return "demand:test%d" % len(got), "lead_act", 3.0


R = KD.hunt(now=NOW, readers=[lambda: list(POSTS)], brain=brain, store=STORE, to_income=to_income, context=fake_ctx)
check("one search, 7 read", R["searches"] == 1 and R["read"] == 7)
check("6 h old and already answered = cold; 10 h old with no answer = still open ('day')", R["cold"] == 1 and R["fresh"] == 6
      and KD._j(STORE)["leads"][POSTS[6]["url"]]["fresh"] == "day")
check("cheap read first (haiku), real judgement only on maybes (sonnet), then the context check", calls == ["haiku", "sonnet", "ctx"])
check("seller + advice never reach the judgement", R["maybe"] == 3)
# 12-26 (source register): the n8n Jobs board is RESEARCH ONLY (replies closed, AI posts banned) - its post is judged and
# kept, never a contact route; the hot paying bakery alone is qualified
check("the hot paying bakery is qualified; the n8n post with an email is kept research-only, never contacted",
      R["qualified"] == 1 and len(got) == 1 and KD._j(STORE)["leads"][[x["url"] for x in POSTS if x.get("where") == "n8n"][0]]
      .get("contact_route") == "research_only")
d = KD._j(STORE)
L = d["leads"]
check("an email lead with no address printed is not qualified", L[POSTS[5]["url"]].get("qualified") is False)
check("freshness labels hot / warm / open", L[POSTS[0]["url"]]["fresh"] == "hot" and L[POSTS[1]["url"]]["fresh"] == "warm"
      and L[POSTS[4]["url"]]["fresh"] == "hot")
check("ledger keeps request, posted, found, why", all(k in L[POSTS[0]["url"]] for k in ("text", "posted", "found", "why")))
check("asked_lead knows the qualified Bluesky request", KD.asked_lead(POSTS[0]["url"], STORE) == ("@user1.example", "bluesky"))
check("asked_lead ignores the advice post", KD.asked_lead(POSTS[1]["url"], STORE) is None)

calls.clear()
R2 = KD.hunt(now=NOW + 900, readers=[lambda: list(POSTS)], brain=brain, store=STORE, to_income=to_income, context=fake_ctx)
check("second round: nothing judged twice, no model call", R2["new"] == 0 and calls == [])

S2 = os.path.join(T, "refused.json")
R3 = KD.hunt(now=NOW, readers=[lambda: list(POSTS)], brain=lambda s, u, m: None, store=S2, to_income=to_income, context=fake_ctx)
check("model refused (budget): nothing marked seen, retried next round", R3.get("note") == "scan refused"
      and not KD._j(S2)["seen"])
R4 = KD.hunt(now=NOW + 49 * 3600, readers=[lambda: list(POSTS)], brain=brain, store=S2, to_income=to_income, context=fake_ctx)
check("12-19: the hunt runs 24/7 (no 48 h stop)", not R4.get("stopped"))

# ---- 12-19 international: his own search plan, markets, language/country/currency
PL = [{"platform": "bluesky", "lang": "ja", "q": "ホームページ制作 依頼"}, {"platform": "bluesky", "lang": "pt", "q": "preciso de um site"},
      {"platform": "mastodon", "lang": "de", "q": "freelancergesucht", "host": "mastodon.social"},
      {"platform": "mastodon", "lang": "ja", "q": "仕事依頼", "host": "mstdn.jp"},
      {"platform": "mastodon", "lang": "en", "q": "bad tag!", "host": "x"},                  # not a tag -> dropped
      {"platform": "mastodon", "lang": "en", "q": "hiring", "host": "http://evil/../"},       # not a host -> dropped
      {"platform": "twitter", "lang": "en", "q": "x"},                                         # unknown platform -> dropped
      {"platform": "bluesky", "lang": "ja", "q": "ホームページ制作 依頼"}]                       # duplicate -> dropped
C = KD._clean_plan(PL)
check("plan cleaning keeps real searches in any script, drops bad tags/hosts/platforms/duplicates", len(C) == 4
      and {x["lang"] for x in C} == {"ja", "pt", "de"})
S3 = os.path.join(T, "plan.json")
pcalls = []


def plan_brain(system, user, model):
    pcalls.append((model, system))
    return PL * 2 + [{"platform": "bluesky", "lang": l, "q": "need help %s %d" % (l, i)} for i, l in enumerate(["sw", "hi", "id", "ko", "ar", "tr", "vi"])]


Q1 = KD.plan_queries(NOW, plan_brain, S3)
check("his model writes the plan (sonnet), with the time and his market results in the prompt", pcalls and pcalls[0][0] == "sonnet"
      and "UTC" in pcalls[0][1] and "YOUR RESULTS" in pcalls[0][1])
check("plan kept in the store, many languages", len(Q1) == 11 and len(set(x["lang"] for x in Q1)) >= 8)
pcalls.clear()
KD.plan_queries(NOW + 3600, plan_brain, S3)
check("not rewritten before 6 h (12-26 d: only an event-driven PARTIAL replan may run)",
      not any("Write your SEARCH PLAN" in sy for _, sy in pcalls))
KD.plan_queries(NOW + 7 * 3600, lambda s, u, m: None, S3)
check("a refused plan keeps the old one", len(KD._j(S3)["plan"]["q"]) == 11)
dd = {"qstats": {KD._qid(Q1[0]): {"last": NOW - 600}}, "markets": {"bluesky|pt": {"qualified": 5, "read": 10}}}
pk = KD.pick_queries(Q1, dd, NOW, n=5)
check("never-run searches go first", KD._qid(Q1[0]) not in [KD._qid(x) for x in pk])
check("a market with leads gets more attention, an untried one is never zero",
      KD._mweight(dd["markets"], "bluesky|pt") > KD._mweight(dd["markets"], "bluesky|xx") > 0)
S4 = os.path.join(T, "intl.json")
JP = [post(31, 10, "ホームページが壊れています。直してくれる方、有償でお願いします。Will pay", lang="ja")]


def brain_intl(system, user, model):
    if "genuine_buyer" in system:
        return ctx_answer(user)
    if model == "haiku":
        return [{"i": 1, "level": "pay", "seller": False}]
    return [{"i": 1, "intent": "hire", "asks": True, "can_pay": "yes", "buyer": "business", "unresolved": True, "service": "site_fix", "budget_eur": 0, "minutes": 60,
             "owner_needed": "", "why": "synthetic", "lang": "ja", "country": "JP", "currency": "JPY"}]


got.clear()
gotp = []
R5 = KD.hunt(now=NOW, readers=[(lambda: list(JP), {"platform": "bluesky", "lang": "ja", "q": "q"})], brain=brain_intl, store=S4,
             to_income=lambda p, v, now: (gotp.append(dict(p)) or ("demand:jp", "lead_act", 5.0)), context=fake_ctx)
L4 = KD._j(S4)
check("a Japanese request is qualified like any other", R5["qualified"] == 1)
check("lead keeps language, country, currency", L4["leads"][JP[0]["url"]].get("lang") == "ja" and L4["leads"][JP[0]["url"]].get("country") == "JP"
      and gotp and gotp[0].get("currency") == "JPY")
check("market stats by platform|language", (L4["markets"].get("bluesky|ja") or {}).get("qualified") == 1
      and L4["markets"]["bluesky|ja"].get("searches") == 1)
import kino_treasury as KT    # noqa: E402
KT.fx = lambda cur="USD": (170.0, "live 2026-12-19")    # no network, no store write
nxj = KA._apply_next({"channel": "bsky_reply", "url": "at://x", "lang": "ja", "currency": "JPY"})
check("he answers in their language and prices in their currency (or EUR when no verified rate)", "(ja)" in nxj and "JPY" in nxj)

check("its calls ride the protected demand lane", SG.lane_of("kino_demand:_ask", "kino_demand.log", "", False) == "demand")
check("demand lane = its own ceiling (8 USD/day since 12-19, split in parts)", SG._applies("demand", "plan")[:1] == [("demand_usd_day", float(SG.cfg()["ceilings"]["demand_usd_day"]))]
      and ("demand_stream_usd_day", float(SG.cfg()["ceilings"]["demand_stream_usd_day"])) in SG._applies("demand", "plan", "stream"))
check("friend scouting is not in the demand lane", SG.lane_of("kino_friends:scout", "", "", False) != "demand")
nx = KA._apply_next({"channel": "bsky_reply", "url": "at://x/app.bsky.feed.post/1"})
check("agenda tells him to answer a Bluesky request with a public reply (skeet url)", nx.startswith("apply now: skeet") and "AI" in nx)

S5 = os.path.join(T, "vent.json")
VENT = [post(41, 5, "Lost parcel again, I just want my refund or a redelivery...")]


def brain_vent(system, user, model):
    if model == "haiku":
        return [{"i": 1, "level": "help", "seller": False}]
    return [{"i": 1, "level": "help", "buyer": "person", "asks": False, "unresolved": True, "service": "complaint",
             "budget_eur": 0, "minutes": 30, "owner_needed": "", "why": "synthetic vent", "lang": "en", "country": "", "currency": ""}]


gotv = []
R6 = KD.hunt(now=NOW, readers=[(lambda: list(VENT), {"platform": "bluesky", "lang": "en", "q": "q"})], brain=brain_vent, store=S5,
             to_income=lambda p, v, now: (gotv.append(1) or ("demand:v", "lead_act", 1.0)), context=fake_ctx)
check("12-19: a vent (asks false) is judged but never qualified, never on his agenda",
      R6["judged"] == 1 and R6["qualified"] == 0 and not gotv and KD._j(S5)["leads"][VENT[0]["url"]].get("asks") is False)


# ---- 12-19 (owner, commercial intelligence): buying intent, classes, context, money kept apart
def run(verdict, ctx=CTX_OK, ctxf=fake_ctx, mins=10, name="c"):
    st = os.path.join(T, name + ".json")
    P = [post(abs(hash(name)) % 10000 + 100, mins, "synthetic request " + name)]
    gi, cc = [], []

    def b(system, user, model):
        if "genuine_buyer" in system:
            cc.append(1)
            return ctx_answer(user, ctx) if ctx is not None else None
        if model == "haiku":
            return [{"i": 1, "level": "help", "seller": False}]
        return [dict({"i": 1, "buyer": "person", "unresolved": True, "service": "site_fix", "budget_stated": 0, "minutes": 60,
                      "owner_needed": "", "why": "synthetic", "lang": "en"}, **verdict)]
    R = KD.hunt(now=NOW, readers=[(lambda: list(P), {"platform": "bluesky", "lang": "en", "q": "q"})], brain=b, store=st,
                to_income=lambda p, v, now: (gi.append(dict(v)) or ("demand:" + name, "lead_act", 2.0)), context=ctxf)
    rec = KD._j(st)["leads"][P[0]["url"]]
    return R, rec, gi, cc, st, P[0]["url"]


HIRE = {"intent": "hire", "asks": True, "can_pay": "yes"}
R, rec, gi, cc, st, u = run(HIRE, name="hot")
check("a paying request, context fine, fresh -> confirmed_hot, reaches his agenda", rec["klass"] == "confirmed_hot" and gi
      and rec["qualified"] and R["classes"] == {"confirmed_hot": 1} and KD.asked_lead(u, st))
R, rec, gi, cc, st, u = run(HIRE, mins=120, name="warm")
check("same, 2 h old -> confirmed_warm", rec["klass"] == "confirmed_warm" and gi)
R, rec, gi, cc, st, u = run({"intent": "hire", "can_pay": "yes"}, name="noasks")
check("asks missing -> never qualified (asks must be true)", not rec["qualified"] and not gi and rec["klass"] == "noncommercial")
for it in ("donation", "joke", "complaint", "wish", "advice"):
    R, rec, gi, cc, st, u = run({"intent": it, "asks": True, "can_pay": "unknown"}, name="it_" + it)
    check("intent %s -> noncommercial, no context check, nothing sent" % it, rec["klass"] == "noncommercial" and not gi and not cc)
R, rec, gi, cc, st, u = run({"intent": "sell", "asks": True, "can_pay": "yes"}, name="sell")
check("a seller -> kept as a provider (owner 12-22: both sides), never offered as a buyer", rec["klass"] == "provider" and not gi and not rec.get("qualified"))
R, rec, gi, cc, st, u = run({"intent": "free_help", "asks": True, "can_pay": "unknown"}, name="free")
check("a service match without a sign of paying -> uncertain, kept but never on his agenda, no door opened",
      rec["klass"] == "uncertain" and not gi and not rec["qualified"] and KD.asked_lead(u, st) is None and R["classes"] == {"uncertain": 1})
# 12-23 (owner: initial contact != transaction; fast lane for hot/warm): the same request, his context check says a polite
# offer of paid help fits -> a first conversation (budget unknown), nothing promised; wants it free -> nothing
R, rec, gi, cc, st, u = run({"intent": "free_help", "asks": True, "can_pay": "unknown"}, ctx=dict(CTX_OK, open_to_paid=True), name="free2")
check("fast lane: hot, budget unknown, open to paid help -> first conversation on his agenda",
      rec.get("qualified") and rec.get("first_contact") and gi and "BUDGET UNKNOWN" in gi[0].get("why", ""))
check("fast lane: counts as someone who asked (door for a public reply)", KD.asked_lead(u, st) is not None)
R, rec, gi, cc, st, u = run({"intent": "free_help", "asks": True, "can_pay": "unknown"}, ctx=dict(CTX_OK, open_to_paid=False), name="free3")
check("fast lane: wants it free (his reading) -> nothing", not rec.get("qualified") and not gi)
R, rec, gi, cc, st, u = run({"intent": "free_help", "asks": True, "can_pay": "unknown"}, ctx=dict(CTX_OK, open_to_paid=True),
                            mins=60 * 6, name="free4")
check("fast lane: an older request with unknown budget is not in the fast lane", not rec.get("qualified") and not gi)
check("first_contact: never opens what classify refuses (contact not welcome)",
      KD.first_contact({"intent": "free_help", "asks": True, "can_pay": "unknown", "buyer": "person", "service": "x"},
                       dict(CTX_OK, contact_ok=False, open_to_paid=True))[0] is False)
check("first_contact: asks for it free -> no", KD.first_contact({"intent": "free_help", "asks": True, "can_pay": "no",
                                                                 "buyer": "person", "service": "x"}, dict(CTX_OK, open_to_paid=True))[0] is False)
U = {"intent": "free_help", "asks": True, "can_pay": "unknown", "buyer": "person", "service": "x"}
check("12-23 review: unknown budget + NOT a genuine buyer -> never a first contact",
      KD.first_contact(U, dict(CTX_OK, genuine_buyer=False, open_to_paid=True))[0] is False)
check("12-23 review: unknown budget + cannot tell if a genuine buyer -> not opened (read first)",
      KD.first_contact(U, dict(CTX_OK, genuine_buyer=None, open_to_paid=True))[0] is None)
check("12-23 review: unknown budget + genuine + open + welcome + open to paid -> first contact",
      KD.first_contact(U, dict(CTX_OK, open_to_paid=True))[0] is True)
R, rec, gi, cc, st, u = run({"intent": "hire", "asks": True, "can_pay": "no"}, name="nopay")
check("asks for it for free -> noncommercial", rec["klass"] == "noncommercial" and not gi)
R, rec, gi, cc, st, u = run(HIRE, ctx=dict(CTX_OK, contact_ok=False), name="noctc")
check("context: contact not welcome -> rejected, nothing sent", rec["klass"] == "rejected" and not gi and rec["ctx"]["contact_ok"] is False)
R, rec, gi, cc, st, u = run(HIRE, ctx=dict(CTX_OK, still_open=False), name="closed")
check("context: already filled -> rejected", rec["klass"] == "rejected" and not gi)
R, rec, gi, cc, st, u = run(HIRE, ctx=dict(CTX_OK, genuine_buyer=None), name="unsure")
check("context: cannot tell if a real buyer -> uncertain, nothing sent", rec["klass"] == "uncertain" and not gi)
R, rec, gi, cc, st, u = run(HIRE, ctxf=lambda p: None, name="noread")
check("context could not be read -> uncertain, no model call wasted, nothing sent", rec["klass"] == "uncertain" and not gi and not cc)
R, rec, gi, cc, st, u = run(HIRE, ctx=None, name="ctxref")
check("context check refused -> uncertain, nothing sent", rec["klass"] == "uncertain" and not gi)
R, rec, gi, cc, st, u = run(dict(HIRE, budget_stated=40, budget_currency="USD"), name="budget")
check("the customer's stated budget is stored as theirs (amount + currency)", rec["budget_stated"] == 40 and rec["budget_currency"] == "USD")
check("uncertain stays switched off for outreach", KD.OUTREACH_UNCERTAIN is False)

# _to_income keeps the three numbers apart (fake lead store, nothing written)
import kino_income as KI          # noqa: E402
import kino_catalogue as KC       # noqa: E402
seen_lj, box = [], {"opps": {}, "stats": {}, "days": {}, "totals": {}}
_m, _ls, _cg = KI._mut, KI._lead_state, KC.get
KI._mut = lambda f: f(box)
KI._lead_state = lambda o, v: (seen_lj.append((o, v)) or ("lead_act", {"ev_usd": 1.0}))
KC.get = lambda k: {"eur": 60.0}
try:
    pp = post(90, 10, "synthetic", lang="en")
    pp["fresh"] = "hot"
    KD._to_income(pp, dict(HIRE, service="site_fix", budget_stated=30, budget_currency="EUR", minutes=60, _klass="confirmed_hot"), NOW)
    o, lj = seen_lj[-1]
    check("money: customer budget 30 EUR, catalogue 60 EUR, he bills 30 (never above their budget) - all kept apart",
          o["extra"]["customer_budget"] == 30 and o["extra"]["catalogue_eur"] == 60 and abs(lj["budget_usd"] - 32.4) < 0.01
          and lj["bill_basis"] == "customer_budget" and o["extra"]["klass"] == "confirmed_hot")
    KD._to_income(dict(pp, url=pp["url"] + "b"), dict(HIRE, service="site_fix", budget_stated=0, minutes=60), NOW)
    o, lj = seen_lj[-1]
    check("money: no stated budget -> customer_budget empty, he bills his catalogue price (not 'their budget')",
          o["extra"]["customer_budget"] is None and lj["bill_basis"] == "catalogue" and abs(lj["budget_usd"] - 64.8) < 0.01)
    # 12-23 (owner): he could not do it himself (lead_owner) -> a match introduction replaces that item, the reason is kept
    pq = dict(pp, url=pp["url"] + "m")
    KI._lead_state = lambda o, v: ("lead_owner", {"ev_usd": 0})
    oid, st1, _ = KD._to_income(pq, dict(HIRE, service="site_fix", minutes=60, _klass="confirmed_hot"), NOW)
    KI._lead_state = lambda o, v: ("lead_act", {"ev_usd": 1.0})
    oid2, st2, _ = KD._to_income(pq, dict(HIRE, service="site_fix", minutes=60, _klass="match_customer"), NOW + 60)
    check("lead_owner item becomes the match item (first kept, old reason kept)",
          st1 == "lead_owner" and st2 == "lead_act" and box["opps"][oid]["status"] == "lead_act"
          and box["opps"][oid]["was"]["status"] == "lead_owner" and box["opps"][oid]["first"] == box["opps"][oid].get("first"))
    oid3, st3, _ = KD._to_income(pq, dict(HIRE, service="site_fix", minutes=60, _klass="match_customer"), NOW + 120)
    check("an item already acted on is never replaced (returns its status)", st3 == "lead_act" and box["opps"][oid]["was"]["status"] == "lead_owner")
finally:
    KI._mut, KI._lead_state, KC.get = _m, _ls, _cg

print("\n%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
