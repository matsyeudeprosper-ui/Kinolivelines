"""12-11 (bug_fix t5 audit): a refused model call must not be read as "a new job". Synthetic: temp store, own lock.
    python -X utf8 review/commitment/test_dup_guard.py
"""
import os, sys, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_missions as KM, robot_warm as RW
D = tempfile.mkdtemp(prefix="dupg_")
KM.STORE = os.path.join(D, "mis.json")
KM._LK = threading.RLock()
KM.feedback = lambda uid, text: None
OK = True
def check(n, c):
    global OK
    OK = OK and bool(c)
    print(("PASS " if c else "FAIL ") + n)
mid = KM.create("kctestsynth1", "c1", "fix the invoice script", name="Synth", lang="en")
check("job created in temp store", mid)
RW.ask_text = lambda *a, **k: ""                       # the refused call
i = {}
check("refused call -> None", KM.which_job("kctestsynth1", "c1", "run the test too", info=i) is None)
check("refused call -> marked unknown", i.get("unknown"))
RW.ask_text = lambda *a, **k: '{"id": null, "widens": "", "kind": "scope"}'
i = {}
check("real 'no match' -> not unknown", KM.which_job("kctestsynth1", "c1", "a logo", info=i) is None and not i.get("unknown"))
RW.ask_text = lambda *a, **k: '{"id": "%s", "widens": "", "kind": "scope"}' % mid
check("match -> the job", KM.which_job("kctestsynth1", "c1", "run the test too") == mid)
print("ALL PASS" if OK else "SOME FAILED")
