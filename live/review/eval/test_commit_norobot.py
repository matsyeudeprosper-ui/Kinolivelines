# 2026-12-10: a "test" promise in a chat with no trading robot is never judged by robot evidence (synthetic, temp ledger)
import os, sys, tempfile, time, json, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_commit as K
T = tempfile.mkdtemp()
K.LEDGER = os.path.join(T, "commit.json")
K._LOCK = threading.Lock()
import kino_missions as _KM             # 12-23 test isolation: the job book (promised_by / risk_tick) in temp, own lock
_KM.STORE, _KM.OUTBOX = os.path.join(T, "missions.json"), os.path.join(T, "outbox.json")
_KM._LK = __import__("kino_state").xlock("kctest_norobot_m")
now = time.time()
def item(cid, n):
    return {"id": "c%d" % n, "uid": "kctest_nr", "cid": cid, "t": now - 600, "what": "lancer le test", "kind": "test",
            "due": now - 300, "status": "open", "src": "text", "said": "", "tries": 0}
json.dump({"items": [item("kctest_nr_flat", 1), item("kctest_nr_robot", 2)], "n": 2}, open(K.LEDGER, "w"))
calls = []
chats = {"kctest_nr_flat": {"msgs": []}, "kctest_nr_robot": {"robot": {"market": "BTCUSD"}, "msgs": []}}
H = {"chat": lambda c: chats[c], "act_test": lambda c, u: calls.append(c) or "ok", "build": lambda c, u: "ok",
     "building": lambda c: False, "event": lambda *a: calls.append(("event",) + a)}
K.tick(H)
d = json.load(open(K.LEDGER))
I = {x["cid"]: x for x in d["items"]}
ok = bad = 0
def chk(n, c):
    global ok, bad
    if c: ok += 1
    else: bad += 1; print("FAIL", n)
chk("no-robot chat: re-kinded to other", I["kctest_nr_flat"]["kind"] == "other" and I["kctest_nr_flat"]["status"] == "open")
chk("no-robot chat: due pushed >= 12 h after promise", I["kctest_nr_flat"]["due"] >= now - 600 + 12 * 3600 - 1)
chk("no-robot chat: no test launched", "kctest_nr_flat" not in calls)
chk("robot chat: still tried as a test", "kctest_nr_robot" in calls and I["kctest_nr_robot"]["kind"] == "test")
chk("no 'not kept' event", not any(isinstance(c, tuple) for c in calls))
print("RESULT %s (%d ok, %d fail)" % ("OK" if not bad else "FAIL", ok, bad))
