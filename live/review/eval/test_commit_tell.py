"""2026-12-09: a 'tell' promise is judged by robot-test evidence only when a robot test was in the chat. Synthetic, temp ledger."""
import os, sys, tempfile, time, json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_commit as K

T = tempfile.mkdtemp(prefix="kctell_")
K.LEDGER = os.path.join(T, "commit.json")
import kino_missions as _KM             # 12-23 test isolation: the job book (promised_by / risk_tick) in temp, own lock
_KM.STORE, _KM.OUTBOX = os.path.join(T, "missions.json"), os.path.join(T, "outbox.json")
_KM._LK = __import__("kino_state").xlock("kctest_tell_m")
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
_s2 = {x["id"]: x for x in K._load()["items"]}["c2"]
chk(st["c2"] == "open" and _s2.get("stage") == "blocked",
    "a 'tell' made around a robot test, no result after due -> blocked, still owed (12-10: never broken untold)")
chk(st["c3"] == "kept", "a result after the promise -> kept")
# 2026-12-10: a 'tell' about his own work joins that job; a 'tell' about someone else's event stays his word (never a job)
K.LOG_DIR = T
_t = now - 600
json.dump({"items": [dict(item("kctest_tell_a", 4), what="tell you when your logo is online", t=_t, due=now + 3600),
                     dict(item("kctest_tell_a", 5), what="tell you when the supplier answers", t=_t, due=now + 3600)]},
          open(K.LEDGER, "w"))
AD = []
judge = lambda s, u: {"work": "logo" in u.split("THE MESSAGE")[0], "why": "test"}
admit = lambda uid, cid, what, **k: AD.append(what) or {"ok": True, "mid": "mkctesttell", "joined": True}
K._klog = lambda line: None
R = dict(K.link_words(now=now, ask=judge, admit=admit, limit=5))
L = {x["id"]: x for x in K._load()["items"]}
chk(R.get("c4") == "mkctesttell" and L["c4"]["status"] == "open" and (L["c4"].get("exec") or {}).get("id") == "mkctesttell"
    and AD == ["tell you when your logo is online"],
    "a 'tell' about his own work joins the job doing it")
chk(L["c5"]["status"] == "open" and L["c5"].get("link") == "not work" and R.get("c5") == "tell kept open",
    "a 'tell' about someone else's event stays his open word, never released, never a job")
chk(K.link_words(now=now + 4000, ask=judge, admit=admit, limit=5) == [], "and it is not read again")
chk(K.job_outcome("mkctesttell", "kept", "report in chat") == 1 and K._load()["items"][0]["status"] == "kept",
    "the job delivered -> the 'tell' promise kept")
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
