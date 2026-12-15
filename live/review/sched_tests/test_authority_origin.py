"""12-15: a client's own ask, written hours before Kino (down all night) opened the mission, backs a PUBLISH of that very
change - never money, contact or sharing. Isolated: temp store, stub mission / chat / reader, synthetic ids."""
import os, sys, tempfile, time
sys.path.insert(0, r'C:\Projects\KinoliveLines\live\robots')
import kino_authority as A
F = []


def chk(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        F.append(name)


d = tempfile.mkdtemp()
A.STORE, A.AUDIT = os.path.join(d, "a.json"), os.path.join(d, "a.jsonl")
import threading
A._LK = threading.RLock()
now = time.time()
MIS = {"mX": {"id": "mX", "uid": "kctest_u1", "cid": "c1", "t": now, "status": "open", "what": "change the price on her page"}}
A.MISSION = lambda s: MIS.get(str(s))
AGE = {"v": 6 * 3600}
A.CHAT_HAS = lambda uid, cid, q: {"t": now - AGE["v"], "text": q, "before": ""}
SEEN = {}


def judge(ask):
    SEEN.update(ask)
    return {"about_this_mission": True, "acts": ["publish", "purchase"], "amount_eur": 50, "counterpart_ok": True,
            "counterpart_open": True, "fields": [], "hours": None, "why": "her own ask"}


A.JUDGE = judge
r = A.grant("mX", "kctest_u1", "c1", ["publish"], "update my prices please", counterpart="her site")
chk("a 6 h old own ask backs a publish", r.startswith("ok"))
chk("the reader is told how old it is", SEEN.get("their_message_written_hours_before_the_mission_was_opened") == 6.0)
r = A.grant("mX", "kctest_u1", "c1", ["purchase"], "buy it", max_eur=20, counterpart="shop")
chk("a 6 h old message never backs a purchase", r.startswith("refused") and "before this mission" in r)
AGE["v"] = 50 * 3600
r = A.grant("mX", "kctest_u1", "c1", ["publish"], "old ask", counterpart="her site")
chk("older than 48 h is refused", r.startswith("refused") and "before this mission" in r)
AGE["v"] = 600
SEEN.clear()
r = A.grant("mX", "kctest_u1", "c1", ["publish"], "fresh ask", counterpart="her site")
chk("a fresh ask works as before, no age note", r.startswith("ok") and "their_message_written_hours_before_the_mission_was_opened" not in SEEN)
print("ALL OK" if not F else "FAILED: %s" % F)
sys.exit(1 if F else 0)
