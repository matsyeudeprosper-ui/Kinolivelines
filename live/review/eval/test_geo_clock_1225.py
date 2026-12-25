"""12-25 global matchmaking: local clocks (IANA zones, DST) steer the search; exploration floor; learned per local hour;
durable funnel with an unknown bucket. Synthetic data only - no store is read or written."""
import os, sys, random, calendar
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_geo as G
import kino_demand as KD

ok = fail = 0
def check(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond); fail += (not cond)
T = lambda *a: calendar.timegm(a + (0,) * (6 - len(a)))

# US DST starts 2026-03-08 07:00 UTC
check("DST: New York 12:30 UTC = 07 h the day before the change", G.local_hour("America/New_York", T(2026, 3, 7, 12, 30)) == 7)
check("DST: New York 12:30 UTC = 08 h after the change", G.local_hour("America/New_York", T(2026, 3, 8, 12, 30)) == 8)
check("southern DST: Sydney is UTC+11 in January", G.local_hour("Australia/Sydney", T(2026, 1, 15, 0)) == 11)
check("EU DST ends 10-25: Paris 12:00 UTC = 14 h before, 13 h after",
      G.local_hour("Europe/Paris", T(2026, 10, 24, 12)) == 14 and G.local_hour("Europe/Paris", T(2026, 10, 26, 12)) == 13)
check("Japanese awake at 01:00 UTC (10 h Tokyo)", G.awake("ja", "", T(2026, 12, 25, 1)) == 1.0)
check("Japanese asleep at 16:00 UTC (01 h Tokyo)", G.awake("ja", "", T(2026, 12, 25, 16)) == 0.0)
check("country wins over language (en + JP -> Tokyo)", G.main_zone("en", "JP") == "Asia/Tokyo")
check("unknown geography: awake None, key 'unknown'", G.awake("xx", "", 0) is None and G.geo_key("xx", "") == "unknown")
check("unknown geography is never starved (weight 1.0)", KD.clock_weight("xx", {}, "bluesky", T(2026, 12, 25, 16)) == 1.0)
w_sleep = KD.clock_weight("ja", {}, "bluesky", T(2026, 12, 25, 16))
check("sleeping market keeps the exploration floor", abs(w_sleep - KD.AWAKE_FLOOR) < 1e-9)
M = {"bluesky|ja": {"read": 400, "qualified": 4, "lh": {"01": [40, 10]}}}
check("observed demand at that local hour beats the clock prior",
      KD.clock_weight("ja", M, "bluesky", T(2026, 12, 25, 16)) > w_sleep)
plan = [{"platform": "bluesky", "lang": "ja", "q": "ja q"}, {"platform": "bluesky", "lang": "en", "q": "en q"}]
now = T(2026, 12, 25, 16)
d = {"qstats": {KD._qid(p): {"last": now - 3 * 3600} for p in plan}, "markets": {}}
check("16:00 UTC: an English search goes before a Japanese one",
      KD.pick_queries(plan, d, now, n=2, rnd=random.Random(1))[0]["lang"] == "en")
check("01:00 UTC: the Japanese one goes first",
      KD.pick_queries(plan, d, T(2026, 12, 25, 1), n=2, rnd=random.Random(1))[0]["lang"] == "ja")
dd = {}
lh = KD.funnel_add(dd, {"src": "demand_bsky", "lang": "", "scan": "pay", "qualified": True}, now)
k = list(dd["funnel"]["2026-12-25"])[0]
check("funnel: no language/country -> unknown bucket, hour '??'", k == "demand_bsky|unknown|?|??" and lh == "??")
check("funnel counts read/maybe/qualified", dd["funnel"]["2026-12-25"][k] == [1, 1, 1])
KD.funnel_add(dd, {"src": "radar_muse", "lang": "fr", "country": "FR"}, now)
check("funnel: country key + local hour (17 h Paris)", "radar_muse|FR|fr|17" in dd["funnel"]["2026-12-25"])
for i in range(20):
    KD.funnel_add(dd, {"src": "x", "lang": "en"}, now + i * 86400)
check("funnel keeps 14 days", len(dd["funnel"]) == KD.FUNNEL_DAYS)
print("%d/%d PASS" % (ok, ok + fail)); sys.exit(1 if fail else 0)
