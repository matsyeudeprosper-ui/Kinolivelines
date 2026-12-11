"""op_states.py (12-11 scheduler step 2): every open job's operational state, why, and what wakes it. Read-only.
    python review/op_states.py          # table + counts; flags a job 'ready' for over 30 min (starved)"""
import collections, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "robots"))
import kino_missions as K
try:
    import kino_state as KS
except Exception:
    KS = None

now = time.time()
c = collections.Counter()
for m in K._load()["missions"]:
    o = K.op_state(m, now)
    c[o["state"]] += 1
    if o["state"] == "resolved":
        continue
    test = bool(KS and KS.is_test_uid(m.get("uid")))
    since = max([float(l.get("t") or 0) for l in m.get("log") or []] + [float(m.get("t") or 0)])
    starved = o["state"] == "ready" and now - max(since, float(m.get("next_t") or 0)) > 1800
    print("%-10s %-5s %-13s %-6s %s | wakes on: %s%s" % (
        m["id"], "test" if test else "real", o["state"],
        time.strftime("%H:%M", time.gmtime(o["until"])) if o["until"] else "", o["why"][:60], o["wake"],
        "  << READY >30 min" if starved else ""))
print(dict(c))
