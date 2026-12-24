"""2026-12-24: background embeds go in pieces of BG_CHUNK; urgent and small calls go whole. No live model is called."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_recall as R
calls = []
R._ollama1 = lambda t, to, keys=None: calls.append((list(t), list(keys or []))) or [[float(len(x))] for x in t]
ok = fail = 0
def check(n, c):
    global ok, fail
    ok, fail = ok + bool(c), fail + (not c)
    if not c: print("FAIL", n)
T = ["a", "bb", "ccc", "dddd", "e", "ff", "g", "hh", "iii"]
R._urgent = lambda: False
E = R._ollama(T, 30, keys=["k%d" % i for i in range(9)])
check("bg split in 3", len(calls) == 3 and [len(c[0]) for c in calls] == [4, 4, 1])
check("order kept", E == [[float(len(x))] for x in T])
check("keys follow", calls[2][1] == ["k8"])
calls.clear(); R._urgent = lambda: True
R._ollama(T, 30)
check("urgent whole", len(calls) == 1 and len(calls[0][0]) == 9)
calls.clear(); R._urgent = lambda: False
R._ollama(T[:3], 30)
check("small whole", len(calls) == 1)
R._ollama1 = lambda t, to, keys=None: None
check("failed piece -> None", R._ollama(T, 30) is None)
print("%d/%d" % (ok, ok + fail)); sys.exit(1 if fail else 0)
