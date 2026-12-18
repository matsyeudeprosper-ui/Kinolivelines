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
         post(3, 400, "Looking for a web developer for my shop"),                                         # cold (6 h+)
         post(4, 30, "I build websites for small businesses, DM me"),                                     # seller
         post(5, 45, "Hiring: freelancer for an n8n automation, apply at jobs@example.test", where="n8n", ch="email",
              contact="jobs@example.test", open_board=True),
         post(6, 50, "We need a small automation for our CSV exports, any help?", where="n8n", ch="email", open_board=True)]
calls = []


def brain(system, user, model):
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
        out.append({"i": k, "level": "pay" if "Will pay" in blk else "help", "buyer": "business", "unresolved": True,
                    "service": svc, "budget_eur": 0, "minutes": 60, "owner_needed": "", "why": "synthetic"})
    return out


got = []


def to_income(p, v, now):
    got.append((p["url"], v.get("service")))
    return "demand:test%d" % len(got), "lead_act", 3.0


R = KD.hunt(now=NOW, readers=[lambda: list(POSTS)], brain=brain, store=STORE, to_income=to_income)
check("one search, 6 read", R["searches"] == 1 and R["read"] == 6)
check("the 6 h old post is cold (not judged)", R["cold"] == 1 and R["fresh"] == 5)
check("cheap read first (haiku), real judgement only on maybes (sonnet)", calls == ["haiku", "sonnet"])
check("seller + advice never reach the judgement", R["maybe"] == 3)
check("the hot paying bakery and the n8n post with an email are qualified", R["qualified"] == 2 and len(got) == 2)
d = KD._j(STORE)
L = d["leads"]
check("an email lead with no address printed is not qualified", L[POSTS[5]["url"]].get("qualified") is False)
check("freshness labels hot / warm / open", L[POSTS[0]["url"]]["fresh"] == "hot" and L[POSTS[1]["url"]]["fresh"] == "warm"
      and L[POSTS[4]["url"]]["fresh"] == "hot")
check("ledger keeps request, posted, found, why", all(k in L[POSTS[0]["url"]] for k in ("text", "posted", "found", "why")))
check("asked_lead knows the qualified Bluesky request", KD.asked_lead(POSTS[0]["url"], STORE) == ("@user1.example", "bluesky"))
check("asked_lead ignores the advice post", KD.asked_lead(POSTS[1]["url"], STORE) is None)

calls.clear()
R2 = KD.hunt(now=NOW + 900, readers=[lambda: list(POSTS)], brain=brain, store=STORE, to_income=to_income)
check("second round: nothing judged twice, no model call", R2["new"] == 0 and calls == [])

S2 = os.path.join(T, "refused.json")
R3 = KD.hunt(now=NOW, readers=[lambda: list(POSTS)], brain=lambda s, u, m: None, store=S2, to_income=to_income)
check("model refused (budget): nothing marked seen, retried next round", R3.get("note") == "scan refused"
      and not KD._j(S2)["seen"])
R4 = KD.hunt(now=NOW + 49 * 3600, readers=[lambda: list(POSTS)], brain=brain, store=S2, to_income=to_income)
check("the hunt stops after the 48 h test", R4.get("stopped"))

check("its calls ride the protected demand lane", SG.lane_of("kino_demand:_ask", "kino_demand.log", "", False) == "demand")
check("demand lane = its own 1 USD/day ceiling", SG._applies("demand", "plan") == [("demand_usd_day", 1.0)])
check("friend scouting is not in the demand lane", SG.lane_of("kino_friends:scout", "", "", False) != "demand")
nx = KA._apply_next({"channel": "bsky_reply", "url": "at://x/app.bsky.feed.post/1"})
check("agenda tells him to answer a Bluesky request with a public reply (skeet url)", nx.startswith("apply now: skeet") and "AI" in nx)

print("\n%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
