"""12-25: teammate-verified radar requests skip only the cheap pre-scan (synthetic data, temp store, no network)."""
import sys, os, time, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "robots"))
import kino_demand as KD

NOW = time.time()
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(t))
EV = {"source_url": "https://example.test/ad/1", "published_at": iso(NOW - 1800), "verified_at": iso(NOW - 600),
      "permitted_contact": "site messaging"}

def P(url="https://example.test/ad/1", ev=None, by="muse", **k):
    p = {"src": "radar_" + by, "url": url, "radar_url": url, "text": "Cleaner 2h a week", "where": "web", "who": "@a" + url[-1],
         "fresh": "hot", "radar_by": [by], "radar_evidence": {by: dict(ev or EV)}, "posted": NOW - 1800, "q": "radar:" + by,
         "lang": "fr", "replies": None, "channel": ""}
    p.update(k)
    return p

ok = n = 0
def check(name, cond):
    global ok, n
    n += 1; ok += bool(cond); print(("PASS " if cond else "FAIL ") + name)

check("verified recent radar lead is vetted", KD.teammate_vetted(P()))
check("social post (no radar) is not", not KD.teammate_vetted({"text": "x", "fresh": "hot"}))
check("old radar lead is not", not KD.teammate_vetted(P(fresh="old")))
check("undated radar lead is not", not KD.teammate_vetted(P(fresh="undated")))
check("no verified_at is not", not KD.teammate_vetted(P(ev={k: v for k, v in EV.items() if k != "verified_at"})))
check("evidence for another link is not", not KD.teammate_vetted(P(url="https://example.test/ad/2")))
check("evidence under another teammate's name is not",
      not KD.teammate_vetted(dict(P(), radar_by=["dot"])))
check("verified before published is not", not KD.teammate_vetted(P(ev=dict(EV, verified_at=iso(NOW - 7200)))))
check("verified in the future is not", not KD.teammate_vetted(P(ev=dict(EV, verified_at=iso(NOW + 7200)))))
check("origin line has source + door", "example.test/ad/1" in KD._origin(P()) and "site messaging" in KD._origin(P()))
check("origin empty for social", KD._origin({"text": "x"}) == "")

def run(posts, scan_fails):
    calls = {"haiku": [], "sonnet": []}
    def brain(system, user, model):
        calls.setdefault(model, []).append(user)
        if model == "haiku":
            return None if scan_fails else [{"i": i + 1, "level": "none"} for i in range(user.count("POST "))]
        return []                                          # his full reading: no verdicts (nothing qualified)
    st = os.path.join(tempfile.mkdtemp(), "demand_test.json")
    R = KD.hunt(now=NOW, readers=[(lambda: list(posts), {"platform": "radar", "lang": "", "q": "radar"})], brain=brain,
                store=st, to_income=lambda *a: (None, "test", 0), tag="radar", context=lambda *a, **k: {})
    return R, calls, KD._j(st)

social = {"src": "demand_bsky", "url": "https://bsky.test/p/9", "text": "Merry Christmas all", "where": "bluesky", "who": "@s",
          "posted": NOW - 600, "q": "x", "lang": "en", "replies": 0, "channel": "bsky_reply"}
R, c, d = run([P()], scan_fails=True)
check("all vetted + scan failing: no cheap scan call, full read happens", not c["haiku"] and len(c["sonnet"]) >= 1)
check("full read sees the origin", any("picked as a buyer request" in u for u in c["sonnet"]))
R, c, d = run([P(), social], scan_fails=True)
check("mixed + scan failing: vetted still read in full", any("example.test/ad/1" in u for u in c["sonnet"]))
check("mixed + scan failing: raw post not in cheap scan of vetted", all("Cleaner" not in u for u in c["haiku"]))
check("mixed + scan failing: raw post NOT marked seen", "https://bsky.test/p/9" not in (d.get("leads") or {}))
R, c, d = run([P(), social], scan_fails=False)
check("mixed + scan ok: raw post scanned and stored", "https://bsky.test/p/9" in (d.get("leads") or {}))
check("mixed + scan ok: raw 'none' not read in full", all("Merry Christmas" not in u for u in c["sonnet"]))
R, c, d = run([P(url="https://example.test/ad/2")], scan_fails=False)
check("mismatched evidence goes through the cheap scan like any post", len(c["haiku"]) == 1)
print("%d/%d" % (ok, n)); sys.exit(0 if ok == n else 1)
