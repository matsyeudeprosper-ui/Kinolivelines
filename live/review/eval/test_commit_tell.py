"""2026-12-09: a 'tell' promise is judged by robot-test evidence only when a robot test was in the chat. Synthetic, temp ledger."""
import os, sys, tempfile, time, json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_commit as K

T = tempfile.mkdtemp(prefix="kctell_")
K.LEDGER = os.path.join(T, "commit.json")
json.dump({"items": []}, open(K.LEDGER, "w"))
K.lapse = lambda: 0
K.risk_tick = lambda H, now=None: None
K._link_bg = lambda: None
ok = fail = 0


def chk(c, m):
    global ok, fail
    ok, fail = ok + bool(c), fail + (not c)
    print(("ok   " if c else "FAIL ") + m)


now = time.time()
CH = {"kctest_tell_a": {"msgs": [{"role": "ai", "t": now - 7200, "text": "x"}]},                       # a site chat, no robot
      "kctest_tell_b": {"msgs": [], "test": {"state": "done", "at": now - 7000}},                     # a robot test was here
      "kctest_tell_c": {"msgs": [{"role": "result", "t": now - 100}]}}


def item(cid, i):
    return {"id": "c%d" % i, "uid": "kctest_tell", "cid": cid, "what": "tell when ready", "kind": "tell", "status": "open",
            "t": now - 7200, "due": now - 60, "tries": 0}


json.dump({"items": [item("kctest_tell_a", 1), item("kctest_tell_b", 2), item("kctest_tell_c", 3)]}, open(K.LEDGER, "w"))
H = {"chat": lambda cid: CH.get(cid), "event": lambda *a: None, "building": lambda cid: False,
     "act_test": lambda *a: None, "build": lambda *a: None}
K.tick(H)
st = {x["id"]: x["status"] for x in K._load()["items"]}
chk(st["c1"] == "open", "a non-robot 'tell' past due is NOT marked broken by the robot rule (left to the work link / lapse)")
chk(st["c2"] == "broken", "a 'tell' made around a robot test, no result after due -> broken as before")
chk(st["c3"] == "kept", "a result after the promise -> kept")
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
