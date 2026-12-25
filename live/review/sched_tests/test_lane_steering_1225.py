import sys, random
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "..", "robots"))
import kino_demand as KD
import tempfile as _tf, os as _os
KD.LOG = _os.path.join(_tf.mkdtemp(), "demand.log")   # never write the live log
fails=[]
def ok(c,m):
    print(("ok   " if c else "FAIL ")+m); c or fails.append(m)
ok(abs(KD.provider_share({}) - KD.PROVIDER_SHARE) < 0.01, "no evidence -> the owner's 40%")
hi = {"lanes": {"for": {"runs": 200, "maybe": 40}, "own": {"runs": 200, "maybe": 4}}}
lo = {"lanes": {"for": {"runs": 200, "maybe": 0}, "own": {"runs": 200, "maybe": 30}}}
ok(KD.provider_share(hi) == KD.SHARE_MAX, "provider lane yields more -> share rises (capped 65%%) %s" % KD.provider_share(hi))
ok(KD.provider_share(lo) == KD.SHARE_MIN, "provider lane yields nothing -> share falls (floor 15%%) %s" % KD.provider_share(lo))
mid = {"lanes": {"for": {"runs": 20, "maybe": 2}, "own": {"runs": 20, "maybe": 1}}}
ok(KD.PROVIDER_SHARE < KD.provider_share(mid) < KD.SHARE_MAX, "small evidence moves it a little %s" % KD.provider_share(mid))
# remote ignores the clock
now = 1798200000.0
plan = [{"platform": "bluesky", "lang": "ja", "q": "a", "reach": "remote"}, {"platform": "bluesky", "lang": "ja", "q": "b", "reach": "local"}]
d = {"qstats": {KD._qid(plan[0]): {"last": now - 7200}, KD._qid(plan[1]): {"last": now - 7200}}}
cw = KD.clock_weight("ja", {}, "bluesky", now)
r = KD.pick_queries(plan, d, now, n=2, rnd=random.Random(1))
ok(len(r) == 2, "both picked")
ok(KD._clean_plan([{"platform": "bluesky", "lang": "en", "q": "x", "reach": "remote"}])[0].get("reach") == "remote", "reach kept by plan cleaning")
ok(KD._clean_plan([{"platform": "bluesky", "lang": "en", "q": "y", "reach": "moon"}])[0].get("reach") is None, "unknown reach dropped")
# score check: remote must not be multiplied by the clock weight
import types
sc = {}
orig = KD.clock_weight
KD.clock_weight = lambda *a, **k: 0.35
r = KD.pick_queries(plan, d, now, n=1, rnd=random.Random(1))
KD.clock_weight = orig
ok(r[0]["q"] == "a", "asleep market: the remote search still ranks first, the local one waits")
print("ALL OK" if not fails else "FAILED %d" % len(fails))
