"""12-25 21:18 HOT checkpoint: a letter whose address is the door of a HOT request gives Dot HOT_WAIT_S, not WAIT_S.
Synthetic store + temp review file only."""
import os, sys, json, time, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_review as R, kino_match as M
n = [0]
def chk(c, w):
    n[0] += 1
    if not c:
        print("FAIL", w); sys.exit(1)
now = time.time()
st = {"profiles": {"d1": {"id": "d1", "side": "demand", "state": "open", "fresh": "hot", "first": now - 60},
                   "d2": {"id": "d2", "side": "demand", "state": "open", "fresh": "cold", "first": now - 60}},
      "matches": {"a": {"demand": "d1", "contact": "Hot@Example.test"}, "b": {"demand": "d2", "contact": "cold@example.test"}}}
chk(R._hot_to("hot@example.test", now, st) is True, "hot door found by address, case ignored")
chk(R._hot_to("cold@example.test", now, st) is False, "cold request -> normal wait")
chk(R._hot_to("x@example.test", now, {"profiles": None, "matches": 5}) is False, "bad store -> False (fail safe)")
tmp = os.path.join(tempfile.mkdtemp(), "rv.json")
R.LOG = os.path.join(tempfile.mkdtemp(), "review.log")   # never the live log
R.on = lambda: True
posted = []
g, w = R.gate("hot@example.test", "s", "b", "why", now=now, path=tmp, post=posted.append, fresh=True, hot=True)
chk(g == "held" and "2 min" in w and "up to 2 min" in posted[0]["body"], "hot: Dot told 2 min %s" % w)
g2, w2 = R.gate("c@example.test", "s", "b", "why", now=now, path=tmp, post=posted.append, fresh=True, hot=False)
chk("6 min" in w2, "normal letter keeps 6 min")
d = json.load(open(tmp, encoding="utf-8"))
it = [v for v in d["items"].values() if v["to"] == "hot@example.test"][0]
chk(it.get("wait") == R.HOT_WAIT_S, "wait stored on the item")
calls = []
R.answers = lambda repo=None: {}
R.claude_review = lambda *a, **k: calls.append(a[0]) or None
R.settle(now=now + R.HOT_WAIT_S + 1, path=tmp)
chk(calls == ["hot@example.test"], "after 2 min only the hot one goes to the Claude review %s" % calls)
chk(M.HOT_RECHECK_S <= 300, "hot recheck under 5 min")
print("ALL OK", n[0])
