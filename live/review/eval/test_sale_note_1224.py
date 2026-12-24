# 12-24: their public post noted again is not "they answered him" (synthetic store only)
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_commerce as K
P = os.path.join(tempfile.mkdtemp(), "commerce.json")
ok = bad = 0
def check(name, cond):
    global ok, bad
    print(("ok   " if cond else "FAIL ") + name)
    ok, bad = ok + bool(cond), bad + (not cond)
NOW = time.time()
key = "bluesky:@synth.example"
for i in range(3):                                     # three tries, each noting their post again
    K.note(key, "bluesky", "them", "I need a tax adviser", t=NOW - 7200, path=P, ref="at://synth/1")
    K.note(key, "bluesky", "kino", "Hi, I can help (%d)" % i, t=NOW + i * 60, path=P, ref="at://synth/1")
    K.note(key, "bluesky", "them", "I need a tax adviser", t=NOW + i * 60 + 5, path=P, ref="at://synth/1")
p = K.load(P)["people"][key]
check("their post kept once", sum(1 for x in p["lines"] if x["who"] == "them") == 1)
check("not counted as a reply", not K._replied(p))
K.note(key, "bluesky", "them", "Yes please, what do you need?", t=NOW + 600, path=P, ref="at://synth/1")
check("a real new answer counts", K._replied(K.load(P)["people"][key]))
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots", "kino_friends.py"), encoding="utf-8").read()
gate = src.split("def first(", 1)[1].split("\ndef ", 1)[0]
check("the send gate no longer writes the sale record", "KCo.note(" not in gate)
print("%d ok, %d failed" % (ok, bad))
