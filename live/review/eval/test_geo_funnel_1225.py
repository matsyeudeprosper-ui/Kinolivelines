"""12-25 global matchmaking: geo funnel joins the search funnel and the match book per geography / source / local hour,
unknown bucket kept, skip reasons, match->send latency (never negative). Synthetic temp stores only."""
import os, sys, json, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_match as M
import kino_demand as KD

ok = fail = 0
def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond); fail += (not cond)

tmp = tempfile.mkdtemp()
now = time.time()
day = time.strftime("%Y-%m-%d", time.gmtime(now))
old = time.strftime("%Y-%m-%d", time.gmtime(now - 20 * 86400))
dem = os.path.join(tmp, "demand.json"); mat = os.path.join(tmp, "match.json")
json.dump({"leads": {}, "seen": {}, "rounds": [], "funnel": {
    day: {"demand_bsky|lang:ja|ja|10": [50, 5, 1], "demand_fedi|unknown|?|??": [30, 0, 0], "radar_muse|FR|fr|17": [4, 4, 2]},
    old: {"demand_bsky|lang:ja|ja|10": [999, 0, 0]}}}, open(dem, "w"))
base = M.load(os.path.join(tmp, "missing.json"))
base["profiles"] = {"d1": {"id": "d1", "side": "demand", "lang": "fr", "country": "FR"},
                    "d2": {"id": "d2", "side": "demand", "lang": ""},
                    "s1": {"id": "s1", "side": "supply", "lang": "fr"}}
base["matches"] = {
    "a": {"id": "a", "demand": "d1", "supply": "s1", "found": now - 900, "sent": now - 600, "replied": now - 300, "deal": "deal-x"},
    "b": {"id": "b", "demand": "d1", "supply": "s1", "found": now - 800, "skip": "no permitted door to either side yet"},
    "c": {"id": "c", "demand": "d2", "supply": "s1", "found": now - 100, "sent": now - 500},
    "z": {"id": "z", "demand": "d1", "supply": "s1", "found": now - 30 * 86400, "sent": now - 30 * 86400}}
json.dump(base, open(mat, "w"))
f = M.geo_funnel(mat, dem, now)
G = f["by_geography"]
check("search funnel read per geography (old days dropped)", G["lang:ja"]["read"] == 50)
check("unknown geography kept as its own bucket", f["unknown_geography_read"] == 30 and "unknown" in G)
check("country bucket joins search + matches", G["FR"]["read"] == 4 and G["FR"]["matches"] == 2)
check("sent / replied / deal counted", (G["FR"]["sent"], G["FR"]["replied"], G["FR"]["deals"]) == (1, 1, 1))
check("skip reason code kept", G["FR"]["skip_reasons"] == {"no permitted door to either side yet": 1})
check("match->send latency 300 s", G["FR"]["match_to_send_median_s"] == 300.0)
check("negative latency (found again after send) dropped", G["unknown"]["match_to_send_median_s"] is None and G["unknown"]["sent"] == 1)
check("matches outside the window ignored", G["FR"]["matches"] == 2)
check("by source and by local hour", f["by_source"]["radar_muse"]["qualified"] == 2 and f["by_local_hour"]["10"]["read"] == 50)
check("markets explored counts known geographies", f["markets_explored"] == 2)
check("spend gap reported, not guessed", any("spend" in g for g in f["gaps"]))
print("%d/%d PASS" % (ok, ok + fail)); sys.exit(1 if fail else 0)
