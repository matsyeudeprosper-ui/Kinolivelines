"""12-25 Dot a82985: after a HOLD, the same words never go on his decision alone - they need a fresh PASS.
REVISE + unchanged text stays his call (advice on words). Synthetic temp review file only, no real send."""
import os, sys, json, time, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_review as R
n = [0]
def chk(c, w):
    n[0] += 1
    if not c:
        print("FAIL", w); sys.exit(1)
R.on = lambda: True
R._log = lambda *a, **k: None
R._case = lambda *a, **k: None
R.record = lambda *a, **k: ""
R.lessons = lambda *a, **k: ""
R.answers = lambda repo=None: {}

def run(first, second, decide):
    tmp = os.path.join(tempfile.mkdtemp(), "rv.json")
    now = time.time()
    R.gate("p@example.test", "Hello", "Body text", "why", now=now, path=tmp, post=lambda m: None, fresh=True, hot=False)
    seq = [first, second]
    R.claude_review = lambda *a, **k: ({"by": "claude", "verdict": seq.pop(0), "text": "notes"} if seq else None)
    sent = []
    R.settle(now=now + R.WAIT_S + 1, path=tmp, ask=lambda *a, **k: decide,
             send=lambda *a, **k: sent.append(a) or {"sent": True})
    d = json.load(open(tmp, encoding="utf-8"))
    return sent, [v["state"] for v in d["items"].values()], seq

same = {"action": "send", "why": "fine as is"}
s, st, left = run("hold", "hold", same)
chk(s == [] and "dropped" in st, "HOLD + same words + second HOLD -> not sent, dropped %s" % st)
s, st, left = run("hold", "revise", same)
chk(s == [] and "dropped" in st, "HOLD + same words + REVISE -> not sent")
s, st, left = run("hold", "pass", same)
chk(len(s) == 1 and left == [], "HOLD + same words + fresh PASS -> sent once")
s, st, left = run("revise", "pass", same)
chk(len(s) == 1 and left == ["pass"], "REVISE + same words -> his call, no second review")
s, st, left = run("hold", None, same)
chk(s == [], "HOLD + reviewer out -> not sent")
s, st, left = run("hold", "pass", {"action": "drop", "why": "no"})
chk(s == [] and "dropped" in st, "drop stays drop")
print("ALL OK", n[0])
