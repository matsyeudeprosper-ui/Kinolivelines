"""12-24: an [apply] first contact has one owner - its own agenda session; other sittings see it as handled there.
Synthetic rows only (no live store read)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_agenda as A
ok = fail = 0
def check(name, c):
    global ok, fail
    print(("ok   " if c else "FAIL ") + name); ok, fail = ok + bool(c), fail + (not c)
rows = [{"kind": "apply", "what": "a stranger's request", "why": "fits", "next": "reply under their post", "key": "k1"},
        {"kind": "customer", "what": "a client wrote", "why": "waiting", "next": "answer their letter", "key": "k2"}]
A.items = lambda now=None: (rows, [])
A._tries = lambda: {}
b = A.block()
check("the apply row's send step is not shown to other sittings", "reply under their post" not in b)
check("it says which session owns it", "only the agenda session made for this item" in b)
check("other kinds keep their next step", "answer their letter" in b)
print("%d ok, %d failed" % (ok, fail))
