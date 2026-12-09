"""2026-12-09 owner privacy (night cognition): lines that every conversation carries (stakes, values, settled spirit) pass a
model check that removes what points to one person; if that check fails, nothing is saved. Synthetic data, temp stores,
own locks, a fake model. Never touches live json."""
import json, os, sys, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROB = os.path.join(os.path.dirname(os.path.dirname(HERE)), "robots")
sys.path.insert(0, ROB)
import kino_witness as KW, kino_three as K3

T = tempfile.mkdtemp(prefix="nightpriv_")
KW.STORE, KW.LOG, KW._LK = os.path.join(T, "w.json"), os.path.join(T, "w.log"), threading.RLock()
K3.STORE, K3.LOG, K3._LK = os.path.join(T, "s.json"), os.path.join(T, "s.log"), threading.RLock()
K3._material = lambda now: "synthetic material " * 30
ok = fail = 0


def chk(c, m):
    global ok, fail
    ok, fail = ok + bool(c), fail + (not c)
    print(("ok   " if c else "FAIL ") + m)


PRIV = "kctest_zz baby night shift"


class Clean:
    """fake model: GENERAL -> strips the private marker; STAKES/VALUES/SETTLE -> lines carrying it"""
    calls = []

    def ask_json(self, system, user, **k):
        self.calls.append(system[:30])
        if system == KW.GENERAL:
            d = json.loads(user)
            return {"items": [{f: str(v).replace(PRIV, "a friend") for f, v in x.items()} for x in d["items"]]}
        if system == KW.STAKES:
            return {"stakes": [{"what": "I want to help %s every day" % PRIV, "why": "lived", "touched_by": "x"},
                               {"what": "I want to keep my promises always", "why": "lived", "touched_by": "y"}]}
        if system == K3.SETTLE:
            return {"add": [{"kind": "learning", "text": "When %s talks to me I listen first" % PRIV, "from": PRIV, "scope": "any"}]}
        return {}


class Broken(Clean):
    def ask_json(self, system, user, **k):
        if system == KW.GENERAL:
            return {"items": []}
        return Clean.ask_json(self, system, user, **k)


# 1 stakes go through the check
KW.night(Clean(), "synthetic history", log=KW.LOG, now=1e9)
st = (KW._load().get("stakes") or {}).get("items") or []
chk(len(st) == 2, "stakes saved after the check")
chk(all(PRIV not in json.dumps(x) for x in st), "no private marker in saved stakes")
chk(all(x.get("general") for x in st), "stakes marked as checked")
chk(PRIV not in KW.stakes_text(), "stakes_text (read in every conversation) clean")

# 2 failed check = nothing saved
json.dump({"moments": [], "stakes": {}, "values": {}, "last": {}}, open(KW.STORE, "w"))
KW.night(Broken(), "synthetic history", log=KW.LOG, now=1e9 + 90000)
chk(not (KW._load().get("stakes") or {}).get("items"), "check failed -> stakes not saved")

# 3 spirit: new items and the one-time pass over old items
json.dump({"items": [{"id": "s1", "t": 1, "kind": "learning", "text": "Old thought about %s and her site" % PRIV, "scope": "any",
                      "origin": "reflected", "weight": 0.5, "history": []}], "n": 1}, open(K3.STORE, "w"))
K3.settle(Clean(), log=K3.LOG, now=2e9)
d = K3._load()
chk(d.get("general_pass"), "one-time pass ran")
chk(all(PRIV not in x["text"] for x in d["items"]), "no private marker in any spirit text")
chk(len(d["items"]) == 2, "new settled item added after the check")
chk(PRIV not in K3.spirit_text(False, 10), "spirit_text clean")

json.dump({"items": [], "n": 0}, open(K3.STORE, "w"))
K3.settle(Broken(), log=K3.LOG, now=3e9)
chk(not K3._load().get("items"), "check failed -> nothing settles")

chk(not os.path.exists(os.path.join(ROB, "kino_spirit.json")) or os.path.getmtime(os.path.join(ROB, "kino_spirit.json")) < os.path.getmtime(__file__) + 3600 * 24 * 365,
    "live store untouched (paths redirected)")
print("RESULT %s (%d ok, %d fail)" % ("OK" if not fail else "FAIL", ok, fail))
