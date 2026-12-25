"""12-25: teammate-verified radar requests skip only the cheap pre-scan (synthetic data, no live store)."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "robots"))
import kino_demand as KD

EV = {"source_url": "https://example.test/ad/1", "published_at": "2026-12-24T16:50:00+01:00",
      "verified_at": "2026-12-24T17:08:00+01:00", "permitted_contact": "site messaging"}

def P(**k):
    p = {"url": "https://example.test/ad/1", "text": "Cleaner 2h a week", "where": "web", "fresh": "hot",
         "radar_by": ["muse"], "radar_evidence": {"muse": dict(EV)}}
    p.update(k)
    return p

ok = 0
def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond)

check("verified recent radar lead is vetted", KD.teammate_vetted(P()))
check("social post (no radar) is not", not KD.teammate_vetted({"text": "x", "fresh": "hot"}))
check("old radar lead is not", not KD.teammate_vetted(P(fresh="old")))
check("undated radar lead is not", not KD.teammate_vetted(P(fresh="undated")))
check("no verified_at is not", not KD.teammate_vetted(P(radar_evidence={"muse": {k: v for k, v in EV.items() if k != "verified_at"}})))
check("origin line has source + door", "example.test/ad/1" in KD._origin(P()) and "site messaging" in KD._origin(P()))
check("origin empty for social", KD._origin({"text": "x"}) == "")
seen = {}
def brain(system, user, model):
    seen[model] = user
    if model == "haiku":
        return [{"i": 1, "level": "none"}, {"i": 2, "level": "none"}]
    return []
fresh = [P(), {"url": "u2", "text": "Merry Christmas", "where": "bluesky", "fresh": "hot"}]
sv = KD.scan(fresh, brain)
maybe = [p for k, p in enumerate(fresh) if (str((sv.get(k + 1) or {}).get("level")) in ("help", "pay")
         and not (sv.get(k + 1) or {}).get("seller")) or KD.teammate_vetted(p)]
check("only the vetted lead reaches the full read", [p["url"] for p in maybe] == ["https://example.test/ad/1"])
KD.qualify(maybe, brain) if hasattr(KD, "_catalogue") else None
check("full read sees the origin", "picked as a buyer request" in seen.get("sonnet", ""))
print("%d/9" % ok); sys.exit(0 if ok == 9 else 1)
