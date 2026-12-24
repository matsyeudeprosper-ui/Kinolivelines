"""coordination state: a save never shrinks 'seen', keeps keys another process wrote (synthetic, temp file)"""
import os, sys, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_coordination as KC
KC.STATE = os.path.join(tempfile.mkdtemp(), "state.json")
ok = 0
def check(n, c):
    global ok
    print(("ok   " if c else "FAIL ") + n); ok += bool(c)
    if not c: sys.exit(1)
KC._save({"seen": ["a%d" % i for i in range(300)], "deleg_sig": "x"})
KC._save({"seen": ["new1"]})                       # a writer that read an empty state
st = KC._state()
check("old seen kept", len(st["seen"]) == 301 and "a5" in st["seen"] and st["seen"][-1] == "new1")
check("other key kept", st.get("deleg_sig") == "x")
KC._save({"seen": ["a1", "a2"], "pub_sig": 3})
st = KC._state()
check("no duplicates", len(st["seen"]) == len(set(st["seen"])) == 301 and st["pub_sig"] == 3)
KC._save({"seen": ["b%d" % i for i in range(4000)]})
check("cap 3000", len(KC._state()["seen"]) == 3000)
check("no tmp left", not [f for f in os.listdir(os.path.dirname(KC.STATE)) if f.endswith(".tmp")])
os.remove(KC.STATE)
check("missing file = empty", KC._state() == {})
print("%d/6" % ok)
