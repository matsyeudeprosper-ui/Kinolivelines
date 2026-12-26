"""test_partner_leads.py - kino_partner_leads offline (2026-12-19): synthetic radar files in a temp folder (no git, no
network, no model, no live store), a fake model, his normal hunt with tag "radar". Checks: both files read, dedup by the
original post URL, Muse's candidates judged by him like any post, and NOTHING reaches his agenda."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "robots"))
__import__("kino_source_registry").__dict__.update(STORE=__import__("os").path.join(__import__("tempfile").mkdtemp(), "sr.json"), LOG=__import__("os").path.join(__import__("tempfile").gettempdir(), "kino_sr_test.log"))   # 12-26: never the live source register
import kino_demand as KD          # noqa: E402
import kino_partner_leads as PL   # noqa: E402

T = tempfile.mkdtemp(prefix="radartest_")
os.makedirs(os.path.join(T, "radar"))
PL.BRIDGE, PL.STATE, PL.LOG = T, os.path.join(T, "state.json"), os.path.join(T, "pl.log")
PL.FOUND = os.path.join(T, "found_leads.json")      # 12-26: never the live kino_match_found_leads.json
KD.LOG = os.path.join(T, "kino_demand.log")
STORE = os.path.join(T, "kino_demand.json")
NOW = 1_900_000_000.0
ok = fail = 0


def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name)
    ok, fail = ok + bool(cond), fail + (not cond)


def iso(mins_ago):
    import datetime
    return datetime.datetime.fromtimestamp(NOW - mins_ago * 60, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


fake_get = lambda url: {"did": "did:plc:handle" + url.rsplit("=", 1)[1].split(".")[0]}   # noqa: E731

# norm_url: the stream / search id
check("bsky.app link -> at:// id", PL.norm_url("https://bsky.app/profile/anna.example/post/3abc", fake_get)[0]
      == "at://did:plc:handleanna/app.bsky.feed.post/3abc")
check("mastodon link kept, fragment dropped", PL.norm_url("https://mastodon.example/@bob/1234#x")[0] == "https://mastodon.example/@bob/1234")
check("other link, trailing slash dropped", PL.norm_url("https://forum.example/t/42/")[0] == "https://forum.example/t/42")

DOT = {"schema_version": 1, "leads": [
    {"source_key": "k1", "priority": "HOT", "requester": "@anna.example", "exact_request": "Our bakery site menu page is broken, who can fix it? Will pay.",
     "published_at": iso(20), "source_url": "https://bsky.app/profile/anna.example/post/3abc", "budget": "",
     "permitted_contact": "public reply", "verified_at": iso(5)},
    {"source_key": "k2", "priority": "STILL_OPEN", "requester": "Shop owner", "exact_request": "Need a logo for my cafe, paying",
     "published_at": iso(60 * 30), "source_url": "https://forum.example/t/42/", "open_evidence": "no answer, topic open"}]}
MUSE = [
    {"url": "https://bsky.app/profile/anna.example/post/3abc", "text": "Our bakery site menu page is broken, who can fix it? Will pay.",
     "author": "anna.example", "posted": iso(20)},                                   # same post as Dot's first
    {"url": "https://mastodon.example/@carl/555", "text": "lol my website is so ugly, I wish someone would fix it for free",
     "author": "carl", "posted": iso(30)},
    {"url": "https://mastodon.example/@dee/556", "text": ""}]                     # nothing to read
json.dump(DOT, open(os.path.join(T, "radar/qualified-leads.json"), "w"))
json.dump(MUSE, open(os.path.join(T, "radar/leads-muse.json"), "w"))

PL._DID.clear()
_g = PL._did
PL._did = lambda h, get=None: _g(h, fake_get)
posts = PL.read()
by = {p["url"]: p for p in posts}
A = "at://did:plc:handleanna/app.bsky.feed.post/3abc"
check("3 distinct posts (dup across files merged, empty skipped)", len(posts) == 3)
check("the shared post keeps both finders", by[A]["radar_by"] == ["dot", "muse"])
check("Dot's STILL_OPEN keeps an old request open", by["https://forum.example/t/42"].get("open_board") is True)
check("a bsky post gets the public-reply door", by[A]["channel"] == "bsky_reply" and by[A]["who"] == "@anna.example")


def brain(system, user, model):
    if "genuine_buyer" in system:
        return [{"i": k, "genuine_buyer": True, "still_open": True, "contact_ok": True, "why": "synthetic"}
                for k in range(1, user.count("ITEM ") + 1)]
    n = user.count("POST ")
    blks = [user.split("POST %d" % k)[1].split("\n\nPOST ")[0] for k in range(1, n + 1)]
    if model == "haiku":
        return [{"i": k + 1, "level": "pay" if "pay" in b.lower() else "help" if "wish" in b else "none", "seller": False}
                for k, b in enumerate(blks)]
    return [{"i": k + 1, "intent": "wish" if "wish" in b else "hire", "asks": "wish" not in b, "can_pay": "no" if "free" in b else "yes",
             "buyer": "business", "unresolved": True, "service": "site_fix", "budget_stated": 0, "why": "synthetic"}
            for k, b in enumerate(blks)]


sent = []
R = KD.hunt(now=NOW, readers=[(lambda: list(posts), {"platform": "radar", "lang": "", "q": "radar"})], brain=brain, store=STORE,
            to_income=lambda p, v, now: sent.append(p) or ("x", "lead_act", 1.0), context=lambda p: {"name": "x"}, tag="radar")
L = KD._j(STORE)["leads"]
check("his own judgement ran on the radar leads", R["judged"] >= 2)
check("the paying bakery is CONFIRMED by him", L[A].get("klass", "").startswith("confirmed"))
check("the free-fix wish is not a customer", L["https://mastodon.example/@carl/555"].get("klass") == "noncommercial")
check("NO outreach: nothing reached his agenda", not sent and R["acted"] == 0 and not any(r.get("qualified") for r in L.values()))
check("RADAR_OUTREACH is off", KD.RADAR_OUTREACH is False)
check("radar records keep their finders + original link", L[A].get("radar_by") == ["dot", "muse"]
      and L[A].get("radar_url", "").startswith("https://bsky.app/"))
for r in L.values():
    r["via"] = "radar"
V = PL.verdicts(L)
check("verdicts: one per judged lead, original link, his class, no post text", len(V) == len(L) and any(
    v["url"].startswith("https://bsky.app/") and v["kino_class"].startswith("confirmed") for v in V)
      and not any("bakery" in json.dumps(v) for v in V))
R2 = KD.hunt(now=NOW + 60, readers=[(lambda: list(posts), {"platform": "radar", "lang": "", "q": "radar"})], brain=brain, store=STORE,
             to_income=lambda p, v, now: sent.append(p), context=lambda p: {"name": "x"}, tag="radar")
check("a radar lead already judged is never judged twice", R2["new"] == 0)
print("%d passed, %d failed" % (ok, fail))
sys.exit(1 if fail else 0)
