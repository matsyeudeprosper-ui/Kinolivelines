"""test_body_guard.py (2026-12-07) - Kino's home short of memory: he makes room on his side, never touches what is not his,
tells the owner with numbers at most once per 3 h, and lifts the rest by himself when it eases. No real process is touched:
the reflex and the program list are replaced, the rest file goes to a temp folder."""
import os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "robots"))
import kino_care as KC, robot_warm as W

tmp = tempfile.mkdtemp()
KC.REST_FILE = W.REST_FILE = os.path.join(tmp, "rest.json")
KC._log = lambda *a: None
calls = []
KC.reflex_clean = lambda min_age=30, pressure=False: calls.append(pressure) or 0
told = []
KC.NOTIFY = told.append
G = [{"Name": "brave", "Count": 41, "MB": 7815}, {"Name": "claude", "Count": 21, "MB": 4222},
     {"Name": "WindowsTerminal", "Count": 1, "MB": 3797}, {"Name": "python", "Count": 17, "MB": 645}]
bad = 0
def ck(name, ok, got=""):
    global bad
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  got: %r" % (got,)))
    bad += 0 if ok else 1

t0 = time.time()
lv, did = KC.guard(t0, {"free_gb": 5.0, "commit": 0.72}, G)
ck("healthy machine: nothing done", lv is None and did == [] and not W.body_rest(), (lv, did))
lv, did = KC.guard(t0 + 60, {"free_gb": 1.9, "commit": 0.80}, G)
ck("tight: rests his own side and tells the owner", lv == "tight" and "rest" in did and "tell" in did and W.body_rest(), (lv, did))
ck("background thinking waits while resting", W.bg_paused())
ck("tight: he closes his own leftovers in pressure mode", calls == [True], calls)
ck("owner message names Brave and Terminal with numbers", told and "Brave" in told[0] and "7.6 GB" in told[0] and "Terminal" in told[0], told)
ck("he says he does not close the owner's programs", told and "don't close your programs" in told[0], told)
lv, did = KC.guard(t0 + 120, {"free_gb": 1.0, "commit": 0.96}, G)
ck("critical: no second message within 3 h", lv == "critical" and "tell" not in did and len(told) == 1, (did, len(told)))
lv, did = KC.guard(t0 + 300, {"free_gb": 6.0, "commit": 0.70}, G)
ck("eased but under 10 min: still resting", did == [] and W.body_rest(), did)
lv, did = KC.guard(t0 + 900, {"free_gb": 6.0, "commit": 0.70}, G)
ck("10 min fine: rest lifted by himself", did == ["recovered"] and not W.body_rest() and not W.bg_paused(), did)
lv, did = KC.guard(t0 + 4 * 3600, {"free_gb": 2.0, "commit": 0.70}, G)
ck("new episode after 3 h: tells again", "tell" in did and len(told) == 2, did)
W._TL.member = True
ck("a member's own turn is never paused", not W.bg_paused())
W._TL.member = False
print("RESULT", "OK" if not bad else "FAIL %d" % bad)
