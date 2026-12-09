"""test_rolling_guard.py (2026-12-09, Operation First Revenue #2) - offline, temp state, own lock, no model, no network.
The spend guard counts the LAST 24 HOURS: room comes back hour by hour (work does not wait for midnight), the ceiling is
never raised, and spending around midnight cannot pass two ceilings."""
import json, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "robots"))
import kino_spend_guard as G

OK = FAIL = 0


def check(name, cond):
    global OK, FAIL
    OK, FAIL = OK + bool(cond), FAIL + (not cond)
    print(("  ok    " if cond else "  FAIL  ") + name)


d = tempfile.mkdtemp()
G.STATE = os.path.join(d, "g.json")
G.HERE = d                                   # _rebuild reads d/brain_costs.jsonl (absent -> empty)
G._lock = lambda: G._LOCAL                   # own lock, never the live one
CAPS = {"cash_usd_day": 2.0, "total_usd_day": 30.0, "talk_reserve_usd": 10.0, "analysers_usd_day": 5.0,
        "inner_usd_day": 5.0, "desk_usd_day": 5.0, "edu_usd_day": 0.0, "promise_usd_day": 5.0}
G.cfg = lambda: {"enabled": True, "ceilings": CAPS, "est": G.DEFAULT_EST}
G.lane_of = lambda src="", tag="", job="", member=False: {"j": "jobs", "d": "desk"}.get(src, "desk")
real_time = time.time
T = [real_time()]
G.time = type("T", (), {"time": staticmethod(lambda: T[0]), "strftime": time.strftime, "gmtime": time.gmtime})

# jobs may use total - talk_reserve + promise = 25
now = T[0]
G.account({"t": now - 23 * 3600, "usd": 15.0, "src": "j", "m": "sonnet"})
G.account({"t": now - 1 * 3600, "usd": 9.9, "src": "j", "m": "sonnet"})
r = G.work_room()
check("full: no room now (%s)" % r, r["steps"] <= 2)
check("room comes back within 1-2 h, not at midnight (back_s=%s)" % r["back_s"], 0 < r["back_s"] <= 7200)
rid, why = G.reserve("jobs", "sonnet", usd=1.0)
check("a call that does not fit is refused (%s)" % why, rid is None)
T[0] = now + 7300                            # the 15 USD hour has left the window
r = G.work_room()
check("an hour later the old spending aged out: room back (%s)" % r, r["usd"] >= 14.9 and r["back_s"] == 0)
rid, why = G.reserve("jobs", "sonnet", usd=1.0)
check("and the call runs", rid is not None)
G.release(rid)
check("never more than the ceiling inside any 24 h", G._used(G._load(), "total_usd_day") <= 25.0 + 1e-6)
print("midnight")
T[0] = now + 3 * 86400
G.account({"t": T[0], "usd": 24.9, "src": "j", "m": "sonnet"})
T[0] += 120                                  # whatever the clock says (a UTC midnight may pass here): still full
check("spending just before midnight still counts just after", G.reserve("jobs", "sonnet", usd=1.0)[0] is None)
print("old state file (v1, calendar day) is rebuilt, not trusted")
json.dump({"day": "2000-01-01", "spent": {"total": 999}, "res": {}, "built": True}, open(G.STATE, "w"))
check("v1 file ignored", G._load().get("v") == 2 and G._used(G._load(), "total_usd_day") < 999)
print("RESULT %s (%d ok, %d fail)" % ("OK" if not FAIL else "FAIL", OK, FAIL))
sys.exit(1 if FAIL else 0)
