"""Synthetic checks of the 12-11 commitment rules - temp stores, own lock, synthetic ids only, no model calls.
    python test_commitment.py
"""
import json, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "robots")))
import kino_missions as KM
import kino_spend_guard as SG

TMP = tempfile.mkdtemp(prefix="commit_")
KM.STORE = os.path.join(TMP, "missions.json")
KM._LK = threading.RLock()
KM.quick_on = lambda: False
KM.feedback = lambda *a, **k: None
KM.CONFIG = os.path.join(TMP, "cfg.json")
json.dump({}, open(KM.CONFIG, "w"))
now = time.time()
R = []


def ok(name, cond, detail=""):
    R.append(cond)
    print("PASS" if cond else "FAIL", name, detail)


def mission(mid, **kw):
    m = {"id": mid, "uid": "synthuser1", "status": "open", "title": "synthetic", "what": "synthetic", "log": [],
         "next_t": now - 10, "t": now - 3600}
    m.update(kw)
    return m


json.dump({"missions": [mission("mS1"), mission("mS2", status="waiting")]}, open(KM.STORE, "w"))

# A: an accepted free job is never held back by the shared free-help budget
KM.gw_free = lambda m: True
KM.gw_pause_state = lambda now=None: {"until": now + 7200 if now else time.time() + 7200, "why": "synthetic: budget used"}
D = [m for m in KM._load()["missions"] if m["id"] == "mS1"]
ok("A accepted free job stays due when goodwill is used", [m["id"] for m in KM.gw_hold_back(D)] == ["mS1"])
json.dump({"goodwill_pause_accepted": "on"}, open(KM.CONFIG, "w"))
ok("A old rule still reachable by switch", KM.gw_hold_back(D) == [])
json.dump({}, open(KM.CONFIG, "w"))

# C: waiting on the person -> no short self-wake
KM.update("mS2", note="synthetic: still waiting on their choice", status="waiting", next_h=0.5)
m = [x for x in KM._load()["missions"] if x["id"] == "mS2"][0]
ok("C waiting job sleeps >= 12 h unless they write", m["next_t"] >= now + 11.9 * 3600, "%.1f h" % ((m["next_t"] - now) / 3600))
KM.update("mS1", note="synthetic: working", status="open", next_h=0.5)
m = [x for x in KM._load()["missions"] if x["id"] == "mS1"][0]
ok("C an active job keeps its own short time", m["next_t"] < now + 3600, "%.2f h" % ((m["next_t"] - now) / 3600))

# B: a waking accepted free job is weighed against the whole mission room, not its pool slice
C = SG.capcfg()
room = float(SG.learned()["24h"]) * (1 - float(C["margin"])) * float(C["mission_share"])
d = {"m": {"mF": {"payer": "plan", "paid": False, "who": "synthguest", "total": room * 0.3, "consumed": 0, "paused": True},
           "mP": {"payer": "plan", "paid": True, "who": "synthpayer", "total": room * 0.5, "consumed": 0}}}
ok("B free job wakes when the mission room holds it", SG._wake_room_core(d, "mF", d["m"]["mF"], now, C) is None)
d["m"]["mP"]["total"] = room * 0.9
ok("B paid holds still protected (no room -> refused)", SG._wake_room_core(d, "mF", d["m"]["mF"], now, C) is not None)

print("ALL PASS" if all(R) else "SOME FAILED (%d/%d)" % (R.count(False), len(R)))
