"""test_wake_room.py (2026-12-11, owner point 6) - several waiting jobs wake at once: their holds come back only through the
capacity check, earliest deadline first, paid before free; what does not fit stays without room ("squeezed").
Offline, synthetic holds, temp stores, own lock."""
import json, os, sys, tempfile, time, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_spend_guard as G

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
G.HERE, G.STATE, G.CFG = d, os.path.join(d, "g.json"), os.path.join(d, "cfg.json")
for n in ("LIMITS_FILE", "RES_FILE", "CAP_FILE", "SHADOW_LOG", "COSTS"):
    setattr(G, n, None)
G._lock = lambda: G._LOCAL
sys.modules["kino_commit"] = types.SimpleNamespace(owed_steps=lambda: 0)
NOW = time.time()
json.dump({"ceilings": {"total_usd_day": 80.0}, "capacity_mode": "on", "capacity": {"learn_every_s": 10 ** 7}}, open(G.CFG, "w"))
G._LEARN["mem"] = None
json.dump({"t": NOW, "5h": 20.0, "24h": 100.0, "7d": 600.0, "runaway": 150.0, "normal_24h": 50.0, "u7_at": 0.0, "n": {}, "src": {}},
          open(G._f("CAP_FILE"), "w"))
C = G.capcfg()
cap1 = 100.0 * (1 - float(C["margin"])) * float(C["mission_share"])       # the room of one day
dl = NOW + 6 * 3600

# one job running holds 40% of the day's room; three paid jobs wait, each 40% when awake
ok, _ = G.mission_reserve("run", exec_usd=cap1 * 0.4 / 1.3, deadline=dl, recovery=0.3)
W = []
for k, h in (("w_late", 5), ("w_soon", 2), ("w_mid", 3)):                # each accepted, then waits on its person
    G.mission_reserve(k, exec_usd=cap1 * 0.4 / 1.3, deadline=NOW + h * 3600, recovery=0.3)
    W.append(k)
    G.set_paused(W)
held = sum(G._remaining(r) for r in G._miss_load()["m"].values())
check("waiting jobs hold nothing", abs(held - cap1 * 0.4) < 0.01)

G.set_paused([])                                                           # all three wake in the same minute
M = G._miss_load()["m"]
check("the earliest deadline gets its room back", not M["w_soon"].get("paused"))
check("the others do not fit and stay without room", M["w_mid"].get("paused") and M["w_late"].get("paused"))
check("they are marked squeezed with the reason", "no room to wake" in (G.squeezed("w_mid") or ""))
held = sum(G._remaining(r) for r in M.values())
check("never more held than the room", held <= cap1 + 0.01)
check("the running job keeps its room", abs(G._remaining(M["run"]) - cap1 * 0.4) < 0.01)

G.mission_release("run")                                                   # the running job ends: room frees
G.set_paused([])
M = G._miss_load()["m"]
check("when room frees, the next deadline wakes", not M["w_mid"].get("paused") and G.squeezed("w_mid") is None)
check("still never over the room", sum(G._remaining(r) for r in M.values()) <= cap1 + 0.01)

G.set_paused(["w_late"])                                                   # back to waiting: squeezed mark cleared
check("waiting again clears the squeezed mark", G._miss_load()["m"]["w_late"].get("squeezed") is None)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
