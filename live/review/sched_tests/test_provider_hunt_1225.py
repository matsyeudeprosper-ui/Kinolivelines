"""12-25 international provider lane: synthetic seller posts in a temp demand file, temp registry + hunt store, fake
delegate submit - no live store, no network, no model, nobody contacted."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_suppliers as KS
import kino_provider_hunt as PH

fails = []
def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: fails.append(m)

T = tempfile.mkdtemp(prefix="phunt_")
KS.LOG = os.path.join(T, "ks.log")
PH.LOG = os.path.join(T, "ph.log")
SUP, HUNT, DEM = (os.path.join(T, n) for n in ("sup.json", "hunt.json", "dem.json"))
leads = {
    "a": {"url": "at://did:plc:aaa/app.bsky.feed.post/1", "where": "bluesky", "who": "@studio-test.bsky.social",
          "seller": True, "lang": "en", "found": 1},
    "a2": {"url": "at://did:plc:aaa/app.bsky.feed.post/2", "where": "bluesky", "who": "@studio-test.bsky.social",
           "seller": True, "lang": "en", "found": 2},
    "b": {"url": "https://mastodon.example/@tutor/9", "where": "mastodon", "who": "@tutor@mastodon.example",
          "seller": True, "lang": "es", "found": 3},
    "c": {"url": "https://mastodon.example/@paris/1", "where": "mastodon", "who": "@paris@mastodon.example",
          "seller": True, "lang": "fr", "found": 4},
    "d": {"url": "https://mastodon.example/@buyer/1", "where": "mastodon", "who": "@buyer@mastodon.example",
          "seller": False, "lang": "en", "found": 5},
    "e": {"url": "https://www.leboncoin.fr/x/1", "where": "leboncoin.fr", "who": "@lbc", "seller": True, "lang": "en",
          "found": 6},
    "f": {"url": "https://mastodon.example/@art/1", "where": "mastodon", "who": "@art@mastodon.example",
          "seller": True, "lang": "ja", "found": 7},
}
json.dump({"leads": leads}, open(DEM, "w", encoding="utf-8"))

ok(PH.profile(leads["a"]) == ("bsky:studio-test.bsky.social", "https://bsky.app/profile/studio-test.bsky.social"), "bsky profile")
ok(PH.profile(leads["b"])[1] == "https://mastodon.example/@tutor", "mastodon profile")
keys = [k for k, _, _ in PH.social_candidates(DEM)]
ok(keys == ["bsky:studio-test.bsky.social", "masto:tutor@mastodon.example", "masto:art@mastodon.example"],
   "one per person, sellers only, not the French lane, blocked source skipped: %s" % keys)

added = PH.social_round(now=1000.0, path=HUNT, sup_path=SUP, demand_path=DEM, per_round=2)
ok(len(added) == 2, "per-round cap")
reg = KS.load(SUP)["suppliers"]
ok(len(reg) == 2 and all(s["status"] == "candidate" for s in reg.values()), "registry: candidates only")
ok(not any(s.get("consent") for s in reg.values()), "no consent recorded")
ok(all(not KS.match_ready(s)[0] and not KS.match_ready(dict(s, status="verified"))[0] for s in reg.values()),
   "not match-ready, even once its profile is verified")
ok(all(p["country"] == "" for p in PH.load(HUNT)["people"].values()), "country never guessed")
added2 = PH.social_round(now=2000.0, path=HUNT, sup_path=SUP, demand_path=DEM, per_round=5)
ok(added2 == ["masto:art@mastodon.example"] and len(KS.load(SUP)["suppliers"]) == 3, "the next round: only the new person")
ok(PH.social_round(now=3000.0, path=HUNT, sup_path=SUP, demand_path=DEM) == [], "nobody twice")

sent = []
def fake_submit(spec):
    sent.append(spec)
    return {"rel": "radar/coordination/jobs/kino/job-x.json", "to": "muse", "why": "test"}
r = PH.muse_round(None, now=1e9, path=HUNT, submit=fake_submit)
ok(r and sent[0]["to"] == "muse" and sent[0]["task_type"] == "supplier_search" and sent[0]["inputs"]["market"] == "GB",
   "a Muse job for the first market")
ok("do NOT contact" in sent[0]["brief"] and "Leboncoin" in sent[0]["brief"], "the brief keeps the rules")
ok(PH.muse_round(None, now=1e9 + 3600, path=HUNT, submit=fake_submit) is None and len(sent) == 1, "once a day")
PH.muse_round(None, now=1e9 + 25 * 3600, path=HUNT, submit=fake_submit)
ok(len(sent) == 2 and sent[1]["inputs"]["market"] == "US", "the next day: the next market")
PH.MARKETS = ("RU", "IR")
ok(PH.next_market(PH.load(HUNT), 0) == "", "a Whop-blocked market is never asked for")

print("ALL OK" if not fails else "FAILED %d" % len(fails))
sys.exit(1 if fails else 0)
